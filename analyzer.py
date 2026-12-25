"""
analyzer.py
-----------
Handles file ingestion (CSV and Excel), robust validation for empty/bad files,
review text column detection, date parsing, duplicate hashing, and Version 2
multilingual sentiment analysis (English, Tamil, Thanglish, Mixed, Flagged).
"""

from __future__ import annotations

import hashlib
import io
import os
import re
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from nlp_engine import analyze_single_review, score_text_multilingual


ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

# Ordered by priority when auto-detecting the review column
REVIEW_COLUMN_CANDIDATES = [
    "review_text",
    "review",
    "reviews",
    "customer_review",
    "feedback",
    "customer_feedback",
    "comment",
    "comments",
    "text",
    "review_body",
    "body",
    "message",
    "opinion",
    "description",
    "remarks",
    "content",
    "note",
    "notes",
]

OPTIONAL_META_CANDIDATES = {
    "date": ["date", "created_at", "review_date", "timestamp", "submitted_at", "visited_at", "month"],
    "rating": ["rating", "stars", "score", "star_rating"],
    "author": ["customer_name", "customer", "author", "reviewer", "name", "user", "patient_name", "student_name"],
    "category": ["service_category", "category", "service", "product", "department", "topic", "course"],
    "source_id": ["review_id", "id", "ticket_id", "feedback_id"],
    "location": ["branch", "location", "outlet", "campus", "city", "branch_name", "store"],
}


class ReviewValidationError(ValueError):
    """Raised when an uploaded review dataset fails validation."""


def is_allowed_filename(filename: str) -> bool:
    """Return True if the filename has an allowed CSV or Excel extension."""
    if not filename or "." not in filename:
        return False
    _, ext = os.path.splitext(filename.lower())
    return ext in ALLOWED_EXTENSIONS


def _normalize_col_name(name: Any) -> str:
    """Normalize a column header for case/whitespace-insensitive matching."""
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")


def load_dataframe_from_bytes(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """
    Parse raw file bytes from CSV or Excel into a Pandas DataFrame.
    Handles empty, corrupt, malformed, and multi-encoding files clearly.
    """
    if not file_bytes or len(file_bytes.strip()) == 0:
        raise ReviewValidationError(
            "The uploaded file is empty (0 bytes of content). Please upload a CSV or Excel file with review rows."
        )

    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise ReviewValidationError("File exceeds the maximum allowed size of 10 MB.")

    _, ext = os.path.splitext(filename.lower())
    if ext not in ALLOWED_EXTENSIONS:
        raise ReviewValidationError(
            f"Unsupported file format '{ext or 'unknown'}'. Please upload a .csv, .xlsx, or .xls file."
        )

    if ext == ".csv":
        # Guard against binary files renamed to .csv
        if b"\x00" in file_bytes[:4096]:
            raise ReviewValidationError(
                "This file does not look like a valid text CSV (binary content detected). "
                "Please export it as a standard UTF-8 CSV or .xlsx spreadsheet."
            )

        last_error: Optional[Exception] = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                df = pd.read_csv(io.BytesIO(file_bytes), encoding=encoding)
                return _clean_dataframe_columns(df)
            except UnicodeDecodeError as exc:
                last_error = exc
            except pd.errors.EmptyDataError as exc:
                raise ReviewValidationError(
                    "The CSV file contains no data or column headers. Please add a header row and review entries."
                ) from exc
            except pd.errors.ParserError as exc:
                raise ReviewValidationError(
                    f"Could not parse the CSV structure cleanly. Check for unclosed quotes or mismatched columns ({exc})."
                ) from exc
        raise ReviewValidationError(
            f"Unable to decode CSV character encoding ({last_error}). Please save the file as UTF-8 CSV."
        )

    # Excel (.xlsx or .xls)
    try:
        df = pd.read_excel(
            io.BytesIO(file_bytes),
            engine="openpyxl" if ext == ".xlsx" else None,
        )
        return _clean_dataframe_columns(df)
    except ImportError as exc:
        raise ReviewValidationError(
            "Legacy .xls reader is not installed on this server. Please re-save the workbook as .xlsx or .csv."
        ) from exc
    except Exception as exc:
        raise ReviewValidationError(
            f"Could not read the Excel workbook. Ensure the file is not corrupted or password-protected ({exc})."
        ) from exc


def _clean_dataframe_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Drop completely empty columns/rows and ensure string column names."""
    if df is None or len(df.columns) == 0:
        raise ReviewValidationError("No valid columns found in the uploaded file.")

    if df.empty:
        raise ReviewValidationError(
            "The uploaded file has column headers but zero data rows. Please add customer reviews and re-upload."
        )

    df = df.dropna(how="all")
    if df.empty:
        raise ReviewValidationError(
            "All rows in the uploaded file are blank. Please include at least one non-empty customer review."
        )

    # Drop unnamed auto-index columns if they are entirely empty
    unnamed_empty = [
        col for col in df.columns
        if str(col).startswith("Unnamed:") and df[col].isna().all()
    ]
    if unnamed_empty:
        df = df.drop(columns=unnamed_empty)

    df.columns = [str(col).strip() for col in df.columns]
    if len(df.columns) == 0:
        raise ReviewValidationError("No valid columns remain after removing empty columns.")

    return df


def detect_review_column(df: pd.DataFrame, preferred_column: Optional[str] = None) -> str:
    """
    Identify which column holds customer review text.
    1. Use `preferred_column` if supplied and valid.
    2. Match against known review column names.
    3. Fallback to the text-like column with the highest prose score.
    """
    columns = list(df.columns)
    if preferred_column:
        for col in columns:
            if col == preferred_column or _normalize_col_name(col) == _normalize_col_name(preferred_column):
                return col
        raise ReviewValidationError(
            f"Selected column '{preferred_column}' was not found in the file. Available columns: {', '.join(columns)}."
        )

    norm_map = {_normalize_col_name(col): col for col in columns}
    for candidate in REVIEW_COLUMN_CANDIDATES:
        if candidate in norm_map:
            return norm_map[candidate]

    best_col: Optional[str] = None
    best_score = 0.0

    for col in columns:
        series = df[col].dropna().astype(str).str.strip()
        series = series[series != ""]
        if series.empty:
            continue

        numeric_ratio = pd.to_numeric(series, errors="coerce").notna().mean()
        if numeric_ratio > 0.8:
            continue

        avg_len = series.str.len().mean()
        avg_words = series.str.split().str.len().mean()
        score = float(avg_len) * (1.0 + min(float(avg_words), 12.0) * 0.12)

        if score > best_score:
            best_score = score
            best_col = col

    if best_col is None or best_score < 6.0:
        raise ReviewValidationError(
            "Could not automatically identify a review text column. "
            "Please include a column named 'review_text', 'review', or 'feedback', "
            "or choose the column manually in the upload panel."
        )

    return best_col


def _detect_optional_columns(df: pd.DataFrame, review_col: str) -> Dict[str, Optional[str]]:
    """Find optional metadata columns such as date, rating, author, category, and branch/location."""
    norm_map = {_normalize_col_name(col): col for col in df.columns if col != review_col}
    detected: Dict[str, Optional[str]] = {}
    for meta_key, candidates in OPTIONAL_META_CANDIDATES.items():
        found = None
        for cand in candidates:
            if cand in norm_map:
                found = norm_map[cand]
                break
        detected[meta_key] = found
    return detected


def parse_review_date(raw_val: Any) -> Tuple[str, str, str]:
    """
    Parse various date representations into (date_raw, date_iso, month_key).
    Supports Excel timestamps, YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY, YYYY-MM, etc.
    """
    if raw_val is None or (isinstance(raw_val, float) and pd.isna(raw_val)):
        return "", "", ""

    if isinstance(raw_val, (pd.Timestamp, datetime)):
        iso = raw_val.strftime("%Y-%m-%d")
        return iso, iso, raw_val.strftime("%Y-%m")

    text = str(raw_val).strip()
    if not text or text.lower() in {"nan", "nat", "none", "null", "n/a", "-"}:
        return "", "", ""

    # Already YYYY-MM-DD or ISO datetime
    m_iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m_iso:
        try:
            dt = datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
            iso = dt.strftime("%Y-%m-%d")
            return text, iso, dt.strftime("%Y-%m")
        except ValueError:
            pass

    # YYYY-MM only
    m_ym = re.match(r"^(\d{4})-(\d{1,2})$", text)
    if m_ym:
        try:
            dt = datetime(int(m_ym.group(1)), int(m_ym.group(2)), 1)
            iso = dt.strftime("%Y-%m-%d")
            return text, iso, dt.strftime("%Y-%m")
        except ValueError:
            pass

    # Common day-first regional format (e.g. 24/11/2026 or 24-11-2026)
    m_dmy = re.match(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})", text)
    if m_dmy:
        p1, p2, yr = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        try:
            # Prefer day-first when unambiguous or standard Indian format
            if p1 > 12:
                dt = datetime(yr, p2, p1)
            elif p2 > 12:
                dt = datetime(yr, p1, p2)
            else:
                dt = datetime(yr, p2, p1)
            iso = dt.strftime("%Y-%m-%d")
            return text, iso, dt.strftime("%Y-%m")
        except ValueError:
            pass

    # Pandas flexible parser fallback
    try:
        parsed = pd.to_datetime(text, errors="coerce")
        if pd.notna(parsed):
            iso = parsed.strftime("%Y-%m-%d")
            return text, iso, parsed.strftime("%Y-%m")
    except Exception:
        pass

    return text, "", ""


def compute_content_hash(review_text: str, date_iso: str = "", author: str = "") -> str:
    """
    Create a deterministic SHA-256 hash used to prevent duplicate counting
    within the same business/branch across uploads.
    """
    norm_text = re.sub(r"\s+", " ", (review_text or "").strip().lower())
    norm_text = re.sub(r"[\"'`]+", "", norm_text)
    # Include date_iso and normalized author only when available so re-uploads of
    # the exact same file always match cleanly.
    norm_date = (date_iso or "").strip()
    norm_author = re.sub(r"\s+", " ", (author or "").strip().lower())
    fingerprint = f"{norm_text}|{norm_date}|{norm_author}"
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()


def classify_vader_sentiment(text: str) -> Dict[str, Any]:
    """Backwards-compatible V1 helper using the enhanced multilingual scorer."""
    scores = score_text_multilingual(text)
    compound = scores["compound"]
    if compound >= 0.05:
        label = "Positive"
    elif compound <= -0.05:
        label = "Negative"
    else:
        label = "Neutral"
    return {
        "sentiment": label,
        "compound": compound,
        "pos": scores["pos"],
        "neu": scores["neu"],
        "neg": scores["neg"],
    }


def build_summary_from_reviews(
    reviews: List[Dict[str, Any]],
    skipped_rows: int = 0,
    duplicate_count: int = 0,
    detected_column: str = "review_text",
    available_columns: Optional[List[str]] = None,
    optional_columns: Optional[Dict[str, Optional[str]]] = None,
) -> Dict[str, Any]:
    """Compute complete Version 2 dashboard summary statistics from any list of reviews."""
    total = len(reviews)
    if total == 0:
        return {
            "total_reviews": 0,
            "positive_count": 0,
            "negative_count": 0,
            "neutral_count": 0,
            "mixed_count": 0,
            "flagged_count": 0,
            "replied_count": 0,
            "positive_pct": 0.0,
            "negative_pct": 0.0,
            "neutral_pct": 0.0,
            "mixed_pct": 0.0,
            "flagged_pct": 0.0,
            "average_compound": 0.0,
            "skipped_rows": skipped_rows,
            "duplicate_count": duplicate_count,
            "detected_column": detected_column,
            "available_columns": available_columns or [],
            "optional_columns": optional_columns or {},
            "score_distribution": {
                "Very Negative": 0,
                "Negative": 0,
                "Neutral": 0,
                "Positive": 0,
                "Very Positive": 0,
            },
            "language_breakdown": {},
            "months_available": [],
            "date_min": "",
            "date_max": "",
        }

    positive_count = sum(1 for r in reviews if r["sentiment"] == "Positive")
    negative_count = sum(1 for r in reviews if r["sentiment"] == "Negative")
    neutral_count = sum(1 for r in reviews if r["sentiment"] == "Neutral")
    mixed_count = sum(1 for r in reviews if r["sentiment"] == "Mixed")
    flagged_count = sum(1 for r in reviews if r.get("needs_review"))
    replied_count = sum(1 for r in reviews if (r.get("reply_draft") or "").strip())

    bucket_counts = {
        "Very Negative": 0,
        "Negative": 0,
        "Neutral": 0,
        "Positive": 0,
        "Very Positive": 0,
    }
    lang_counts: Counter = Counter()
    dates: List[str] = []
    months: set[str] = set()

    for r in reviews:
        bucket = r.get("bucket", "Neutral")
        if bucket in bucket_counts:
            bucket_counts[bucket] += 1
        lang_counts[r.get("language", "English")] += 1
        if r.get("date_iso"):
            dates.append(r["date_iso"])
        if r.get("month_key"):
            months.add(r["month_key"])

    avg_compound = round(sum(float(r["compound"]) for r in reviews) / total, 4)

    return {
        "total_reviews": total,
        "positive_count": positive_count,
        "negative_count": negative_count,
        "neutral_count": neutral_count,
        "mixed_count": mixed_count,
        "flagged_count": flagged_count,
        "replied_count": replied_count,
        "positive_pct": round((positive_count / total) * 100, 1),
        "negative_pct": round((negative_count / total) * 100, 1),
        "neutral_pct": round((neutral_count / total) * 100, 1),
        "mixed_pct": round((mixed_count / total) * 100, 1),
        "flagged_pct": round((flagged_count / total) * 100, 1),
        "average_compound": avg_compound,
        "skipped_rows": skipped_rows,
        "duplicate_count": duplicate_count,
        "detected_column": detected_column,
        "available_columns": available_columns or [],
        "optional_columns": optional_columns or {},
        "score_distribution": bucket_counts,
        "language_breakdown": dict(lang_counts.most_common()),
        "months_available": sorted(months),
        "date_min": min(dates) if dates else "",
        "date_max": max(dates) if dates else "",
    }


def analyze_reviews_dataframe(
    df: pd.DataFrame,
    preferred_column: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Validate rows, run multilingual V2 NLP analysis on every valid review,
    extract praise/complaints separately, flag ambiguous reviews, parse dates,
    and compute duplicate hashes strictly from the uploaded dataset.
    """
    review_col = detect_review_column(df, preferred_column=preferred_column)
    optional_cols = _detect_optional_columns(df, review_col)

    analyzed_reviews: List[Dict[str, Any]] = []
    skipped_rows = 0
    in_file_duplicates = 0
    seen_hashes: set[str] = set()

    for _idx, row in df.iterrows():
        raw_val = row[review_col]
        if pd.isna(raw_val):
            skipped_rows += 1
            continue

        text = " ".join(str(raw_val).split())
        if not text or text.lower() in {"nan", "none", "null", "n/a", "-", "nil"}:
            skipped_rows += 1
            continue

        # Parse optional metadata first so rating & date inform NLP & dedupe hashing
        meta: Dict[str, Any] = {
            "date": "",
            "date_iso": "",
            "month_key": "",
            "rating": "",
            "author": "",
            "category": "",
            "source_id": "",
            "location": "",
        }
        for meta_key, col_name in optional_cols.items():
            if col_name is None:
                continue
            val = row[col_name]
            if pd.isna(val):
                continue
            if meta_key == "date":
                date_raw, date_iso, month_key = parse_review_date(val)
                meta["date"] = date_raw
                meta["date_iso"] = date_iso
                meta["month_key"] = month_key
            elif meta_key == "rating":
                try:
                    num = float(val)
                    meta["rating"] = int(num) if num.is_integer() else round(num, 2)
                except (TypeError, ValueError):
                    meta["rating"] = str(val).strip()
            else:
                meta[meta_key] = str(val).strip()

        content_hash = compute_content_hash(text, meta["date_iso"], meta["author"])
        if content_hash in seen_hashes:
            in_file_duplicates += 1
            continue
        seen_hashes.add(content_hash)

        nlp = analyze_single_review(text, rating=meta["rating"])

        record: Dict[str, Any] = {
            "row_number": len(analyzed_reviews) + 1,
            "review_text": text,
            "content_hash": content_hash,
            "language": nlp["language"],
            "sentiment": nlp["sentiment"],
            "base_sentiment": nlp["base_sentiment"],
            "compound": nlp["compound"],
            "pos_score": nlp["pos_score"],
            "neu_score": nlp["neu_score"],
            "neg_score": nlp["neg_score"],
            "bucket": nlp["bucket"],
            "praise_points": nlp["praise_points"],
            "complaint_points": nlp["complaint_points"],
            "has_mixed_sentiment": nlp["has_mixed_sentiment"],
            "needs_review": nlp["needs_review"],
            "flag_reasons": nlp["flag_reasons"],
            "confidence": nlp["confidence"],
            "interpretation_note": nlp["interpretation_note"],
            "topics": [],
            "reply_draft": "",
            "reply_updated_at": "",
            **meta,
        }
        analyzed_reviews.append(record)

    if not analyzed_reviews:
        raise ReviewValidationError(
            f"No valid non-empty reviews were found in column '{review_col}'. Please check your dataset."
        )

    summary = build_summary_from_reviews(
        analyzed_reviews,
        skipped_rows=skipped_rows,
        duplicate_count=in_file_duplicates,
        detected_column=review_col,
        available_columns=list(df.columns),
        optional_columns=optional_cols,
    )

    return {
        "summary": summary,
        "reviews": analyzed_reviews,
    }
