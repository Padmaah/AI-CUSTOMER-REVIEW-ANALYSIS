"""
analyzer.py
-----------
Handles file ingestion (CSV and Excel), validation, review text column
detection, data cleaning, and VADER sentiment classification.
"""

from __future__ import annotations

import io
import os
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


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
    "date": ["date", "created_at", "review_date", "timestamp", "submitted_at"],
    "rating": ["rating", "stars", "score", "star_rating"],
    "author": ["customer_name", "customer", "author", "reviewer", "name", "user"],
    "category": ["service_category", "category", "service", "product", "department", "topic"],
    "source_id": ["review_id", "id", "ticket_id"],
}

_VADER_ANALYZER = SentimentIntensityAnalyzer()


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
    Tries multiple common text encodings for CSV files.
    """
    if not file_bytes or len(file_bytes.strip()) == 0:
        raise ReviewValidationError("The uploaded file is empty.")

    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise ReviewValidationError("File exceeds the maximum allowed size of 10 MB.")

    _, ext = os.path.splitext(filename.lower())
    if ext not in ALLOWED_EXTENSIONS:
        raise ReviewValidationError(
            "Unsupported file format. Please upload a .csv, .xlsx, or .xls file."
        )

    if ext == ".csv":
        last_error: Optional[Exception] = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                df = pd.read_csv(io.BytesIO(file_bytes), encoding=encoding)
                return _clean_dataframe_columns(df)
            except UnicodeDecodeError as exc:
                last_error = exc
            except pd.errors.EmptyDataError as exc:
                raise ReviewValidationError("The CSV file contains no data or headers.") from exc
            except pd.errors.ParserError as exc:
                raise ReviewValidationError(
                    f"Could not parse the CSV file cleanly: {exc}"
                ) from exc
        raise ReviewValidationError(
            f"Unable to decode CSV character encoding ({last_error}). Please save as UTF-8."
        )

    # Excel (.xlsx or .xls)
    try:
        df = pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl" if ext == ".xlsx" else None)
        return _clean_dataframe_columns(df)
    except ImportError as exc:
        raise ReviewValidationError(
            "Excel reader dependency missing for legacy .xls files. Please save as .xlsx or .csv."
        ) from exc
    except Exception as exc:
        raise ReviewValidationError(f"Could not read Excel file: {exc}") from exc


def _clean_dataframe_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Drop completely empty columns/rows and ensure string column names."""
    if df is None or df.empty:
        raise ReviewValidationError("The uploaded dataset has no rows to analyze.")

    df = df.dropna(how="all")
    if df.empty:
        raise ReviewValidationError("All rows in the uploaded file are empty.")

    # Drop unnamed auto-index columns if they are entirely empty
    unnamed_empty = [
        col for col in df.columns
        if str(col).startswith("Unnamed:") and df[col].isna().all()
    ]
    if unnamed_empty:
        df = df.drop(columns=unnamed_empty)

    df.columns = [str(col).strip() for col in df.columns]
    if len(df.columns) == 0:
        raise ReviewValidationError("No valid columns found in the uploaded file.")

    return df


def detect_review_column(df: pd.DataFrame, preferred_column: Optional[str] = None) -> str:
    """
    Identify which column holds customer review text.
    1. Use `preferred_column` if supplied and valid.
    2. Match against known review column names.
    3. Fallback to the text-like column with the highest average character length.
    """
    columns = list(df.columns)
    if preferred_column:
        for col in columns:
            if col == preferred_column or _normalize_col_name(col) == _normalize_col_name(preferred_column):
                return col
        raise ReviewValidationError(
            f"Selected column '{preferred_column}' was not found in the file."
        )

    norm_map = {_normalize_col_name(col): col for col in columns}
    for candidate in REVIEW_COLUMN_CANDIDATES:
        if candidate in norm_map:
            return norm_map[candidate]

    # Heuristic fallback: pick the column containing non-numeric prose with longest avg length
    best_col: Optional[str] = None
    best_score = 0.0

    for col in columns:
        series = df[col].dropna().astype(str).str.strip()
        series = series[series != ""]
        if series.empty:
            continue

        # Skip columns that look purely numeric or date-like
        numeric_ratio = pd.to_numeric(series, errors="coerce").notna().mean()
        if numeric_ratio > 0.8:
            continue

        avg_len = series.str.len().mean()
        avg_words = series.str.split().str.len().mean()
        score = float(avg_len) * (1.0 + min(float(avg_words), 10.0) * 0.1)

        if score > best_score:
            best_score = score
            best_col = col

    if best_col is None or best_score < 6.0:
        raise ReviewValidationError(
            "Could not automatically identify a review text column. "
            "Please include a column named 'review_text', 'review', or 'feedback', "
            "or select the review column manually."
        )

    return best_col


def _detect_optional_columns(df: pd.DataFrame, review_col: str) -> Dict[str, Optional[str]]:
    """Find optional metadata columns such as date, rating, customer name, and category."""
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


def classify_vader_sentiment(text: str) -> Dict[str, Any]:
    """
    Score a single review string using VADER Sentiment Analysis.
    Standard VADER thresholds:
      compound >= 0.05  -> Positive
      compound <= -0.05 -> Negative
      otherwise         -> Neutral
    """
    scores = _VADER_ANALYZER.polarity_scores(text)
    compound = round(float(scores["compound"]), 4)

    if compound >= 0.05:
        label = "Positive"
    elif compound <= -0.05:
        label = "Negative"
    else:
        label = "Neutral"

    return {
        "sentiment": label,
        "compound": compound,
        "pos": round(float(scores["pos"]), 4),
        "neu": round(float(scores["neu"]), 4),
        "neg": round(float(scores["neg"]), 4),
    }


def _score_bucket(compound: float) -> str:
    """Group compound scores into 5 human-readable intensity buckets for distribution charts."""
    if compound <= -0.5:
        return "Very Negative"
    if compound <= -0.05:
        return "Negative"
    if compound < 0.05:
        return "Neutral"
    if compound < 0.5:
        return "Positive"
    return "Very Positive"


def analyze_reviews_dataframe(
    df: pd.DataFrame,
    preferred_column: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Validate rows, classify every valid review with VADER, and compute
    summary metrics strictly from the uploaded dataset.
    """
    review_col = detect_review_column(df, preferred_column=preferred_column)
    optional_cols = _detect_optional_columns(df, review_col)

    analyzed_reviews: List[Dict[str, Any]] = []
    skipped_rows = 0
    bucket_counts = {
        "Very Negative": 0,
        "Negative": 0,
        "Neutral": 0,
        "Positive": 0,
        "Very Positive": 0,
    }

    for idx, row in df.iterrows():
        raw_val = row[review_col]
        if pd.isna(raw_val):
            skipped_rows += 1
            continue

        text = " ".join(str(raw_val).split())
        if not text or text.lower() in {"nan", "none", "null", "n/a", "-"}:
            skipped_rows += 1
            continue

        scores = classify_vader_sentiment(text)
        bucket = _score_bucket(scores["compound"])
        bucket_counts[bucket] += 1

        record: Dict[str, Any] = {
            "row_number": len(analyzed_reviews) + 1,
            "review_text": text,
            "sentiment": scores["sentiment"],
            "compound": scores["compound"],
            "pos_score": scores["pos"],
            "neu_score": scores["neu"],
            "neg_score": scores["neg"],
            "bucket": bucket,
        }

        # Attach optional metadata safely when available
        for meta_key, col_name in optional_cols.items():
            if col_name is not None:
                val = row[col_name]
                if pd.isna(val):
                    record[meta_key] = ""
                elif meta_key == "rating":
                    try:
                        num = float(val)
                        record[meta_key] = int(num) if num.is_integer() else round(num, 2)
                    except (TypeError, ValueError):
                        record[meta_key] = str(val).strip()
                else:
                    record[meta_key] = str(val).strip()
            else:
                record[meta_key] = ""

        analyzed_reviews.append(record)

    if not analyzed_reviews:
        raise ReviewValidationError(
            f"No valid non-empty reviews were found in column '{review_col}'."
        )

    total = len(analyzed_reviews)
    positive_count = sum(1 for r in analyzed_reviews if r["sentiment"] == "Positive")
    negative_count = sum(1 for r in analyzed_reviews if r["sentiment"] == "Negative")
    neutral_count = sum(1 for r in analyzed_reviews if r["sentiment"] == "Neutral")

    avg_compound = round(
        sum(r["compound"] for r in analyzed_reviews) / total, 4
    )

    summary = {
        "total_reviews": total,
        "positive_count": positive_count,
        "negative_count": negative_count,
        "neutral_count": neutral_count,
        "positive_pct": round((positive_count / total) * 100, 1),
        "negative_pct": round((negative_count / total) * 100, 1),
        "neutral_pct": round((neutral_count / total) * 100, 1),
        "average_compound": avg_compound,
        "skipped_rows": skipped_rows,
        "detected_column": review_col,
        "available_columns": list(df.columns),
        "optional_columns": optional_cols,
        "score_distribution": bucket_counts,
    }

    return {
        "summary": summary,
        "reviews": analyzed_reviews,
    }
