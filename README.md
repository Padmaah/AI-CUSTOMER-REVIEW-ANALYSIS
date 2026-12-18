# PATTENIZER – AI CUSTOMER REVIEW ANALYZER

A modern, full-stack SaaS web application built with **HTML5, CSS3, Vanilla JavaScript, Chart.js, Python, Flask, Pandas, OpenPyXL, and VADER Sentiment Analysis** to analyze customer reviews from CSV and Excel files without any paid APIs or external keys.

---

## Key Features

- **Smart File Ingestion & Validation**: Accepts `.csv`, `.xlsx`, and `.xls` files (up to 10 MB), handles multiple encodings (`utf-8`, `cp1252`, `latin-1`), skips blank rows safely, and auto-detects the review text column (with manual override support).
- **VADER Sentiment Classification**: Evaluates every valid review using VADER (`compound`, `pos`, `neu`, `neg`) and classifies each review into **Positive** (`>= 0.05`), **Negative** (`<= -0.05`), or **Neutral**.
- **Executive Dashboard**: Real-time KPI cards, sentiment share breakdown bar, interactive Doughnut (Pie) chart, and Sentiment Intensity Bar chart.
- **Evidence-Based Customer Insights**: Extracts frequent positive and negative keywords, common complaints, appreciated services, and improvement priorities strictly from the uploaded reviews (never fabricated).
- **Actionable Business Recommendations**: Connects practical recommendations directly to detected themes, mention counts, percentages, and verbatim customer quotes.
- **Review Explorer & Export**: Search by text/author/category, filter by sentiment, sort by score, and export filtered or full results as **CSV** or multi-sheet **Excel (`.xlsx`)**.

---

## Project Structure

```text
DigitifyU/
├── app.py                  # Flask application, REST API routes, and CSV/Excel export
├── analyzer.py             # File validation, Pandas ingestion, column detection, VADER scoring
├── insights.py             # Keyword extraction, theme detection, and evidence-based recommendations
├── requirements.txt        # Python dependencies
├── Procfile                # Production WSGI startup command for Render
├── sample_reviews.csv      # 40 realistic customer reviews for testing
├── .gitignore              # Git ignore rules (.venv, __pycache__, etc.)
├── README.md               # Documentation and deployment guide
├── templates/
│   └── index.html          # Main SaaS dashboard HTML5 page
└── static/
    ├── css/
    │   └── style.css       # Modern white/navy/purple/blue responsive styling
    └── js/
        ├── chart.umd.min.js # Bundled Chart.js v4 library
        └── script.js       # Frontend state management, fetch API calls, and charts
```

---

## Running on Windows (Step-by-Step)

1. **Open PowerShell or Command Prompt** inside the project folder (`DigitifyU`).
2. **Create and activate a virtual environment** (if not already created):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` once, or use `.\.venv\Scripts\activate.bat` in Command Prompt.)*
3. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
4. **Start the Flask application**:
   ```powershell
   python app.py
   ```
5. **Open in your browser**:
   Visit `http://127.0.0.1:5000`

---

## API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the main SaaS dashboard UI |
| `GET` | `/api/health` | Health check JSON |
| `GET` | `/api/download-sample` | Downloads `sample_reviews.csv` |
| `POST` | `/api/preview-columns` | Inspects uploaded CSV/Excel columns and auto-detected review column |
| `POST` | `/api/upload` | Validates, analyzes reviews, extracts insights & recommendations |
| `POST` | `/api/analyze-sample` | Runs full analysis on `sample_reviews.csv` |
| `GET` | `/api/export/csv` | Downloads analyzed (and optionally filtered) reviews as CSV |
| `GET` | `/api/export/excel` | Downloads multi-sheet Excel report (`Analyzed Reviews`, `Summary`, `Recommendations`) |

---

## Deploying to Render (Free Tier)

1. Push this repository to **GitHub**.
2. Sign in to [Render](https://render.com) and click **New + -> Web Service**.
3. Connect your GitHub repository.
4. Use these settings:
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn app:app --bind 0.0.0.0:$PORT`
5. Click **Create Web Service**. Render will build and expose a public HTTPS URL.
