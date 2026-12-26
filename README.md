# Insight360 — Enterprise Intelligence Platform

> **Deloitte — Data Analytics & Enterprise AI Portfolio Project**  
> An end-to-end enterprise intelligence suite combining **automated data engineering**, a **strict read-only SQL analytics sandbox**, **Power BI–style interactive dashboards**, **Scikit-learn forecasting & scenario modeling**, **multi-method anomaly detection**, **natural-language-to-SQL**, and **consulting-grade AI business reports**.

---

## Key Capabilities

| Module | What It Does | Core Tech |
| :--- | :--- | :--- |
| **Excel / CSV Ingestion** | Drag-and-drop `.csv`, `.tsv`, and multi-sheet `.xlsx` upload with sheet picker, column sanitization, automatic type/role inference (`date`, `measure`, `dimension`, `id`), and indexed SQLite storage. | Python, Pandas, OpenPyXL, SQLite |
| **Automated Data Cleaning** | Profiles datasets across 4 governance pillars (**Completeness, Uniqueness, Consistency, Type Validity**) with a `0–100` quality score. Runs configurable cleaning rules (deduplication, whitespace trim, casing harmonization, `$` / `%` string parsing, ISO-8601 date standardization, median/mean/mode/Unknown imputation, optional IQR Winsorization) with a **Before vs. After audit log**. | Pandas, NumPy |
| **SQL Analytics Studio** | Interactive SQLite editor with **Schema Explorer**, enterprise **SQL templates** (`CTE`, `LAG()` MoM growth, Pareto 80/20 ABC running sums, `DENSE_RANK()` matrices, margin leakage audits), query history, Table vs. Auto-Chart (`Bar`/`Line`) toggle, and CSV export. Protected by a **read-only SQLite URI + engine-level authorizer + statement validator + timeout handler**. | SQLite (`mode=ro`), SQL, SQLAlchemy |
| **Power BI–Style Dashboard** | Executive KPI ribbon with inline sparklines & deltas, combo trend chart with 3-period moving average toggle, **click-to-cross-filter** bar & donut visuals, conditional heatmap **Performance Matrix**, ranked leaderboard with data bars, dynamic field mapper for arbitrary datasets, and global slicers. | React, TypeScript, Recharts, Tailwind CSS |
| **Power BI Integration Pack** | One-click exports ready for Power BI Desktop: **Star-Schema `.xlsx`** (`Fact_Data`, `Dim_Date`, `KPI_Summary`, `Data_Dictionary`), **DAX Measures Pack** (`.dax`), **Power Query `M` Connector** (`.pq`), and Deloitte-styled **Power BI JSON theme**. | OpenPyXL, DAX, Power Query M |
| **Business Forecasting** | Multi-model time-series forecasting with **walk-forward holdout backtesting** (`MAPE`, `RMSE`, `MAE`, `R²`), comparing **Ridge Regression + Fourier Seasonality**, **Random Forest**, **Gradient Boosting**, **Seasonal Naive + Drift**, and an **inverse-MAPE Weighted Ensemble**. Includes expanding empirical prediction bands (`80%` / `90%` / `95%`), segment scoping, and **What-If Growth Scenario** sliders. | Scikit-learn, NumPy, Pandas |
| **Anomaly Detection** | Unsupervised multivariate & univariate screening using **Isolation Forest**, **Modified Z-Score (MAD)**, **IQR Tukey Fence**, and **Ensemble Consensus** (`≥2 of 3`). Supports per-segment baselines, severity grading, **plain-English root-cause explanations**, financial exposure quantification, and SQLite-persisted triage statuses (`Open` / `Reviewed` / `Dismissed`). | Scikit-learn, NumPy, SQLite |
| **AI Business Reports** | Generates consulting-style executive briefs (*Executive Summary, KPI Scorecard, Segment Performance, Forecast Outlook, Risk Highlights, Data Governance, P1/P2/P3 Quantified Recommendations*). Runs **100% offline** via a deterministic zero-hallucination engine, with optional **Gemini API** narrative polish (`GEMINI_API_KEY`). Exports to **PDF**, **standalone HTML**, **Markdown**, **JSON**, and Print View. | FastAPI, fpdf2, Google GenAI (optional) |
| **Natural-Language-to-SQL** | Translates plain-English questions into verified SQLite queries using live schema & distinct-value inspection (synonyms, aggregations, `LAG()` growth trends, year/relative-month filters, numeric thresholds, top-N, null checks). Optional **Gemini Hybrid** upgrade routes LLM SQL through the exact same read-only validator. Includes **Open in SQL Studio** handoff and Auto-Chart visualization. | Semantic Engine, Gemini (optional), SQLite |

---

## System Architecture

```mermaid
flowchart LR
    U[Executive / Analyst] --> UI["React + TypeScript + Recharts (Vite :5173)"]
    UI --> API["FastAPI REST Layer (:8000)"]
    API --> ING["Ingestion, Profiling & Cleaning (Pandas / NumPy / OpenPyXL)"]
    API --> SQL["Read-Only SQL Sandbox & NL2SQL (SQLite mode=ro + Authorizer)"]
    API --> ML["Forecasting & Anomaly ML (Scikit-learn)"]
    API --> REP["Executive Reporting & Power BI Pack (fpdf2 / OpenPyXL / Optional Gemini)"]
    ING --> DB[("SQLite Analytical DB (WAL)")]
    SQL --> DB
    ML --> DB
    REP --> DB
```

---

## Quickstart (Local)

### Prerequisites
- **Python 3.11+** (tested on Python 3.13.7)
- **Node.js 18+** (tested on Node 24.13.0)

### 1. Run Backend (FastAPI — port 8000)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
# Optional: copy .env.example to .env and set GEMINI_API_KEY for Gemini hybrid narration
uvicorn app.main:app --reload --port 8000
```

> On first launch, Insight360 automatically seeds **two realistic demo datasets** into SQLite and exports downloadable sample files into `sample_data/`:
> - **Enterprise Sales FY2024–2026** (`2,400` transactions with seasonality, growth trends, and injected discount/cost-overrun anomalies)
> - **Raw ERP Extract (Needs Cleaning)** (`318` messy rows with duplicates, `$` currency strings, `%` text, whitespace/casing conflicts, mixed date formats, and missing values)

### 2. Run Frontend (React + Vite — port 5173)

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser. Interactive FastAPI OpenAPI docs are available at **http://localhost:8000/docs**.

### 3. Run Automated Backend Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests\test_insight360.py -v
```

---

## One-Click Windows Launch

From the project root:

```powershell
.\start.ps1
```

---

## Tech Stack

- **Data & ML:** Python, SQL, Pandas, NumPy, Scikit-learn, OpenPyXL, SQLAlchemy
- **Backend & Reporting:** FastAPI, Pydantic v2, Uvicorn, SQLite (WAL + Read-Only URI), fpdf2, Google GenAI (optional), Pytest
- **Frontend & BI:** React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide Icons, Power BI Integration Pack (Star-Schema `.xlsx`, DAX, Power Query `M`, JSON Theme)
- **Interactive Security:** Strict single-statement read-only SQL validation (comment/string stripping, forbidden keyword list, SQLite `mode=ro` URI, engine-level `set_authorizer`, internal metadata isolation, and 5s progress-handler query timeout).

---

## Sample Natural-Language-to-SQL Prompts

- `Show top 5 products by total revenue and profit margin`
- `Monthly revenue growth rate using trend comparison`
- `Which orders have discount greater than 35% and negative profit?`
- `Average order value by customer segment ordered descending`
- `Compare total revenue by region and category in 2025`
- `Total revenue by region for the last 6 months`
- `Check missing null values across columns`

---

## Why Recruiters Value Insight360

- **Enterprise Problem-Solving:** Moves seamlessly from raw messy ERP exports to audited SQL analytics, ML forecasts, anomaly triage, and C-suite PDF briefs.
- **Zero-Hallucination Design:** Both NL2SQL and Executive Reports work 100% offline grounded directly in SQLite telemetry and real ML backtests—no API key required to demo.
- **Production Engineering Rigor:** Strict read-only SQL sandboxing, Pandas 3.x compatibility, modular layered FastAPI services, typed React UI, and automated end-to-end tests.
- **Actionable Power BI Story:** Exports conformed star-schema Excel workbooks, DAX measures, Power Query `M` connectors, and a branded Power BI JSON theme.
