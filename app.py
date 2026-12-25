"""
app.py
------
Flask web server and REST API for PATTENIZER – AI CUSTOMER REVIEW ANALYZER (Version 2).

Retains all Version 1 capabilities and adds:
- Multilingual English / Tamil / Thanglish NLP with praise & complaint separation
- Ambiguous / sarcastic / rating-mismatch review flagging
- Dynamic domain-adaptive topic discovery (hospitals, institutes, any business)
- SQLite multi-business / multi-branch persistence with duplicate prevention
- Reopenable analysis history & monthly / location comparison endpoints
- Individual review reply drafting & persistent editing
- Enhanced filtering (date range, topic, language, sentiment, flagged, search)
- Export as CSV, multi-sheet Excel (.xlsx), and standalone printable HTML/PDF Report
"""

from __future__ import annotations

import html
import io
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from flask import Flask, Response, jsonify, render_template, request, send_file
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
from database import (
    compare_locations,
    compare_monthly,
    create_business,
    delete_analysis,
    delete_business,
    get_analysis_snapshot,
    get_business,
    get_business_workspace_data,
    get_review_by_id,
    init_db,
    list_analyses,
    list_businesses,
    save_analysis_and_merge_reviews,
    update_review_reply,
)
from insights import build_monthly_breakdown, extract_customer_insights
from nlp_engine import generate_reply_draft


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLE_FILE_PATH = os.path.join(BASE_DIR, "sample_reviews.csv")
SAMPLE_DIR = os.path.join(BASE_DIR, "sample_datasets")

SAMPLE_CATALOG = {
    "hospital": {
        "key": "hospital",
        "name": "Apollo Care Clinic – Chennai",
        "location": "Anna Nagar, Chennai",
        "business_type": "Healthcare / Hospital",
        "filename": "apollo_care_chennai.csv",
        "path": os.path.join(SAMPLE_DIR, "apollo_care_chennai.csv"),
        "description": "220 hospital reviews (Oct–Dec 2026) in English, Tamil & Thanglish with mixed & flagged entries.",
    },
    "institute": {
        "key": "institute",
        "name": "SkillForge Institute – Coimbatore",
        "location": "Gandhipuram, Coimbatore",
        "business_type": "Education / Training Institute",
        "filename": "skillforge_institute_coimbatore.csv",
        "path": os.path.join(SAMPLE_DIR, "skillforge_institute_coimbatore.csv"),
        "description": "210 training institute reviews (Oct–Dec 2026) in English, Tamil & Thanglish with mixed & flagged entries.",
    },
    "saas": {
        "key": "saas",
        "name": "Pattenizer SaaS Sample",
        "location": "Demo Dataset (V1)",
        "business_type": "SaaS / Software",
        "filename": "sample_reviews.csv",
        "path": SAMPLE_FILE_PATH,
        "description": "Original Version 1 40-review software customer feedback dataset.",
    },
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_BYTES
app.config["JSON_SORT_KEYS"] = False


def _bootstrap_database() -> None:
    """Initialize SQLite schema and seed 2 demo businesses ONLY on a fresh empty database."""
    init_db()
    if list_businesses():
        return

    for key in ("hospital", "institute"):
        meta = SAMPLE_CATALOG[key]
        if not os.path.isfile(meta["path"]):
            continue
        try:
            biz = create_business(
                name=meta["name"],
                location=meta["location"],
                business_type=meta["business_type"],
            )
            with open(meta["path"], "rb") as fh:
                file_bytes = fh.read()
            df = load_dataframe_from_bytes(file_bytes, meta["filename"])
            analyzed = analyze_reviews_dataframe(df)
            save_analysis_and_merge_reviews(
                business_id=biz["id"],
                filename=meta["filename"],
                analyzed_reviews=analyzed["reviews"],
                file_summary=analyzed["summary"],
                source_type="sample",
                label=f"Initial Seed ({meta['filename']})",
            )
        except Exception as exc:
            print(f"[Bootstrap warning] Could not seed '{key}': {exc}")


_bootstrap_database()


def _sanitize_spreadsheet_text(value: Any) -> Any:
    """Prevent CSV/Excel formula injection on string cells."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _filter_reviews(
    reviews: List[Dict[str, Any]],
    sentiment: str = "ALL",
    search: str = "",
    topic: str = "ALL",
    language: str = "ALL",
    date_from: str = "",
    date_to: str = "",
    flagged_only: bool = False,
) -> List[Dict[str, Any]]:
    """Filter reviews by sentiment, topic, language, date range, flagged status, and search."""
    filtered = reviews

    sent_clean = (sentiment or "ALL").strip().lower()
    if sent_clean == "flagged":
        filtered = [r for r in filtered if r.get("needs_review")]
    elif sent_clean in {"positive", "negative", "neutral", "mixed"}:
        filtered = [r for r in filtered if r["sentiment"].lower() == sent_clean]

    if flagged_only:
        filtered = [r for r in filtered if r.get("needs_review")]

    topic_clean = (topic or "ALL").strip()
    if topic_clean and topic_clean.upper() != "ALL":
        tl = topic_clean.lower()
        filtered = [
            r for r in filtered
            if any(t.lower() == tl for t in (r.get("topics") or []))
            or str(r.get("category", "")).lower() == tl
        ]

    lang_clean = (language or "ALL").strip()
    if lang_clean and lang_clean.upper() != "ALL":
        ll = lang_clean.lower()
        filtered = [r for r in filtered if (r.get("language") or "").lower() == ll]

    df_clean = (date_from or "").strip()
    dt_clean = (date_to or "").strip()
    if df_clean:
        filtered = [r for r in filtered if (r.get("date_iso") or "") >= df_clean]
    if dt_clean:
        filtered = [
            r for r in filtered
            if (r.get("date_iso") or "") and (r.get("date_iso") or "") <= dt_clean
        ]

    search_clean = (search or "").strip().lower()
    if search_clean:
        filtered = [
            r for r in filtered
            if search_clean in r["review_text"].lower()
            or search_clean in str(r.get("category", "")).lower()
            or search_clean in str(r.get("author", "")).lower()
            or search_clean in " ".join(r.get("topics") or []).lower()
            or search_clean in " ".join(r.get("praise_points") or []).lower()
            or search_clean in " ".join(r.get("complaint_points") or []).lower()
            or search_clean in str(r.get("reply_draft", "")).lower()
        ]

    return filtered


def _resolve_active_dataset(args: Any) -> Optional[Dict[str, Any]]:
    """Resolve the dataset payload for exports from either analysis_id or business_id."""
    view_mode = (args.get("view_mode") or "").strip().lower()
    analysis_id = (args.get("analysis_id") or "").strip()
    business_id = (args.get("business_id") or "").strip()

    if view_mode == "snapshot" and analysis_id:
        snap = get_analysis_snapshot(analysis_id)
        if snap:
            return snap

    if business_id:
        try:
            return get_business_workspace_data(business_id)
        except ValueError:
            pass

    if analysis_id:
        snap = get_analysis_snapshot(analysis_id)
        if snap:
            return snap

    businesses = list_businesses()
    if businesses:
        return get_business_workspace_data(businesses[0]["id"])
    return None


def _prepare_export_dataframe(reviews: List[Dict[str, Any]]) -> pd.DataFrame:
    """Build a clean, formula-safe DataFrame containing all Version 2 fields."""
    rows = []
    for r in reviews:
        rows.append({
            "Row #": r["row_number"],
            "Customer": _sanitize_spreadsheet_text(r.get("author", "")),
            "Date": _sanitize_spreadsheet_text(r.get("date_iso") or r.get("date", "")),
            "Month": _sanitize_spreadsheet_text(r.get("month_key", "")),
            "Category": _sanitize_spreadsheet_text(r.get("category", "")),
            "Original Rating": r.get("rating", ""),
            "Language": r.get("language", "English"),
            "Review Text": _sanitize_spreadsheet_text(r["review_text"]),
            "Sentiment": r["sentiment"],
            "Compound Score": r["compound"],
            "Praise Identified": _sanitize_spreadsheet_text(" | ".join(r.get("praise_points") or [])),
            "Complaints Identified": _sanitize_spreadsheet_text(" | ".join(r.get("complaint_points") or [])),
            "Discovered Topics": _sanitize_spreadsheet_text(", ".join(r.get("topics") or [])),
            "Needs Review Flag": "Yes" if r.get("needs_review") else "No",
            "Flag Reasons": _sanitize_spreadsheet_text("; ".join(r.get("flag_reasons") or [])),
            "Confidence": r.get("confidence", "High"),
            "Reply Draft": _sanitize_spreadsheet_text(r.get("reply_draft", "")),
        })
    return pd.DataFrame(rows)


def _render_html_report(payload: Dict[str, Any], filtered: List[Dict[str, Any]], filter_note: str) -> str:
    """Generate a clean, self-contained executive HTML report (printable to PDF)."""
    biz = payload.get("business") or {}
    biz_name = html.escape(biz.get("name") or payload.get("filename") or "Business Report")
    biz_loc = html.escape(biz.get("location") or "")
    biz_domain = html.escape(payload.get("insights", {}).get("detected_domain") or biz.get("business_type") or "General Business")
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    total = len(filtered)
    pos = sum(1 for r in filtered if r["sentiment"] == "Positive")
    neg = sum(1 for r in filtered if r["sentiment"] == "Negative")
    neu = sum(1 for r in filtered if r["sentiment"] == "Neutral")
    mix = sum(1 for r in filtered if r["sentiment"] == "Mixed")
    flagged = sum(1 for r in filtered if r.get("needs_review"))
    replied = sum(1 for r in filtered if (r.get("reply_draft") or "").strip())
    avg_comp = round(sum(float(r["compound"]) for r in filtered) / total, 3) if total else 0.0

    # Recompute insights on the filtered subset so the report matches active filters accurately!
    report_insights = extract_customer_insights([dict(r) for r in filtered])
    complaints = report_insights.get("common_complaints") or []
    strengths = report_insights.get("appreciated_services") or []
    recs = report_insights.get("recommendations") or []
    monthly = report_insights.get("monthly_breakdown") or []

    lang_counts: Dict[str, int] = {}
    for r in filtered:
        lg = r.get("language", "English")
        lang_counts[lg] = lang_counts.get(lg, 0) + 1

    lang_rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{v}</td><td>{round(v / total * 100, 1) if total else 0}%</td></tr>"
        for k, v in sorted(lang_counts.items(), key=lambda x: x[1], reverse=True)
    )

    comp_rows = "".join(
        f"""
        <tr>
          <td><strong>#{c.get('rank', idx)}</strong></td>
          <td><strong>{html.escape(c['theme'])}</strong><br><small style="color:#64748b">{html.escape(', '.join(c.get('keywords', [])[:4]))}</small></td>
          <td>{c['count']} ({c['share_of_negative_pct']}%)</td>
          <td>{c.get('topic_negative_rate', 0)}%</td>
          <td style="font-size:12px;">{html.escape((c.get('sample_reviews') or [{}])[0].get('excerpt', ''))}</td>
        </tr>"""
        for idx, c in enumerate(complaints[:8], start=1)
    ) or "<tr><td colspan='5'>No recurring complaints detected in the selected reviews.</td></tr>"

    month_rows = "".join(
        f"""
        <tr>
          <td>{html.escape(m['month'])}</td>
          <td>{m['total_reviews']}</td>
          <td>{m['positive_count']} ({m['positive_pct']}%)</td>
          <td>{m['mixed_count']} ({m['mixed_pct']}%)</td>
          <td>{m['negative_count']} ({m['negative_pct']}%)</td>
          <td>{m['average_compound']:+.3f}</td>
          <td>{html.escape(m['top_complaint'])}</td>
        </tr>"""
        for m in monthly
    ) or "<tr><td colspan='7'>No dated monthly trend data available.</td></tr>"

    rec_cards = "".join(
        f"""
        <div class="rec-item">
          <div class="rec-head">
            <span class="tag">{html.escape(r['theme'])}</span>
            <span class="prio prio-{html.escape(r['priority'].lower())}">{html.escape(r['priority'])}</span>
          </div>
          <h4>{html.escape(r['title'])}</h4>
          <p>{html.escape(r['evidence'])}</p>
          <ul>{''.join(f'<li>{html.escape(s)}</li>' for s in r.get('action_steps', []))}</ul>
        </div>"""
        for r in recs[:6]
    )

    flagged_list = [r for r in filtered if r.get("needs_review")][:10]
    flagged_rows = "".join(
        f"""
        <tr>
          <td>{r['row_number']}</td>
          <td>{html.escape(r.get('language', ''))}</td>
          <td>{html.escape(r['review_text'])}</td>
          <td>{html.escape('; '.join(r.get('flag_reasons', [])))}</td>
        </tr>"""
        for r in flagged_list
    ) or "<tr><td colspan='4'>No flagged hard-to-interpret reviews in this selection.</td></tr>"

    strength_chips = "".join(
        f"<span class='chip'>{html.escape(s['theme'])} ({s['count']})</span>"
        for s in strengths[:6]
    ) or "<span>No positive topics matched.</span>"

    pct = lambda n: round(n / total * 100, 1) if total else 0.0

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Pattenizer Analysis Report – {biz_name}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; padding: 32px; background: #f8fafc; color: #0f172a; line-height: 1.5; }}
  .page {{ max-width: 980px; margin: 0 auto; background: #fff; padding: 36px; border-radius: 14px; box-shadow: 0 6px 24px rgba(15,23,42,0.08); }}
  .top {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #e2e8f0; padding-bottom: 20px; margin-bottom: 24px; gap: 16px; }}
  .brand {{ font-size: 12px; font-weight: 800; letter-spacing: 0.08em; color: #7c3aed; text-transform: uppercase; }}
  h1 {{ margin: 4px 0 6px; font-size: 26px; }}
  .meta {{ color: #64748b; font-size: 13px; }}
  .print-btn {{ background: #0f172a; color: #fff; border: none; padding: 10px 16px; border-radius: 8px; cursor: pointer; font-weight: 600; }}
  .kpis {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; margin-bottom: 24px; }}
  .kpi {{ border: 1px solid #e2e8f0; border-radius: 10px; padding: 12px; background: #f8fafc; }}
  .kpi .lbl {{ font-size: 11px; color: #64748b; font-weight: 600; text-transform: uppercase; }}
  .kpi .val {{ font-size: 20px; font-weight: 800; margin-top: 4px; }}
  .kpi .sub {{ font-size: 11px; color: #475569; }}
  .bar {{ display: flex; height: 14px; border-radius: 999px; overflow: hidden; margin: 12px 0 24px; background: #e2e8f0; }}
  .b-pos {{ background: #16a34a; }} .b-mix {{ background: #7c3aed; }} .b-neu {{ background: #94a3b8; }} .b-neg {{ background: #dc2626; }}
  h2 {{ font-size: 18px; margin: 28px 0 10px; border-left: 4px solid #7c3aed; padding-left: 10px; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 16px; font-size: 13px; }}
  th, td {{ border-bottom: 1px solid #e2e8f0; padding: 9px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; font-weight: 700; color: #334155; }}
  .chip {{ display: inline-block; background: #dcfce7; color: #166534; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; margin: 3px 6px 3px 0; }}
  .rec-item {{ border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; background: #fcfdff; }}
  .rec-head {{ display: flex; justify-content: space-between; margin-bottom: 6px; }}
  .tag {{ font-size: 11px; font-weight: 700; color: #2563eb; background: #dbeafe; padding: 2px 8px; border-radius: 6px; }}
  .prio {{ font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 6px; }}
  .prio-high {{ background: #fee2e2; color: #b91c1c; }}
  .prio-medium {{ background: #fef3c7; color: #b45309; }}
  .prio-strength, .prio-maintain {{ background: #dcfce7; color: #166534; }}
  .rec-item h4 {{ margin: 4px 0; font-size: 15px; }}
  .rec-item p {{ margin: 4px 0 8px; font-size: 13px; color: #475569; }}
  .rec-item ul {{ margin: 0; padding-left: 18px; font-size: 13px; }}
  .footer {{ margin-top: 30px; padding-top: 14px; border-top: 1px solid #e2e8f0; font-size: 12px; color: #64748b; display: flex; justify-content: space-between; }}
  @media print {{
    body {{ background: #fff; padding: 0; }}
    .page {{ box-shadow: none; padding: 16px; }}
    .print-btn {{ display: none; }}
    .kpis {{ grid-template-columns: repeat(3, 1fr); }}
  }}
</style>
</head>
<body>
<div class="page">
  <div class="top">
    <div>
      <div class="brand">PATTENIZER &bull; AI Customer Review Analyzer (Version 2)</div>
      <h1>{biz_name}</h1>
      <div class="meta">
        {biz_loc + ' &bull; ' if biz_loc else ''}Detected Domain: <strong>{biz_domain}</strong> &bull; Generated: {generated_at}<br>
        Scope: {html.escape(filter_note)}
      </div>
    </div>
    <button class="print-btn" onclick="window.print()">Print / Save as PDF</button>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="lbl">Reviews</div><div class="val">{total}</div><div class="sub">Avg {avg_comp:+.3f}</div></div>
    <div class="kpi"><div class="lbl">Positive</div><div class="val" style="color:#16a34a">{pos}</div><div class="sub">{pct(pos)}%</div></div>
    <div class="kpi"><div class="lbl">Mixed</div><div class="val" style="color:#7c3aed">{mix}</div><div class="sub">{pct(mix)}%</div></div>
    <div class="kpi"><div class="lbl">Neutral</div><div class="val" style="color:#475569">{neu}</div><div class="sub">{pct(neu)}%</div></div>
    <div class="kpi"><div class="lbl">Negative</div><div class="val" style="color:#dc2626">{neg}</div><div class="sub">{pct(neg)}%</div></div>
    <div class="kpi"><div class="lbl">Flagged</div><div class="val" style="color:#d97706">{flagged}</div><div class="sub">{replied} drafted replies</div></div>
  </div>

  <div class="bar">
    <div class="b-pos" style="width:{pct(pos)}%"></div>
    <div class="b-mix" style="width:{pct(mix)}%"></div>
    <div class="b-neu" style="width:{pct(neu)}%"></div>
    <div class="b-neg" style="width:{pct(neg)}%"></div>
  </div>

  <h2>1. Ranked Recurring Complaints (Actual Review Counts)</h2>
  <table>
    <thead><tr><th>Rank</th><th>Topic</th><th>Complaint Count</th><th>Topic Neg %</th><th>Supporting Customer Text</th></tr></thead>
    <tbody>{comp_rows}</tbody>
  </table>

  <h2>2. Top Appreciated Strengths</h2>
  <div style="margin-bottom:14px;">{strength_chips}</div>

  <h2>3. Language Distribution &amp; Monthly Trends</h2>
  <table style="max-width:420px;">
    <thead><tr><th>Language</th><th>Reviews</th><th>Share</th></tr></thead>
    <tbody>{lang_rows}</tbody>
  </table>
  <table>
    <thead><tr><th>Month</th><th>Total</th><th>Positive</th><th>Mixed</th><th>Negative</th><th>Avg Score</th><th>Top Complaint</th></tr></thead>
    <tbody>{month_rows}</tbody>
  </table>

  <h2>4. Actionable Business Recommendations</h2>
  {rec_cards}

  <h2>5. Hard-to-Interpret Reviews Flagged for Verification</h2>
  <table>
    <thead><tr><th>#</th><th>Language</th><th>Review Text</th><th>Flag Reason(s)</th></tr></thead>
    <tbody>{flagged_rows}</tbody>
  </table>

  <div class="footer">
    <span>Generated by Pattenizer – Multilingual AI Customer Review Analyzer</span>
    <span>All metrics derived strictly from uploaded review data</span>
  </div>
</div>
</body>
</html>"""


# ==================== PAGE & HEALTH ROUTES ====================

@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({
        "status": "ok",
        "version": "2.0",
        "application": "PATTENIZER – AI CUSTOMER REVIEW ANALYZER",
    })


# ==================== SAMPLE DATASET ROUTES ====================

@app.route("/api/sample-datasets", methods=["GET"])
def list_sample_datasets():
    items = [
        {
            "key": v["key"],
            "name": v["name"],
            "location": v["location"],
            "business_type": v["business_type"],
            "filename": v["filename"],
            "description": v["description"],
        }
        for v in SAMPLE_CATALOG.values()
        if os.path.isfile(v["path"])
    ]
    return jsonify({"datasets": items})


@app.route("/api/download-sample", methods=["GET"])
@app.route("/api/download-sample/<dataset_key>", methods=["GET"])
def download_sample(dataset_key: str = "saas"):
    meta = SAMPLE_CATALOG.get(dataset_key) or SAMPLE_CATALOG["saas"]
    if not os.path.isfile(meta["path"]):
        return jsonify({"error": "Sample dataset file was not found on the server."}), 404
    return send_file(
        meta["path"],
        mimetype="text/csv",
        as_attachment=True,
        download_name=meta["filename"],
    )


@app.route("/api/analyze-sample", methods=["POST"])
def analyze_sample():
    """Analyze a built-in sample dataset (hospital, institute, or saas) and persist it."""
    body = request.get_json(silent=True) or {}
    dataset_key = (body.get("dataset") or request.args.get("dataset") or "hospital").strip().lower()
    meta = SAMPLE_CATALOG.get(dataset_key) or SAMPLE_CATALOG["hospital"]
    if not os.path.isfile(meta["path"]):
        return jsonify({"error": f"Sample dataset '{dataset_key}' is missing on the server."}), 404

    try:
        biz = create_business(
            name=meta["name"],
            location=meta["location"],
            business_type=meta["business_type"],
        )
        with open(meta["path"], "rb") as fh:
            file_bytes = fh.read()
        df = load_dataframe_from_bytes(file_bytes, meta["filename"])
        analyzed = analyze_reviews_dataframe(df)
        workspace, report = save_analysis_and_merge_reviews(
            business_id=biz["id"],
            filename=meta["filename"],
            analyzed_reviews=analyzed["reviews"],
            file_summary=analyzed["summary"],
            source_type="sample",
            label=f"Sample: {meta['filename']}",
        )
        workspace["upload_report"] = report
        return jsonify(workspace)
    except ReviewValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Could not process sample dataset: {exc}"}), 500


# ==================== BUSINESS / BRANCH WORKSPACE ROUTES ====================

@app.route("/api/businesses", methods=["GET"])
def api_list_businesses():
    return jsonify({"businesses": list_businesses()})


@app.route("/api/businesses", methods=["POST"])
def api_create_business():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    location = (data.get("location") or "").strip()
    biz_type = (data.get("business_type") or "General Business").strip()
    if not name:
        return jsonify({"error": "Please enter a business or branch name."}), 400
    try:
        biz = create_business(name=name, location=location, business_type=biz_type)
        return jsonify({"business": biz}), 201
    except Exception as exc:
        return jsonify({"error": f"Could not create business: {exc}"}), 500


@app.route("/api/businesses/<business_id>/data", methods=["GET"])
def api_business_data(business_id: str):
    try:
        payload = get_business_workspace_data(business_id)
        return jsonify(payload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    except Exception as exc:
        return jsonify({"error": f"Could not load business data: {exc}"}), 500


@app.route("/api/businesses/<business_id>", methods=["DELETE"])
def api_delete_business(business_id: str):
    deleted = delete_business(business_id)
    if not deleted:
        return jsonify({"error": "Business / branch not found."}), 404
    return jsonify({"deleted": True, "business_id": business_id})


# ==================== ANALYSIS HISTORY ROUTES ====================

@app.route("/api/analyses", methods=["GET"])
def api_list_analyses():
    business_id = (request.args.get("business_id") or "").strip() or None
    return jsonify({"analyses": list_analyses(business_id=business_id)})


@app.route("/api/analyses/<analysis_id>", methods=["GET"])
def api_get_analysis(analysis_id: str):
    snap = get_analysis_snapshot(analysis_id)
    if not snap:
        return jsonify({"error": "Saved analysis not found."}), 404
    return jsonify(snap)


@app.route("/api/analyses/<analysis_id>", methods=["DELETE"])
def api_delete_analysis(analysis_id: str):
    deleted = delete_analysis(analysis_id)
    if not deleted:
        return jsonify({"error": "Saved analysis not found."}), 404
    return jsonify({"deleted": True, "analysis_id": analysis_id})


# ==================== UPLOAD & COLUMN INSPECTION ROUTES ====================

@app.route("/api/preview-columns", methods=["POST"])
def preview_columns():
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
    """
    Validate, analyze, deduplicate, and persist uploaded reviews into a
    selected or newly created business/branch workspace.
    """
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
    business_id = request.form.get("business_id", "").strip() or None
    new_biz_name = request.form.get("new_business_name", "").strip()
    new_biz_loc = request.form.get("branch_location", "").strip()
    analysis_label = request.form.get("analysis_label", "").strip() or None

    try:
        file_bytes = uploaded.read()
        df = load_dataframe_from_bytes(file_bytes, safe_name)
        analyzed = analyze_reviews_dataframe(df, preferred_column=preferred_column)

        # Resolve target business/branch
        if new_biz_name:
            biz = create_business(name=new_biz_name, location=new_biz_loc)
            business_id = biz["id"]
        elif business_id:
            if not get_business(business_id):
                return jsonify({"error": "Selected business/branch does not exist."}), 404
        else:
            existing = list_businesses()
            if existing:
                business_id = existing[0]["id"]
            else:
                default_name = os.path.splitext(safe_name)[0].replace("_", " ").replace("-", " ").title()
                biz = create_business(name=default_name or "Default Business")
                business_id = biz["id"]

        workspace, report = save_analysis_and_merge_reviews(
            business_id=business_id,
            filename=safe_name,
            analyzed_reviews=analyzed["reviews"],
            file_summary=analyzed["summary"],
            source_type="upload",
            label=analysis_label or safe_name,
        )
        workspace["upload_report"] = report
        return jsonify(workspace)
    except ReviewValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Failed to analyze file: {exc}"}), 500


# ==================== COMPARISON ROUTES ====================

@app.route("/api/compare/locations", methods=["GET"])
def api_compare_locations():
    raw_ids = (request.args.get("ids") or "").strip()
    id_list = [i.strip() for i in raw_ids.split(",") if i.strip()] if raw_ids else None
    return jsonify(compare_locations(business_ids=id_list))


@app.route("/api/compare/monthly", methods=["GET"])
def api_compare_monthly():
    business_id = (request.args.get("business_id") or "").strip() or None
    month_a = (request.args.get("month_a") or "").strip() or None
    month_b = (request.args.get("month_b") or "").strip() or None
    return jsonify(compare_monthly(business_id=business_id, month_a=month_a, month_b=month_b))


# ==================== REVIEW REPLY DRAFTING ROUTES ====================

@app.route("/api/reviews/<review_id>/draft-reply", methods=["POST"])
def api_generate_reply_draft(review_id: str):
    review = get_review_by_id(review_id)
    if not review:
        return jsonify({"error": "Review record not found."}), 404
    body = request.get_json(silent=True) or {}
    tone = (body.get("tone") or "professional").strip().lower()
    draft = generate_reply_draft(
        review=review,
        business_name=review.get("business_name") or "Our Team",
        tone=tone,
    )
    return jsonify({"review_id": review_id, "tone": tone, "draft": draft})


@app.route("/api/reviews/<review_id>/reply", methods=["PUT"])
def api_save_review_reply(review_id: str):
    body = request.get_json(silent=True) or {}
    reply_text = body.get("reply_draft", "")
    if not isinstance(reply_text, str):
        return jsonify({"error": "Reply draft must be text."}), 400
    updated = update_review_reply(review_id, reply_text)
    if not updated:
        return jsonify({"error": "Review record not found."}), 404
    return jsonify({"saved": True, "review": updated})


# ==================== EXPORT & REPORT ROUTES ====================

def _extract_filter_args():
    return {
        "sentiment": request.args.get("sentiment", "ALL"),
        "search": request.args.get("search", ""),
        "topic": request.args.get("topic", "ALL"),
        "language": request.args.get("language", "ALL"),
        "date_from": request.args.get("date_from", ""),
        "date_to": request.args.get("date_to", ""),
        "flagged_only": request.args.get("flagged", "").lower() in ("1", "true", "yes"),
    }


def _describe_filters(fargs: Dict[str, Any]) -> str:
    parts = []
    if fargs["sentiment"] and fargs["sentiment"].upper() != "ALL":
        parts.append(f"Sentiment: {fargs['sentiment']}")
    if fargs["topic"] and fargs["topic"].upper() != "ALL":
        parts.append(f"Topic: {fargs['topic']}")
    if fargs["language"] and fargs["language"].upper() != "ALL":
        parts.append(f"Language: {fargs['language']}")
    if fargs["date_from"] or fargs["date_to"]:
        parts.append(f"Dates: {fargs['date_from'] or 'start'} to {fargs['date_to'] or 'end'}")
    if fargs["search"]:
        parts.append(f"Search: '{fargs['search']}'")
    return " | ".join(parts) if parts else "All reviews (unfiltered)"


@app.route("/api/export/csv", methods=["GET"])
def export_csv():
    dataset = _resolve_active_dataset(request.args)
    if dataset is None:
        return jsonify({"error": "No active analysis found to export."}), 404

    fargs = _extract_filter_args()
    filtered = _filter_reviews(dataset["reviews"], **fargs)
    if not filtered:
        return jsonify({"error": "No reviews match the current filter criteria for export."}), 400

    export_df = _prepare_export_dataframe(filtered)
    csv_buffer = io.BytesIO()
    csv_buffer.write(export_df.to_csv(index=False).encode("utf-8-sig"))
    csv_buffer.seek(0)

    base = (dataset.get("business") or {}).get("name") or os.path.splitext(dataset["filename"])[0]
    download_name = f"{secure_filename(base) or 'reviews'}_v2_analyzed.csv"
    return send_file(
        csv_buffer,
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name=download_name,
    )


@app.route("/api/export/excel", methods=["GET"])
def export_excel():
    dataset = _resolve_active_dataset(request.args)
    if dataset is None:
        return jsonify({"error": "No active analysis found to export."}), 404

    fargs = _extract_filter_args()
    filtered = _filter_reviews(dataset["reviews"], **fargs)
    if not filtered:
        return jsonify({"error": "No reviews match the current filter criteria for export."}), 400

    reviews_df = _prepare_export_dataframe(filtered)
    filtered_insights = extract_customer_insights([dict(r) for r in filtered])
    biz = dataset.get("business") or {}
    total = len(filtered)
    pos = sum(1 for r in filtered if r["sentiment"] == "Positive")
    mix = sum(1 for r in filtered if r["sentiment"] == "Mixed")
    neu = sum(1 for r in filtered if r["sentiment"] == "Neutral")
    neg = sum(1 for r in filtered if r["sentiment"] == "Negative")
    flagged = sum(1 for r in filtered if r.get("needs_review"))
    replied = sum(1 for r in filtered if (r.get("reply_draft") or "").strip())

    summary_rows = [
        {"Metric": "Business / Branch", "Value": biz.get("name", dataset["filename"])},
        {"Metric": "Location", "Value": biz.get("location", "")},
        {"Metric": "Detected Business Domain", "Value": filtered_insights.get("detected_domain", "General Business")},
        {"Metric": "Active Filter Scope", "Value": _describe_filters(fargs)},
        {"Metric": "Exported Reviews", "Value": total},
        {"Metric": "Positive", "Value": f"{pos} ({round(pos / total * 100, 1)}%)"},
        {"Metric": "Mixed (Praise + Complaint)", "Value": f"{mix} ({round(mix / total * 100, 1)}%)"},
        {"Metric": "Neutral", "Value": f"{neu} ({round(neu / total * 100, 1)}%)"},
        {"Metric": "Negative", "Value": f"{neg} ({round(neg / total * 100, 1)}%)"},
        {"Metric": "Flagged (Needs Review)", "Value": flagged},
        {"Metric": "Reviews with Drafted Replies", "Value": replied},
        {"Metric": "Average Sentiment Score", "Value": round(sum(float(r["compound"]) for r in filtered) / total, 4)},
    ]
    summary_df = pd.DataFrame(summary_rows)

    comp_rows = [
        {
            "Rank": c.get("rank", idx),
            "Topic": _sanitize_spreadsheet_text(c["theme"]),
            "Complaint Review Count": c["count"],
            "Share of Complaints (%)": c["share_of_negative_pct"],
            "Topic Negative Rate (%)": c.get("topic_negative_rate", 0),
            "Observed Keywords": _sanitize_spreadsheet_text(", ".join(c.get("keywords", []))),
            "Sample Supporting Text": _sanitize_spreadsheet_text(
                (c.get("sample_reviews") or [{}])[0].get("excerpt", "")
            ),
        }
        for idx, c in enumerate(filtered_insights.get("common_complaints", []), start=1)
    ]
    complaints_df = pd.DataFrame(comp_rows) if comp_rows else pd.DataFrame([{"Notice": "No complaints found."}])

    monthly_rows = [
        {
            "Month": m["month"],
            "Total Reviews": m["total_reviews"],
            "Positive": m["positive_count"],
            "Mixed": m["mixed_count"],
            "Neutral": m["neutral_count"],
            "Negative": m["negative_count"],
            "Positive %": m["positive_pct"],
            "Negative %": m["negative_pct"],
            "Avg Compound": m["average_compound"],
            "Top Complaint": _sanitize_spreadsheet_text(m["top_complaint"]),
        }
        for m in build_monthly_breakdown(filtered)
    ]
    monthly_df = pd.DataFrame(monthly_rows) if monthly_rows else pd.DataFrame([{"Notice": "No dated monthly rows."}])

    rec_rows = [
        {
            "ID": rec["id"],
            "Priority": rec["priority"],
            "Topic": _sanitize_spreadsheet_text(rec["theme"]),
            "Recommendation": _sanitize_spreadsheet_text(rec["title"]),
            "Evidence": _sanitize_spreadsheet_text(rec["evidence"]),
            "Action Steps": _sanitize_spreadsheet_text(" | ".join(rec.get("action_steps", []))),
        }
        for rec in filtered_insights.get("recommendations", [])
    ]
    rec_df = pd.DataFrame(rec_rows) if rec_rows else pd.DataFrame([{"Notice": "No recommendations."}])

    xlsx_buffer = io.BytesIO()
    with pd.ExcelWriter(xlsx_buffer, engine="openpyxl") as writer:
        reviews_df.to_excel(writer, sheet_name="Analyzed Reviews", index=False)
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        complaints_df.to_excel(writer, sheet_name="Complaint Rankings", index=False)
        monthly_df.to_excel(writer, sheet_name="Monthly Trends", index=False)
        rec_df.to_excel(writer, sheet_name="Recommendations", index=False)

        for sheet in writer.sheets.values():
            for col_cells in sheet.columns:
                max_len = max(len(str(cell.value)) if cell.value is not None else 0 for cell in col_cells)
                sheet.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 4, 14), 56)

    xlsx_buffer.seek(0)
    base = biz.get("name") or os.path.splitext(dataset["filename"])[0]
    download_name = f"{secure_filename(base) or 'reviews'}_v2_report.xlsx"
    return send_file(
        xlsx_buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=download_name,
    )


@app.route("/api/export/report", methods=["GET"])
def export_html_report():
    """Download a standalone styled Executive HTML Report (printable to PDF)."""
    dataset = _resolve_active_dataset(request.args)
    if dataset is None:
        return jsonify({"error": "No active analysis found to generate a report."}), 404

    fargs = _extract_filter_args()
    filtered = _filter_reviews(dataset["reviews"], **fargs)
    if not filtered:
        return jsonify({"error": "No reviews match the current filter criteria for report export."}), 400

    html_doc = _render_html_report(dataset, filtered, _describe_filters(fargs))
    base = (dataset.get("business") or {}).get("name") or os.path.splitext(dataset["filename"])[0]
    filename = f"{secure_filename(base) or 'reviews'}_executive_report.html"

    inline = request.args.get("preview", "").lower() in ("1", "true")
    headers = {}
    if not inline:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(html_doc, mimetype="text/html; charset=utf-8", headers=headers)


# ==================== ERROR HANDLERS ====================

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
