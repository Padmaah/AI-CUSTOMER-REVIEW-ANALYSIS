"""
database.py
-----------
SQLite persistence layer for Pattenizer Version 2.
Supports:
- Separate records for multiple businesses or branches
- Zero-duplicate review ingestion (UNIQUE(business_id, content_hash))
- Saved analysis snapshots that can be reopened anytime
- Persistent editable review reply drafts
- Cross-location and monthly comparison queries
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional, Tuple

from analyzer import build_summary_from_reviews
from insights import build_monthly_breakdown, extract_customer_insights


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.environ.get(
    "DATABASE_PATH",
    os.path.join(BASE_DIR, "data", "pattenizer.db"),
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _ensure_parent_dir(db_path: str) -> None:
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)


@contextmanager
def get_conn(db_path: str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    _ensure_parent_dir(db_path)
    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    """Create all Version 2 tables and indexes if they do not exist."""
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS businesses (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                location TEXT DEFAULT '',
                business_type TEXT DEFAULT 'General Business',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS analyses (
                id TEXT PRIMARY KEY,
                business_id TEXT NOT NULL,
                label TEXT NOT NULL,
                filename TEXT NOT NULL,
                detected_column TEXT DEFAULT 'review_text',
                source_type TEXT DEFAULT 'upload',
                total_in_file INTEGER DEFAULT 0,
                new_added_count INTEGER DEFAULT 0,
                duplicate_skipped_count INTEGER DEFAULT 0,
                empty_skipped_count INTEGER DEFAULT 0,
                summary_json TEXT NOT NULL,
                insights_json TEXT NOT NULL,
                recommendations_json TEXT NOT NULL,
                reviews_snapshot_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id TEXT PRIMARY KEY,
                business_id TEXT NOT NULL,
                analysis_id TEXT,
                content_hash TEXT NOT NULL,
                row_number INTEGER DEFAULT 0,
                source_id TEXT DEFAULT '',
                author TEXT DEFAULT '',
                date_raw TEXT DEFAULT '',
                date_iso TEXT DEFAULT '',
                month_key TEXT DEFAULT '',
                location TEXT DEFAULT '',
                category TEXT DEFAULT '',
                rating TEXT DEFAULT '',
                review_text TEXT NOT NULL,
                language TEXT DEFAULT 'English',
                sentiment TEXT DEFAULT 'Neutral',
                base_sentiment TEXT DEFAULT 'Neutral',
                compound REAL DEFAULT 0.0,
                pos_score REAL DEFAULT 0.0,
                neu_score REAL DEFAULT 1.0,
                neg_score REAL DEFAULT 0.0,
                bucket TEXT DEFAULT 'Neutral',
                praise_points_json TEXT DEFAULT '[]',
                complaint_points_json TEXT DEFAULT '[]',
                has_mixed_sentiment INTEGER DEFAULT 0,
                topics_json TEXT DEFAULT '[]',
                needs_review INTEGER DEFAULT 0,
                flag_reasons_json TEXT DEFAULT '[]',
                confidence TEXT DEFAULT 'High',
                interpretation_note TEXT DEFAULT '',
                reply_draft TEXT DEFAULT '',
                reply_updated_at TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(business_id, content_hash),
                FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_reviews_business ON reviews(business_id);
            CREATE INDEX IF NOT EXISTS idx_reviews_month ON reviews(business_id, month_key);
            CREATE INDEX IF NOT EXISTS idx_reviews_sentiment ON reviews(business_id, sentiment);
            CREATE INDEX IF NOT EXISTS idx_analyses_business ON analyses(business_id, created_at);
            """
        )


def _row_to_review_dict(row: sqlite3.Row) -> Dict[str, Any]:
    """Convert a SQLite review row into the standard API JSON dict."""
    rating_val: Any = row["rating"]
    if rating_val not in ("", None):
        try:
            f = float(rating_val)
            rating_val = int(f) if f.is_integer() else round(f, 2)
        except (TypeError, ValueError):
            pass
    else:
        rating_val = ""

    return {
        "review_id": row["id"],
        "business_id": row["business_id"],
        "analysis_id": row["analysis_id"],
        "row_number": row["row_number"],
        "source_id": row["source_id"] or "",
        "author": row["author"] or "",
        "date": row["date_iso"] or row["date_raw"] or "",
        "date_raw": row["date_raw"] or "",
        "date_iso": row["date_iso"] or "",
        "month_key": row["month_key"] or "",
        "location": row["location"] or "",
        "category": row["category"] or "",
        "rating": rating_val,
        "review_text": row["review_text"],
        "language": row["language"] or "English",
        "sentiment": row["sentiment"] or "Neutral",
        "base_sentiment": row["base_sentiment"] or "Neutral",
        "compound": float(row["compound"]),
        "pos_score": float(row["pos_score"]),
        "neu_score": float(row["neu_score"]),
        "neg_score": float(row["neg_score"]),
        "bucket": row["bucket"] or "Neutral",
        "praise_points": json.loads(row["praise_points_json"] or "[]"),
        "complaint_points": json.loads(row["complaint_points_json"] or "[]"),
        "has_mixed_sentiment": bool(row["has_mixed_sentiment"]),
        "topics": json.loads(row["topics_json"] or "[]"),
        "needs_review": bool(row["needs_review"]),
        "flag_reasons": json.loads(row["flag_reasons_json"] or "[]"),
        "confidence": row["confidence"] or "High",
        "interpretation_note": row["interpretation_note"] or "",
        "reply_draft": row["reply_draft"] or "",
        "reply_updated_at": row["reply_updated_at"] or "",
    }


def create_business(
    name: str,
    location: str = "",
    business_type: str = "General Business",
    db_path: str = DEFAULT_DB_PATH,
) -> Dict[str, Any]:
    """Create a new business/branch record."""
    clean_name = " ".join((name or "").split())
    if not clean_name:
        raise ValueError("Business / branch name is required.")

    with get_conn(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM businesses WHERE name = ? COLLATE NOCASE",
            (clean_name,),
        ).fetchone()
        if existing:
            return dict(existing)

        bid = uuid.uuid4().hex[:12]
        now = _utc_now()
        conn.execute(
            """
            INSERT INTO businesses (id, name, location, business_type, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (bid, clean_name, (location or "").strip(), (business_type or "General Business").strip(), now),
        )
        return {
            "id": bid,
            "name": clean_name,
            "location": (location or "").strip(),
            "business_type": (business_type or "General Business").strip(),
            "created_at": now,
            "total_reviews": 0,
            "analyses_count": 0,
            "positive_pct": 0.0,
            "negative_pct": 0.0,
            "mixed_pct": 0.0,
            "flagged_count": 0,
            "average_compound": 0.0,
        }


def get_business(business_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
        return dict(row) if row else None


def list_businesses(db_path: str = DEFAULT_DB_PATH) -> List[Dict[str, Any]]:
    """Return all businesses/branches enriched with live cumulative KPIs."""
    with get_conn(db_path) as conn:
        biz_rows = conn.execute("SELECT * FROM businesses ORDER BY created_at ASC, name ASC").fetchall()
        result: List[Dict[str, Any]] = []

        for b in biz_rows:
            bid = b["id"]
            stats = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN sentiment = 'Positive' THEN 1 ELSE 0 END) AS pos,
                    SUM(CASE WHEN sentiment = 'Negative' THEN 1 ELSE 0 END) AS neg,
                    SUM(CASE WHEN sentiment = 'Neutral' THEN 1 ELSE 0 END) AS neu,
                    SUM(CASE WHEN sentiment = 'Mixed' THEN 1 ELSE 0 END) AS mix,
                    SUM(CASE WHEN needs_review = 1 THEN 1 ELSE 0 END) AS flagged,
                    SUM(CASE WHEN TRIM(COALESCE(reply_draft, '')) != '' THEN 1 ELSE 0 END) AS replied,
                    AVG(compound) AS avg_comp,
                    MIN(NULLIF(date_iso, '')) AS date_min,
                    MAX(NULLIF(date_iso, '')) AS date_max
                FROM reviews WHERE business_id = ?
                """,
                (bid,),
            ).fetchone()

            acnt = conn.execute(
                "SELECT COUNT(*) AS cnt FROM analyses WHERE business_id = ?",
                (bid,),
            ).fetchone()["cnt"]

            total = int(stats["total"] or 0)
            pos = int(stats["pos"] or 0)
            neg = int(stats["neg"] or 0)
            neu = int(stats["neu"] or 0)
            mix = int(stats["mix"] or 0)
            flagged = int(stats["flagged"] or 0)
            replied = int(stats["replied"] or 0)
            avg_comp = round(float(stats["avg_comp"] or 0.0), 4) if total else 0.0

            result.append({
                "id": bid,
                "name": b["name"],
                "location": b["location"] or "",
                "business_type": b["business_type"] or "General Business",
                "created_at": b["created_at"],
                "total_reviews": total,
                "analyses_count": int(acnt),
                "positive_count": pos,
                "negative_count": neg,
                "neutral_count": neu,
                "mixed_count": mix,
                "flagged_count": flagged,
                "replied_count": replied,
                "positive_pct": round((pos / total) * 100, 1) if total else 0.0,
                "negative_pct": round((neg / total) * 100, 1) if total else 0.0,
                "neutral_pct": round((neu / total) * 100, 1) if total else 0.0,
                "mixed_pct": round((mix / total) * 100, 1) if total else 0.0,
                "flagged_pct": round((flagged / total) * 100, 1) if total else 0.0,
                "average_compound": avg_comp,
                "date_min": stats["date_min"] or "",
                "date_max": stats["date_max"] or "",
            })
        return result


def delete_business(business_id: str, db_path: str = DEFAULT_DB_PATH) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM businesses WHERE id = ?", (business_id,))
        return cur.rowcount > 0


def save_analysis_and_merge_reviews(
    business_id: str,
    filename: str,
    analyzed_reviews: List[Dict[str, Any]],
    file_summary: Dict[str, Any],
    source_type: str = "upload",
    label: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Insert non-duplicate reviews into the business workspace, recompute
    cumulative insights across ALL unique reviews for that business, AND save
    an immutable snapshot in `analyses` so it can be reopened later.

    Returns (cumulative_payload, upload_report).
    """
    now = _utc_now()
    analysis_id = uuid.uuid4().hex[:12]

    # Run topic extraction on the incoming batch for its snapshot first
    batch_copy = [dict(r) for r in analyzed_reviews]
    batch_insights = extract_customer_insights(batch_copy)
    batch_domain = batch_insights.get("detected_domain", "General Business")
    batch_recs = batch_insights.pop("recommendations", [])

    # Ensure each batch review carries its discovered topics when inserted
    new_added = 0
    db_duplicates = 0

    with get_conn(db_path) as conn:
        biz = conn.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
        if not biz:
            raise ValueError("Selected business/branch was not found.")

        # Update business_type automatically if still generic
        if (biz["business_type"] in ("", "General Business", None)) and batch_domain != "General Business":
            conn.execute(
                "UPDATE businesses SET business_type = ? WHERE id = ?",
                (batch_domain, business_id),
            )

        existing_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM reviews WHERE business_id = ?",
            (business_id,),
        ).fetchone()["cnt"]
        next_row_num = int(existing_count) + 1

        for rev in batch_copy:
            chash = rev["content_hash"]
            exists = conn.execute(
                "SELECT 1 FROM reviews WHERE business_id = ? AND content_hash = ?",
                (business_id, chash),
            ).fetchone()
            if exists:
                db_duplicates += 1
                continue

            rid = uuid.uuid4().hex[:12]
            rev["review_id"] = rid
            rev["row_number"] = next_row_num
            next_row_num += 1

            conn.execute(
                """
                INSERT INTO reviews (
                    id, business_id, analysis_id, content_hash, row_number,
                    source_id, author, date_raw, date_iso, month_key, location,
                    category, rating, review_text, language, sentiment,
                    base_sentiment, compound, pos_score, neu_score, neg_score,
                    bucket, praise_points_json, complaint_points_json,
                    has_mixed_sentiment, topics_json, needs_review,
                    flag_reasons_json, confidence, interpretation_note,
                    reply_draft, reply_updated_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid, business_id, analysis_id, chash, rev["row_number"],
                    rev.get("source_id", ""), rev.get("author", ""),
                    rev.get("date", ""), rev.get("date_iso", ""), rev.get("month_key", ""),
                    rev.get("location", ""), rev.get("category", ""),
                    "" if rev.get("rating") == "" else str(rev.get("rating", "")),
                    rev["review_text"], rev["language"], rev["sentiment"],
                    rev["base_sentiment"], float(rev["compound"]),
                    float(rev["pos_score"]), float(rev["neu_score"]), float(rev["neg_score"]),
                    rev["bucket"],
                    json.dumps(rev.get("praise_points", []), ensure_ascii=False),
                    json.dumps(rev.get("complaint_points", []), ensure_ascii=False),
                    1 if rev.get("has_mixed_sentiment") else 0,
                    json.dumps(rev.get("topics", []), ensure_ascii=False),
                    1 if rev.get("needs_review") else 0,
                    json.dumps(rev.get("flag_reasons", []), ensure_ascii=False),
                    rev.get("confidence", "High"),
                    rev.get("interpretation_note", ""),
                    "", "", now,
                ),
            )
            new_added += 1

        total_dupes = int(file_summary.get("duplicate_count", 0)) + db_duplicates
        empty_skipped = int(file_summary.get("skipped_rows", 0))
        total_in_file = len(analyzed_reviews) + empty_skipped + int(file_summary.get("duplicate_count", 0))

        # Build the snapshot summary accurately including duplicate skip counts
        snapshot_summary = {
            **file_summary,
            "duplicate_count": total_dupes,
            "new_added_count": new_added,
            "total_in_file": total_in_file,
        }

        analysis_label = (label or filename or "Analysis").strip()
        conn.execute(
            """
            INSERT INTO analyses (
                id, business_id, label, filename, detected_column, source_type,
                total_in_file, new_added_count, duplicate_skipped_count,
                empty_skipped_count, summary_json, insights_json,
                recommendations_json, reviews_snapshot_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id, business_id, analysis_label, filename,
                file_summary.get("detected_column", "review_text"),
                source_type, total_in_file, new_added, total_dupes, empty_skipped,
                json.dumps(snapshot_summary, ensure_ascii=False),
                json.dumps(batch_insights, ensure_ascii=False),
                json.dumps(batch_recs, ensure_ascii=False),
                json.dumps(batch_copy, ensure_ascii=False),
                now,
            ),
        )

    # Return the FULL cumulative workspace payload (with updated topics across all reviews!)
    workspace_payload = get_business_workspace_data(
        business_id=business_id,
        db_path=db_path,
        persist_topics=True,
    )
    workspace_payload["analysis_id"] = analysis_id
    workspace_payload["filename"] = filename
    workspace_payload["analyzed_at"] = now
    workspace_payload["upload_report"] = {
        "analysis_id": analysis_id,
        "filename": filename,
        "total_in_file": total_in_file,
        "new_added": new_added,
        "duplicates_skipped": total_dupes,
        "in_file_duplicates": int(file_summary.get("duplicate_count", 0)),
        "existing_duplicates": db_duplicates,
        "empty_skipped": empty_skipped,
    }
    workspace_payload["summary"]["duplicate_count"] = total_dupes
    workspace_payload["summary"]["new_added_count"] = new_added
    workspace_payload["summary"]["skipped_rows"] = empty_skipped

    return workspace_payload, workspace_payload["upload_report"]


def get_business_workspace_data(
    business_id: str,
    db_path: str = DEFAULT_DB_PATH,
    persist_topics: bool = False,
) -> Dict[str, Any]:
    """Load ALL unique saved reviews for a business and compute live KPIs & insights."""
    with get_conn(db_path) as conn:
        biz = conn.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
        if not biz:
            raise ValueError("Business / branch not found.")

        rows = conn.execute(
            "SELECT * FROM reviews WHERE business_id = ? ORDER BY row_number ASC, created_at ASC",
            (business_id,),
        ).fetchall()

        reviews = [_row_to_review_dict(r) for r in rows]
        for idx, rev in enumerate(reviews, start=1):
            rev["row_number"] = idx

        insights_bundle = extract_customer_insights(reviews)
        recs = insights_bundle.pop("recommendations", [])

        if persist_topics and reviews:
            conn.executemany(
                "UPDATE reviews SET topics_json = ? WHERE id = ?",
                [(json.dumps(r["topics"], ensure_ascii=False), r["review_id"]) for r in reviews],
            )
            if biz["business_type"] in ("", "General Business", None):
                dom = insights_bundle.get("detected_domain", "General Business")
                if dom != "General Business":
                    conn.execute("UPDATE businesses SET business_type = ? WHERE id = ?", (dom, business_id))

        latest_analysis = conn.execute(
            "SELECT * FROM analyses WHERE business_id = ? ORDER BY created_at DESC LIMIT 1",
            (business_id,),
        ).fetchone()

        summary = build_summary_from_reviews(
            reviews,
            skipped_rows=int(latest_analysis["empty_skipped_count"]) if latest_analysis else 0,
            duplicate_count=int(latest_analysis["duplicate_skipped_count"]) if latest_analysis else 0,
            detected_column=latest_analysis["detected_column"] if latest_analysis else "review_text",
        )
        summary["detected_domain"] = insights_bundle.get("detected_domain", "General Business")

        return {
            "view_mode": "workspace",
            "business": {
                "id": biz["id"],
                "name": biz["name"],
                "location": biz["location"] or "",
                "business_type": insights_bundle.get("detected_domain") or biz["business_type"] or "General Business",
            },
            "analysis_id": latest_analysis["id"] if latest_analysis else f"ws-{business_id}",
            "filename": f"{biz['name']} (All Saved Reviews)",
            "analyzed_at": latest_analysis["created_at"] if latest_analysis else _utc_now(),
            "summary": summary,
            "reviews": reviews,
            "insights": insights_bundle,
            "recommendations": recs,
        }


def list_analyses(
    business_id: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH,
) -> List[Dict[str, Any]]:
    """List saved analyses (optionally filtered to one business) so users can reopen them."""
    with get_conn(db_path) as conn:
        if business_id:
            rows = conn.execute(
                """
                SELECT a.id, a.business_id, b.name AS business_name, b.location AS business_location,
                       a.label, a.filename, a.source_type, a.total_in_file,
                       a.new_added_count, a.duplicate_skipped_count, a.empty_skipped_count,
                       a.summary_json, a.created_at
                FROM analyses a
                JOIN businesses b ON b.id = a.business_id
                WHERE a.business_id = ?
                ORDER BY a.rowid DESC
                """,
                (business_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.id, a.business_id, b.name AS business_name, b.location AS business_location,
                       a.label, a.filename, a.source_type, a.total_in_file,
                       a.new_added_count, a.duplicate_skipped_count, a.empty_skipped_count,
                       a.summary_json, a.created_at
                FROM analyses a
                JOIN businesses b ON b.id = a.business_id
                ORDER BY a.rowid DESC
                """
            ).fetchall()

        items: List[Dict[str, Any]] = []
        for r in rows:
            s = json.loads(r["summary_json"] or "{}")
            items.append({
                "id": r["id"],
                "business_id": r["business_id"],
                "business_name": r["business_name"],
                "business_location": r["business_location"] or "",
                "label": r["label"],
                "filename": r["filename"],
                "source_type": r["source_type"],
                "total_in_file": int(r["total_in_file"] or 0),
                "total_reviews": int(s.get("total_reviews", 0)),
                "new_added_count": int(r["new_added_count"] or 0),
                "duplicate_skipped_count": int(r["duplicate_skipped_count"] or 0),
                "empty_skipped_count": int(r["empty_skipped_count"] or 0),
                "positive_pct": s.get("positive_pct", 0.0),
                "negative_pct": s.get("negative_pct", 0.0),
                "mixed_pct": s.get("mixed_pct", 0.0),
                "flagged_count": s.get("flagged_count", 0),
                "average_compound": s.get("average_compound", 0.0),
                "created_at": r["created_at"],
            })
        return items


def get_analysis_snapshot(analysis_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    """Reopen an exact saved analysis snapshot (syncing any saved reply drafts!)."""
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT a.*, b.name AS business_name, b.location AS business_location, b.business_type
            FROM analyses a
            JOIN businesses b ON b.id = a.business_id
            WHERE a.id = ?
            """,
            (analysis_id,),
        ).fetchone()
        if not row:
            return None

        reviews = json.loads(row["reviews_snapshot_json"] or "[]")
        # Overlay latest reply drafts from `reviews` table if they exist
        hashes = [r.get("content_hash") for r in reviews if r.get("content_hash")]
        reply_map: Dict[str, Tuple[str, str, str]] = {}
        if hashes:
            q_marks = ",".join("?" for _ in hashes)
            reply_rows = conn.execute(
                f"SELECT id, content_hash, reply_draft, reply_updated_at FROM reviews WHERE business_id = ? AND content_hash IN ({q_marks})",
                [row["business_id"], *hashes],
            ).fetchall()
            for rr in reply_rows:
                reply_map[rr["content_hash"]] = (rr["id"], rr["reply_draft"] or "", rr["reply_updated_at"] or "")

        for idx, rev in enumerate(reviews, start=1):
            rev["row_number"] = idx
            match = reply_map.get(rev.get("content_hash", ""))
            if match:
                rev["review_id"] = match[0]
                rev["reply_draft"] = match[1]
                rev["reply_updated_at"] = match[2]

        summary = json.loads(row["summary_json"] or "{}")
        insights = json.loads(row["insights_json"] or "{}")
        recs = json.loads(row["recommendations_json"] or "[]")

        return {
            "view_mode": "snapshot",
            "analysis_id": row["id"],
            "business": {
                "id": row["business_id"],
                "name": row["business_name"],
                "location": row["business_location"] or "",
                "business_type": insights.get("detected_domain") or row["business_type"] or "General Business",
            },
            "filename": row["filename"],
            "label": row["label"],
            "analyzed_at": row["created_at"],
            "summary": summary,
            "reviews": reviews,
            "insights": insights,
            "recommendations": recs,
        }


def delete_analysis(analysis_id: str, db_path: str = DEFAULT_DB_PATH) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,))
        return cur.rowcount > 0


def get_review_by_id(review_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT r.*, b.name AS business_name
            FROM reviews r
            JOIN businesses b ON b.id = r.business_id
            WHERE r.id = ?
            """,
            (review_id,),
        ).fetchone()
        if not row:
            return None
        d = _row_to_review_dict(row)
        d["business_name"] = row["business_name"]
        return d


def update_review_reply(
    review_id: str,
    reply_draft: str,
    db_path: str = DEFAULT_DB_PATH,
) -> Optional[Dict[str, Any]]:
    """Save or clear an edited reply draft for an individual review."""
    now = _utc_now() if (reply_draft or "").strip() else ""
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE reviews SET reply_draft = ?, reply_updated_at = ? WHERE id = ?",
            ((reply_draft or "").strip(), now, review_id),
        )
        if cur.rowcount == 0:
            return None
    return get_review_by_id(review_id, db_path=db_path)


def compare_locations(
    business_ids: Optional[List[str]] = None,
    db_path: str = DEFAULT_DB_PATH,
) -> Dict[str, Any]:
    """Side-by-side comparison across two or more businesses/branches."""
    all_biz = list_businesses(db_path=db_path)
    if business_ids:
        selected = [b for b in all_biz if b["id"] in business_ids]
    else:
        selected = all_biz

    comparison_items: List[Dict[str, Any]] = []
    for b in selected:
        if b["total_reviews"] == 0:
            comparison_items.append({
                **b,
                "top_complaint": "No reviews yet",
                "top_complaint_count": 0,
                "top_strength": "No reviews yet",
                "languages": {},
            })
            continue
        ws = get_business_workspace_data(b["id"], db_path=db_path)
        complaints = ws["insights"].get("common_complaints") or []
        strengths = ws["insights"].get("appreciated_services") or []
        comparison_items.append({
            **b,
            "top_complaint": complaints[0]["theme"] if complaints else "None",
            "top_complaint_count": complaints[0]["count"] if complaints else 0,
            "top_strength": strengths[0]["theme"] if strengths else "None",
            "languages": ws["summary"].get("language_breakdown", {}),
            "months": ws["insights"].get("monthly_breakdown", []),
        })

    return {"locations": comparison_items}


def compare_monthly(
    business_id: Optional[str] = None,
    month_a: Optional[str] = None,
    month_b: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH,
) -> Dict[str, Any]:
    """Compute monthly trend series and optional Month A vs Month B delta breakdown."""
    with get_conn(db_path) as conn:
        if business_id:
            rows = conn.execute(
                "SELECT * FROM reviews WHERE business_id = ? AND month_key != '' ORDER BY date_iso ASC",
                (business_id,),
            ).fetchall()
            biz = conn.execute("SELECT name, location FROM businesses WHERE id = ?", (business_id,)).fetchone()
            scope_label = f"{biz['name']} ({biz['location']})" if biz and biz["location"] else (biz["name"] if biz else "Selected Business")
        else:
            rows = conn.execute(
                "SELECT * FROM reviews WHERE month_key != '' ORDER BY date_iso ASC"
            ).fetchall()
            scope_label = "All Businesses / Branches"

    reviews = [_row_to_review_dict(r) for r in rows]
    monthly = build_monthly_breakdown(reviews)
    months_list = [m["month"] for m in monthly]

    delta: Optional[Dict[str, Any]] = None
    if len(months_list) >= 2:
        ma = month_a if month_a in months_list else months_list[-2]
        mb = month_b if month_b in months_list else months_list[-1]
        row_a = next((m for m in monthly if m["month"] == ma), None)
        row_b = next((m for m in monthly if m["month"] == mb), None)
        if row_a and row_b:
            delta = {
                "month_a": ma,
                "month_b": mb,
                "total_diff": row_b["total_reviews"] - row_a["total_reviews"],
                "positive_pct_diff": round(row_b["positive_pct"] - row_a["positive_pct"], 1),
                "negative_pct_diff": round(row_b["negative_pct"] - row_a["negative_pct"], 1),
                "mixed_pct_diff": round(row_b["mixed_pct"] - row_a["mixed_pct"], 1),
                "avg_compound_diff": round(row_b["average_compound"] - row_a["average_compound"], 4),
                "month_a_data": row_a,
                "month_b_data": row_b,
            }

    return {
        "scope_label": scope_label,
        "months": monthly,
        "available_months": months_list,
        "delta": delta,
    }
