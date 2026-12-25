# PATTENIZER – AI CUSTOMER REVIEW ANALYZER (Version 2)

A modern, full-stack web application built with **Flask, Pandas, OpenPyXL, SQLite, Chart.js, Vanilla JavaScript, and a Multilingual NLP Engine (VADER + Tamil/Thanglish Lexicons)** — zero paid APIs or external keys required.

---

## What Changed in Version 2 (DigitifyU Round 2)

1. **Understand Customer Meaning (`nlp_engine.py`)**
   - Detects **English, Tamil script (தமிழ்), Thanglish (romanized Tamil), Tamil + English**, and **Unknown/Symbols**.
   - Applies multilingual phrase/token sentiment lexicons with negation handling (e.g., *"nalla illa"*, *"சுத்தமாக இல்லை"*).
   - Splits reviews across contrast conjunctions (`but`, `however`, `aana`, `aanal`, `ஆனால்`, punctuation) to **identify praise and complaints separately within the same review** (`Mixed` sentiment).
   - Neutralizes false-positive domain phrases like hospital *"Block B"* before VADER scoring.
   - **Flags difficult-to-interpret reviews** (very short/vague text, emoji-only rows, sarcasm cues, and rating-vs-text mismatches) with explicit human-readable reasons.

2. **Adapt to Different Businesses (`insights.py`)**
   - Auto-detects business domain (*Healthcare / Hospital*, *Education / Training Institute*, *Hospitality / Restaurant*, *Retail / E-commerce*, *SaaS / Software*, or *General Business*).
   - Combines broad cross-industry operational clusters with **data-driven dynamic topic discovery** (mines frequent unigrams, bigrams, and uploaded category columns directly from the reviews — works on any unseen business dataset!).

3. **Save and Compare Reviews (`database.py`)**
   - SQLite persistence maintains **separate records for multiple businesses or branches** (pre-seeded on first run with *Apollo Care Clinic – Chennai* [220 reviews] and *SkillForge Institute – Coimbatore* [210 reviews]).
   - **Zero-duplicate ingestion**: SHA-256 content hashing + `UNIQUE(business_id, content_hash)` skips duplicate reviews automatically when appending new uploads.
   - **Reopen earlier analyses** from the History & Compare tab.
   - **Compare locations/businesses side-by-side** (grouped chart + KPI table) and **compare monthly trends** (`Month A vs Month B` deltas).

4. **Turn Feedback Into Actions**
   - **Ranked recurring complaints** ordered strictly by actual review counts (including complaint clauses extracted from `Mixed` reviews!), % share, keywords, verbatim supporting quotes, and a one-click *View all matching reviews* filter jump.
   - Domain-aware, evidence-backed improvement recommendations.
   - **Draft & edit individual review replies** (smart generator in *Professional English*, *Warm/Empathetic*, or *Bilingual Thanglish*), persisted in SQLite and included in exports.

5. **Reliable Results & Exports**
   - Clear error messages for empty, headers-only, blank-row, binary, corrupt, wrong-format, or numeric-only files.
   - Handles **200+ reviews in a single upload** smoothly with pagination (50 reviews/page).
   - Filter by **date range, topic, language, sentiment (incl. Mixed & Flagged), and keyword search**.
   - Download filtered or full results as **CSV**, **multi-sheet Excel (`.xlsx`)**, or a standalone **Executive HTML Report (printable to PDF)**.

---

## Project Structure

```text
DigitifyU/
├── app.py                   # Flask server, REST API, SQLite bootstrap & CSV/Excel/HTML reports
├── nlp_engine.py            # Multilingual EN/Tamil/Thanglish NLP, mixed split, flagging & reply drafts
├── analyzer.py              # File validation, date parsing, dedupe hashing & summary aggregation
├── insights.py              # Dynamic topic discovery, complaint ranking & recommendations
├── database.py              # SQLite persistence for businesses, reviews, history & comparisons
├── sample_reviews.csv       # Original V1 SaaS sample dataset (40 reviews)
├── sample_datasets/
│   ├── apollo_care_chennai.csv           # 220 multilingual hospital reviews (Oct–Dec 2026)
│   └── skillforge_institute_coimbatore.csv # 210 multilingual institute reviews (Oct–Dec 2026)
├── requirements.txt         # Python dependencies
├── Procfile                 # Production Gunicorn startup command for Render
├── templates/
│   └── index.html           # Dashboard, Upload, Explorer, Insights, Compare & Reply Modal UI
└── static/
    ├── css/style.css        # Modern SaaS responsive stylesheet (V1 + V2 styles)
    └── js/
        ├── chart.umd.min.js # Bundled Chart.js v4
        └── script.js        # Frontend state, filters, pagination, charts & API integration
```

---

## Running Locally on Windows

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`.

---

## Deploying Updates to Render

1. Commit and push your updated files to GitHub:
   ```powershell
   git add .
   git commit -m "Upgrade Pattenizer to Version 2"
   git push origin main
   ```
2. Render automatically rebuilds and redeploys using:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn app:app --bind 0.0.0.0:$PORT`
3. Verify the live HTTPS URL from another device/browser.

> Note: On Render's free tier, the filesystem is ephemeral on redeploys. The app automatically initializes SQLite and seeds the two sample workspaces on startup, and you can also set a `DATABASE_PATH` environment variable pointing to a Render Persistent Disk if desired.
