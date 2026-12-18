"""
app.py
------
Flask web server and REST API for PATTENIZER – AI CUSTOMER REVIEW ANALYZER.
Handles file uploads, column detection, VADER sentiment analysis,
customer insights, evidence-based recommendations, and CSV/Excel exports.
"""

from __future__ import annotations

import io
import os
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

from analyzer import (
    MAX_FILE_SIZE_BYTES,
    ReviewValidationError,
    analyze_reviews_dataframe,
    detect_review_column,
    is_allowed_filename,
    load_dataframe_from_bytes,
)
from insights import extract_customer_insights


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLE_FILE_PATH = os.path.join(BASE_DIR, "sample_reviews.csv")
MAX_CACHED_ANALYSES = 25

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_BYTES
app.config["JSON_SORT_KEYS"] = False

# Bounded in-memory cache of recent analysis results keyed by UUID
_ANALYSIS_CACHE: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()


def _store_analysis(payload: Dict[str, Any]) -> str:
    """Save an analysis payload in a bounded LRU cache and return its analysis_id."""
    analysis_id = uuid.uuid4().hex
    _ANALYSIS_CACHE[analysis_id] = payload
    _ANALYSIS_CACHE.move_to_end(analysis_id)
    while len(_ANALYSIS_CACHE) > MAX_CACHED_ANALYSES:
        _ANALYSIS_CACHE.popitem(last=False)
    return analysis_id


def _get_analysis(analysis_id: Optional[str]) -> Optional[Dict[str, Any]]:
    """Retrieve a cached analysis payload by ID, or return None."""
    if not analysis_id:
        return None
    item = _ANALYSIS_CACHE.get(analysis_id)
    if item is not None:
        _ANALYSIS_CACHE.move_to_end(analysis_id)
    return item


def _sanitize_spreadsheet_text(value: Any) -> Any:
    """
    Prevent CSV/Excel formula injection on string cells without altering
    numeric score columns.
    """
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _filter_reviews(
    reviews: List[Dict[str, Any]],
    sentiment: str = "ALL",
    search: str = "",
) -> List[Dict[str, Any]]:
    """Filter analyzed reviews by sentiment label and/or case-insensitive text search."""
    sentiment_clean = (sentiment or "ALL").strip().lower()
    search_clean = (search or "").strip().lower()

    filtered = reviews
    if sentiment_clean in {"positive", "negative", "neutral"}:
        filtered = [r for r in filtered if r["sentiment"].lower() == sentiment_clean]

    if search_clean:
        filtered = [
            r for r in filtered
            if search_clean in r["review_text"].lower()
            or search_clean in str(r.get("category", "")).lower()
            or search_clean in str(r.get("author", "")).lower()
        ]
    return filtered


def _run_full_pipeline(
    file_bytes: bytes,
    filename: str,
    preferred_column: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute end-to-end validation, sentiment analysis, and insight generation."""
    df = load_dataframe_from_bytes(file_bytes, filename)
    analysis = analyze_reviews_dataframe(df, preferred_column=preferred_column)
    insights_bundle = extract_customer_insights(analysis["reviews"])

    recommendations = insights_bundle.pop("recommendations", [])
    payload = {
        "filename": filename,
        "analyzed_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "summary": analysis["summary"],
        "reviews": analysis["reviews"],
        "insights": insights_bundle,
        "recommendations": recommendations,
    }
    analysis_id = _store_analysis(payload)
    return {"analysis_id": analysis_id, **payload}


@app.route("/", methods=["GET"])
def index():
    """Render the main SaaS dashboard application."""
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def health_check():
    """Simple health endpoint for local checks and Render monitoring."""
    return jsonify({
        "status": "ok",
        "application": "PATTENIZER – AI CUSTOMER REVIEW ANALYZER",
    })


@app.route("/api/download-sample", methods=["GET"])
def download_sample():
    """Serve the built-in sample_reviews.csv file as a download."""
    if not os.path.isfile(SAMPLE_FILE_PATH):
        return jsonify({"error": "Sample dataset file was not found on the server."}), 404
    return send_file(
        SAMPLE_FILE_PATH,
        mimetype="text/csv",
        as_attachment=True,
        download_name="pattenizer_sample_reviews.csv",
    )


@app.route("/api/preview-columns", methods=["POST"])
def preview_columns():
    """
    Inspect an uploaded CSV/Excel file and return its columns plus the
    auto-detected review text column so users can confirm or override it.
    """
    if "file" not in request.files:
        return jsonify({"error": "No file part provided in the request."}), 400

    uploaded = request.files["file"]
    safe_name = secure_filename(uploaded.filename or "")
    if not safe_name:
        return jsonify({"error": "Please select a valid CSV or Excel file."}), 400

    if not is_allowed_filename(safe_name):
        return jsonify({
            "error": "Invalid file type. Only .csv, .xlsx, and .xls files are supported."
        }), 400

    try:
        file_bytes = uploaded.read()
        df = load_dataframe_from_bytes(file_bytes, safe_name)
        detected = detect_review_column(df)
        return jsonify({
            "filename": safe_name,
            "row_count": int(len(df)),
            "available_columns": list(df.columns),
            "detected_column": detected,
        })
    except ReviewValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Unable to inspect file columns: {exc}"}), 500


@app.route("/api/upload", methods=["POST"])
def upload_reviews():
    """Validate, parse, analyze, and return complete JSON results for an uploaded file."""
    if "file" not in request.files:
        return jsonify({"error": "Please attach a CSV or Excel file to analyze."}), 400

    uploaded = request.files["file"]
    safe_name = secure_filename(uploaded.filename or "")
    if not safe_name:
        return jsonify({"error": "No file selected. Please choose a .csv, .xlsx, or .xls file."}), 400

    if not is_allowed_filename(safe_name):
        return jsonify({
            "error": "Unsupported file format. Please upload a .csv, .xlsx, or .xls file."
        }), 400

    preferred_column = request.form.get("text_column", "").strip() or None

    try:
        file_bytes = uploaded.read()
        result = _run_full_pipeline(file_bytes, safe_name, preferred_column=preferred_column)
        return jsonify(result)
    except ReviewValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Failed to analyze file: {exc}"}), 500


@app.route("/api/analyze-sample", methods=["POST"])
def analyze_sample():
    """Analyze the bundled sample_reviews.csv dataset in one click."""
    if not os.path.isfile(SAMPLE_FILE_PATH):
        return jsonify({"error": "Sample dataset file is missing on the server."}), 404

    try:
        with open(SAMPLE_FILE_PATH, "rb") as fh:
            file_bytes = fh.read()
        result = _run_full_pipeline(file_bytes, "sample_reviews.csv")
        return jsonify(result)
    except ReviewValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Could not process sample dataset: {exc}"}), 500


def _prepare_export_dataframe(reviews: List[Dict[str, Any]]) -> pd.DataFrame:
    """Build a clean, formula-safe DataFrame for CSV/Excel export."""
    rows = []
    for r in reviews:
        rows.append({
            "Row #": r["row_number"],
            "Customer": _sanitize_spreadsheet_text(r.get("author", "")),
            "Date": _sanitize_spreadsheet_text(r.get("date", "")),
            "Category": _sanitize_spreadsheet_text(r.get("category", "")),
            "Original Rating": r.get("rating", ""),
            "Review Text": _sanitize_spreadsheet_text(r["review_text"]),
            "Sentiment": r["sentiment"],
            "Compound Score": r["compound"],
            "Positive Score": r["pos_score"],
            "Neutral Score": r["neu_score"],
            "Negative Score": r["neg_score"],
            "Intensity Bucket": r["bucket"],
        })
    return pd.DataFrame(rows)


@app.route("/api/export/csv", methods=["GET"])
def export_csv():
    """Export analyzed (optionally filtered) reviews as a downloadable CSV file."""
    analysis_id = request.args.get("analysis_id", "").strip()
    cached = _get_analysis(analysis_id)
    if cached is None:
        return jsonify({
            "error": "No active analysis found to export. Please upload a file or load the sample dataset first."
        }), 404

    sentiment_filter = request.args.get("sentiment", "ALL")
    search_filter = request.args.get("search", "")
    filtered = _filter_reviews(cached["reviews"], sentiment_filter, search_filter)

    if not filtered:
        return jsonify({"error": "No reviews match the current filter criteria for export."}), 400

    export_df = _prepare_export_dataframe(filtered)
    csv_buffer = io.BytesIO()
    csv_buffer.write(export_df.to_csv(index=False).encode("utf-8-sig"))
    csv_buffer.seek(0)

    base_name = os.path.splitext(cached["filename"])[0]
    download_name = f"{secure_filename(base_name) or 'reviews'}_analyzed.csv"
    return send_file(
        csv_buffer,
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name=download_name,
    )


@app.route("/api/export/excel", methods=["GET"])
def export_excel():
    """
    Export analyzed reviews, summary metrics, and recommendations into a
    multi-sheet Excel (.xlsx) workbook.
    """
    analysis_id = request.args.get("analysis_id", "").strip()
    cached = _get_analysis(analysis_id)
    if cached is None:
        return jsonify({
            "error": "No active analysis found to export. Please upload a file or load the sample dataset first."
        }), 404

    sentiment_filter = request.args.get("sentiment", "ALL")
    search_filter = request.args.get("search", "")
    filtered = _filter_reviews(cached["reviews"], sentiment_filter, search_filter)

    if not filtered:
        return jsonify({"error": "No reviews match the current filter criteria for export."}), 400

    reviews_df = _prepare_export_dataframe(filtered)

    summary = cached["summary"]
    summary_rows = [
        {"Metric": "Source File", "Value": cached["filename"]},
        {"Metric": "Analyzed At", "Value": cached["analyzed_at"]},
        {"Metric": "Detected Review Column", "Value": summary["detected_column"]},
        {"Metric": "Total Valid Reviews", "Value": summary["total_reviews"]},
        {"Metric": "Skipped Empty Rows", "Value": summary["skipped_rows"]},
        {"Metric": "Positive Reviews", "Value": f"{summary['positive_count']} ({summary['positive_pct']}%)"},
        {"Metric": "Negative Reviews", "Value": f"{summary['negative_count']} ({summary['negative_pct']}%)"},
        {"Metric": "Neutral Reviews", "Value": f"{summary['neutral_count']} ({summary['neutral_pct']}%)"},
        {"Metric": "Average VADER Compound Score", "Value": summary["average_compound"]},
        {"Metric": "Exported Rows (After Filters)", "Value": len(filtered)},
    ]
    summary_df = pd.DataFrame(summary_rows)

    rec_rows = []
    for rec in cached.get("recommendations", []):
        rec_rows.append({
            "ID": rec["id"],
            "Priority": rec["priority"],
            "Theme": _sanitize_spreadsheet_text(rec["theme"]),
            "Recommendation": _sanitize_spreadsheet_text(rec["title"]),
            "Evidence From Reviews": _sanitize_spreadsheet_text(rec["evidence"]),
            "Action Steps": _sanitize_spreadsheet_text(" | ".join(rec["action_steps"])),
        })
    rec_df = pd.DataFrame(rec_rows) if rec_rows else pd.DataFrame(
        [{"Notice": "No recommendations generated."}]
    )

    xlsx_buffer = io.BytesIO()
    with pd.ExcelWriter(xlsx_buffer, engine="openpyxl") as writer:
        reviews_df.to_excel(writer, sheet_name="Analyzed Reviews", index=False)
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        rec_df.to_excel(writer, sheet_name="Recommendations", index=False)

        # Auto-adjust column widths cleanly within sensible bounds
        for sheet_name, sheet in writer.sheets.items():
            for col_cells in sheet.columns:
                max_len = max(
                    len(str(cell.value)) if cell.value is not None else 0
                    for cell in col_cells
                )
                col_letter = col_cells[0].column_letter
                sheet.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 55)

    xlsx_buffer.seek(0)
    base_name = os.path.splitext(cached["filename"])[0]
    download_name = f"{secure_filename(base_name) or 'reviews'}_analyzed.xlsx"
    return send_file(
        xlsx_buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=download_name,
    )


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(_error):
    return jsonify({"error": "Uploaded file exceeds the 10 MB maximum size limit."}), 413


@app.errorhandler(404)
def handle_not_found(_error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Requested API endpoint was not found."}), 404
    return render_template("index.html"), 404


@app.errorhandler(500)
def handle_internal_error(_error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "An unexpected server error occurred while processing the request."}), 500
    return "Internal Server Error", 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug_mode)
