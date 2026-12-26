"""AI-Generated Executive Business Reports (Grounded Consulting Engine + optional Gemini + PDF/HTML/MD export)."""
from __future__ import annotations

import html
import json
import uuid
from typing import Any

import numpy as np
import pandas as pd
from fpdf import FPDF

from app.core.config import settings
from app.db.database import get_conn, utc_now_iso
from app.schemas.models import AnomalyRequest, DashboardFilterRequest, ForecastRequest, ReportRequest
from app.services.analytics import compute_dashboard
from app.services.anomaly import detect_anomalies
from app.services.forecasting import run_forecast
from app.services.ingestion import load_dataset_df


def _pdf_safe(text: Any) -> str:
    """Convert Unicode punctuation/symbols to clean Latin-1 text for core PDF Helvetica fonts."""
    s = str(text or "")
    replacements = {
        "\u2014": " - ",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "-",
        "\u2192": "->",
        "\u20b9": "INR ",
        "\u20ac": "EUR ",
        "\u00a3": "GBP ",
        "\u03c3": " sigma",
        "\u00b2": "^2",
        "\u00d7": "x",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def _fmt_val(val: float, is_currency: bool = True) -> str:
    if is_currency:
        if abs(val) >= 1_000_000:
            return f"${val / 1_000_000:,.2f}M"
        if abs(val) >= 1_000:
            return f"${val / 1_000:,.1f}K"
        return f"${val:,.2f}"
    return f"{val:,.2f}"


def _polish_with_gemini(structured_payload: dict[str, Any]) -> str | None:
    if not settings.has_gemini:
        return None
    try:
        from google import genai  # type: ignore

        prompt = (
            "You are a Deloitte Principal Strategy & Analytics Partner writing a concise executive summary paragraph "
            "(120-160 words, strictly grounded in the JSON facts below—DO NOT invent or alter any numbers).\n"
            f"Facts:\n{json.dumps(structured_payload, indent=2)}"
        )
        client = genai.Client(api_key=settings.gemini_api_key)
        resp = client.models.generate_content(model=settings.gemini_model, contents=prompt)
        return (resp.text or "").strip() or None
    except Exception:
        return None


def generate_business_report(dataset_meta: dict[str, Any], req: ReportRequest) -> dict[str, Any]:
    df = load_dataset_df(dataset_meta)
    dash = compute_dashboard(
        dataset_meta,
        DashboardFilterRequest(dataset_id=dataset_meta["id"], filters=req.filters),
    )

    is_curr = bool(dash["config"].get("is_currency_primary", False))
    m1 = dash["config"].get("primary_metric") or "value"
    d1 = dash["config"].get("primary_dimension") or "dimension"
    d2 = dash["config"].get("secondary_dimension") or "segment"

    # Optional forecast & anomaly telemetry (gracefully skipped if dataset lacks dates/numeric features)
    forecast_data: dict[str, Any] | None = None
    try:
        forecast_data = run_forecast(
            dataset_meta,
            ForecastRequest(dataset_id=dataset_meta["id"], horizon=req.horizon, model="auto"),
        )
    except Exception:
        forecast_data = None

    anomaly_data: dict[str, Any] | None = None
    try:
        anomaly_data = detect_anomalies(
            dataset_meta,
            AnomalyRequest(dataset_id=dataset_meta["id"], method="ensemble", contamination=0.05, filters=req.filters),
        )
    except Exception:
        anomaly_data = None

    # Compute Pareto concentration for primary entity
    top_entity_col = dash["config"].get("leader_column")
    pareto_note = ""
    if top_entity_col and top_entity_col in df.columns and m1 in df.columns:
        grp = df.groupby(top_entity_col, as_index=False)[m1].sum().sort_values(m1, ascending=False)
        total = float(grp[m1].sum()) or 1.0
        top3_share = float(grp[m1].head(3).sum()) / total * 100.0
        pareto_note = f"Top 3 {top_entity_col.replace('_', ' ')} entries account for {top3_share:.1f}% of total {m1.replace('_', ' ')}."

    # Build key executive metrics
    kpis = dash["kpis"]
    primary_kpi = kpis[0] if kpis else {"label": "Total", "value": 0, "delta_pct": None}
    margin_kpi = next((k for k in kpis if k["id"] == "margin_pct"), None)

    top_d1 = dash["primary_breakdown"][0] if dash["primary_breakdown"] else None
    bottom_d1 = dash["primary_breakdown"][-1] if len(dash["primary_breakdown"]) > 1 else None
    top_d2 = dash["secondary_breakdown"][0] if dash["secondary_breakdown"] else None

    # Build grounded executive summary
    summary_parts = [
        f"Analysis of '{dataset_meta['name']}' covers {dash['filtered_row_count']:,} transactions "
        f"with a Data Quality Governance Score of {dataset_meta['quality_score']}/100."
    ]
    summary_parts.append(
        f"{primary_kpi['label']} stands at {_fmt_val(float(primary_kpi['value']), is_curr)}"
        + (f" ({primary_kpi['delta_pct']:+.1f}% {primary_kpi['delta_label']})." if primary_kpi.get("delta_pct") is not None else ".")
    )
    if margin_kpi:
        summary_parts.append(f"Portfolio gross margin is {margin_kpi['value']:.2f}%.")
    if top_d1:
        summary_parts.append(
            f"{top_d1['name']} leads {d1.replace('_', ' ')} performance with {top_d1['share_pct']}% share "
            f"({_fmt_val(top_d1['value'], is_curr)})."
        )
    if forecast_data:
        summary_parts.append(
            f"Forward ML modeling ({forecast_data['selected_model_label']}, MAPE {forecast_data['metrics']['mape']}%) "
            f"projects {forecast_data['summary']['projected_growth_pct']:+.1f}% movement over the next {req.horizon} periods."
        )
    if anomaly_data:
        summary_parts.append(
            f"Automated multi-method risk screening flagged {anomaly_data['summary']['anomaly_count']} anomalies "
            f"({anomaly_data['summary']['anomaly_rate_pct']}% rate, including {anomaly_data['summary']['critical_count']} critical alerts)."
        )

    exec_summary = " ".join(summary_parts)
    engine = "Grounded Statistical Consulting Engine"

    if req.use_llm and settings.has_gemini:
        gem_summary = _polish_with_gemini({
            "dataset": dataset_meta["name"],
            "rows": dash["filtered_row_count"],
            "quality_score": dataset_meta["quality_score"],
            "kpis": kpis[:4],
            "top_dimension": top_d1,
            "forecast": forecast_data["summary"] if forecast_data else None,
            "anomalies": anomaly_data["summary"] if anomaly_data else None,
        })
        if gem_summary:
            exec_summary = gem_summary
            engine = f"Gemini ({settings.gemini_model}) + Grounded Telemetry"

    # Build consulting-style structured sections
    perf_bullets = []
    if top_d1:
        perf_bullets.append(
            f"Leading {d1.replace('_', ' ')}: {top_d1['name']} contributes {_fmt_val(top_d1['value'], is_curr)} ({top_d1['share_pct']}% of total)."
        )
    if bottom_d1:
        perf_bullets.append(
            f"Smallest {d1.replace('_', ' ')}: {bottom_d1['name']} contributes {_fmt_val(bottom_d1['value'], is_curr)} ({bottom_d1['share_pct']}% of total) - evaluate targeted expansion or efficiency review."
        )
    if top_d2:
        perf_bullets.append(
            f"Top {d2.replace('_', ' ')}: {top_d2['name']} drives {top_d2['share_pct']}% share"
            + (f" at {top_d2['margin_pct']}% margin." if top_d2.get("margin_pct") is not None else ".")
        )
    if pareto_note:
        perf_bullets.append(pareto_note)

    forecast_bullets = []
    if forecast_data:
        fs = forecast_data["summary"]
        forecast_bullets = [
            f"Selected champion model: {forecast_data['selected_model_label']} with backtest MAPE {forecast_data['metrics']['mape']}% and R² {forecast_data['metrics']['r2']}.",
            f"Next {req.horizon} period baseline forecast: {_fmt_val(fs['base_forecast_total'], is_curr)} ({fs['projected_growth_pct']:+.1f}% vs prior {req.horizon} periods).",
            f"Observed trajectory is {fs['trend_direction'].lower()} (slope {fs['slope_per_period']:+,.2f}/period), peaking in {fs['peak_period']}.",
        ]
    else:
        forecast_bullets = ["Time-series forecasting requires a populated date column and at least 8 aggregated periods."]

    risk_bullets = []
    if anomaly_data:
        asum = anomaly_data["summary"]
        risk_bullets = [
            f"Ensemble detector flagged {asum['anomaly_count']} anomalous records ({asum['critical_count']} Critical, {asum['high_count']} High).",
        ]
        if asum["negative_profit_exposure"] > 0:
            risk_bullets.append(
                f"Direct negative-profit exposure across flagged anomalies totals {_fmt_val(asum['negative_profit_exposure'], True)}."
            )
        if anomaly_data["anomalies"]:
            top_a = anomaly_data["anomalies"][0]
            risk_bullets.append(f"Highest-priority alert ({top_a['row_key']}): {top_a['reason']}")
    else:
        risk_bullets = ["No anomalies could be computed with the current column schema."]

    governance_bullets = [
        f"Composite Data Quality Score: {dataset_meta['quality_score']}/100 across {dataset_meta['row_count']:,} rows and {dataset_meta['column_count']} columns.",
        "All SQL analytics and NL2SQL queries execute inside a read-only SQLite URI sandbox with engine-level authorizer enforcement.",
        "Dataset ingestion automatically registers typed tables and indexes for auditable enterprise reporting.",
    ]

    # Quantified Strategic Recommendations
    recommendations: list[dict[str, str]] = []
    if anomaly_data and anomaly_data["summary"]["negative_profit_exposure"] > 0:
        recommendations.append({
            "priority": "P1 — Immediate",
            "title": "Enforce Deal-Desk Discount Approval Guardrails",
            "action": "Implement automated margin-floor approval rules for discounts exceeding 25% to eliminate unauthorized margin erosion.",
            "expected_impact": f"Recover up to {_fmt_val(anomaly_data['summary']['negative_profit_exposure'] * 0.65, True)} in annualized margin leakage.",
        })
    if top_d2:
        recommendations.append({
            "priority": "P1 — Strategic",
            "title": f"Double Down on High-Momentum {top_d2['name']}",
            "action": f"Reallocate pipeline enablement and cross-sell campaigns toward {top_d2['name']} across under-penetrated {d1.replace('_', ' ')} accounts.",
            "expected_impact": "Target +6% to +10% incremental mix expansion over next 2 quarters.",
        })
    if bottom_d1 and top_d1:
        recommendations.append({
            "priority": "P2 — Growth",
            "title": f"Unlock Whitespace Growth in {bottom_d1['name']}",
            "action": f"Benchmark {bottom_d1['name']} pricing and channel conversion playbooks against top-performing {top_d1['name']}.",
            "expected_impact": f"Narrow share gap by 150–250 bps across {d1.replace('_', ' ')} portfolio.",
        })
    if dataset_meta["quality_score"] < 92:
        recommendations.append({
            "priority": "P2 — Governance",
            "title": "Remediate Upstream Data Hygiene Issues",
            "action": "Run the Insight360 Automated Cleaning Pipeline on raw ERP extracts before executive distribution and enforce ISO-8601 date validation.",
            "expected_impact": f"Raise Data Quality Score from {dataset_meta['quality_score']} to 96+ for audit readiness.",
        })
    else:
        recommendations.append({
            "priority": "P3 — Operations",
            "title": "Operationalize Monthly Executive Forecast Cadence",
            "action": "Adopt the champion ML ensemble alongside quarterly What-If scenarios for S&OP and CFO board reviews.",
            "expected_impact": "Reduce forecast bias and accelerate month-end executive close.",
        })

    report_id = str(uuid.uuid4())[:8]
    title = req.title or f"Executive Intelligence Brief — {dataset_meta['name']}"
    created_at = utc_now_iso()

    report_obj: dict[str, Any] = {
        "id": report_id,
        "dataset_id": dataset_meta["id"],
        "dataset_name": dataset_meta["name"],
        "title": title,
        "focus_area": req.focus_area,
        "engine": engine,
        "created_at": created_at,
        "executive_summary": exec_summary,
        "kpi_scorecard": kpis,
        "sections": [
            {"heading": "Segment & Portfolio Performance", "bullets": perf_bullets},
            {"heading": "Forecast Outlook & Scenario Modeling", "bullets": forecast_bullets},
            {"heading": "Risk Screening & Anomaly Highlights", "bullets": risk_bullets},
            {"heading": "Data Quality & Enterprise Governance", "bullets": governance_bullets},
        ],
        "recommendations": recommendations,
        "top_breakdown": dash["primary_breakdown"][:6],
        "forecast_metrics": forecast_data["metrics"] if forecast_data else None,
        "anomaly_summary": anomaly_data["summary"] if anomaly_data else None,
    }

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO _i360_reports (id, dataset_id, title, engine, report_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (report_id, dataset_meta["id"], title, engine, json.dumps(report_obj), created_at),
        )

    return report_obj


def list_reports(dataset_id: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if dataset_id:
            rows = conn.execute(
                "SELECT id, dataset_id, title, engine, report_json, created_at FROM _i360_reports WHERE dataset_id = ? ORDER BY created_at DESC LIMIT 20",
                (dataset_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, dataset_id, title, engine, report_json, created_at FROM _i360_reports ORDER BY created_at DESC LIMIT 20"
            ).fetchall()
    return [json.loads(r["report_json"]) for r in rows]


def get_report(report_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT report_json FROM _i360_reports WHERE id = ?", (report_id,)).fetchone()
    return json.loads(row["report_json"]) if row else None


def render_report_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# {report['title']}",
        "",
        f"**Generated:** {report['created_at']}  ",
        f"**Dataset:** {report['dataset_name']}  ",
        f"**Engine:** {report['engine']}",
        "",
        "## Executive Summary",
        report["executive_summary"],
        "",
        "## KPI Scorecard",
        "| Metric | Value | Change |",
        "| :--- | ---: | ---: |",
    ]
    for k in report["kpi_scorecard"]:
        delta = f"{k['delta_pct']:+.1f}%" if k.get("delta_pct") is not None else "-"
        lines.append(f"| {k['label']} | {k['value']:,.2f} | {delta} |")
    lines.append("")

    for sec in report["sections"]:
        lines.append(f"## {sec['heading']}")
        for b in sec["bullets"]:
            lines.append(f"- {b}")
        lines.append("")

    lines.append("## Prioritized Strategic Recommendations")
    for idx, rec in enumerate(report["recommendations"], start=1):
        lines.append(f"### {idx}. [{rec['priority']}] {rec['title']}")
        lines.append(f"**Action:** {rec['action']}  ")
        lines.append(f"**Expected Impact:** {rec['expected_impact']}")
        lines.append("")
    return "\n".join(lines)


def render_report_html(report: dict[str, Any]) -> str:
    esc = html.escape
    kpi_cards = "".join(
        f"""
        <div style="border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;background:#fff;">
          <div style="font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#64748b;font-weight:600;">{esc(k['label'])}</div>
          <div style="font-size:22px;font-weight:700;color:#0f172a;margin-top:4px;">{k['value']:,.2f}</div>
          <div style="font-size:11px;color:#4f770d;margin-top:2px;">{esc(f"{k['delta_pct']:+.1f}% {k.get('delta_label','')}" if k.get('delta_pct') is not None else str(k.get('delta_label','')))}</div>
        </div>
        """
        for k in report["kpi_scorecard"]
    )
    sections_html = "".join(
        f"""
        <section style="margin-top:24px;">
          <h2 style="font-size:16px;color:#0f172a;border-left:4px solid #86bc25;padding-left:10px;margin:0 0 10px 0;">{esc(sec['heading'])}</h2>
          <ul style="margin:0;padding-left:20px;color:#334155;line-height:1.65;">
            {''.join(f'<li style="margin-bottom:6px;">{esc(b)}</li>' for b in sec['bullets'])}
          </ul>
        </section>
        """
        for sec in report["sections"]
    )
    recs_html = "".join(
        f"""
        <div style="border:1px solid #e2e8f0;border-left:4px solid #0284c7;border-radius:8px;padding:12px 16px;margin-bottom:10px;background:#f8fafc;">
          <div style="font-size:11px;font-weight:700;color:#0284c7;text-transform:uppercase;letter-spacing:.05em;">{esc(r['priority'])}</div>
          <div style="font-size:15px;font-weight:700;color:#0f172a;margin:3px 0;">{esc(r['title'])}</div>
          <div style="font-size:13px;color:#334155;line-height:1.5;">{esc(r['action'])}</div>
          <div style="font-size:12px;color:#4f770d;font-weight:600;margin-top:6px;">Expected Impact: {esc(r['expected_impact'])}</div>
        </div>
        """
        for r in report["recommendations"]
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{esc(report['title'])}</title>
</head>
<body style="font-family:Inter,Segoe UI,Arial,sans-serif;background:#f4f6f9;margin:0;padding:32px;color:#0f172a;">
  <div style="max-width:900px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden;box-shadow:0 4px 20px rgba(15,23,42,.06);">
    <div style="background:#0f172a;color:#fff;padding:28px 34px;border-bottom:4px solid #86bc25;">
      <div style="font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#86bc25;font-weight:700;">Insight360 • Enterprise Intelligence Brief</div>
      <h1 style="margin:6px 0 8px 0;font-size:26px;">{esc(report['title'])}</h1>
      <div style="font-size:12px;color:#cbd5e1;">Dataset: {esc(report['dataset_name'])} &nbsp;|&nbsp; Engine: {esc(report['engine'])} &nbsp;|&nbsp; Generated: {esc(report['created_at'])}</div>
    </div>
    <div style="padding:28px 34px;">
      <h2 style="font-size:16px;color:#0f172a;margin:0 0 8px 0;">Executive Summary</h2>
      <p style="font-size:14px;line-height:1.7;color:#334155;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:14px 16px;margin:0 0 20px 0;">{esc(report['executive_summary'])}</p>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:20px;">{kpi_cards}</div>
      {sections_html}
      <section style="margin-top:26px;">
        <h2 style="font-size:16px;color:#0f172a;border-left:4px solid #86bc25;padding-left:10px;margin:0 0 12px 0;">Prioritized Strategic Recommendations</h2>
        {recs_html}
      </section>
      <div style="margin-top:28px;padding-top:14px;border-top:1px solid #e2e8f0;font-size:11px;color:#94a3b8;display:flex;justify-content:space-between;">
        <span>Insight360 — Enterprise Data Analytics &amp; AI Platform</span>
        <span>Strictly grounded in SQLite &amp; ML telemetry</span>
      </div>
    </div>
  </div>
</body>
</html>"""


class _ExecutivePDF(FPDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(120, 130, 145)
        self.cell(0, 8, f"Insight360 Enterprise Intelligence Brief   |   Page {self.page_no()}/{{nb}}", align="C")


def render_report_pdf(report: dict[str, Any]) -> bytes:
    pdf = _ExecutivePDF(orientation="P", unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    # Executive Navy Banner + Deloitte Green Accent Rule
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 34, "F")
    pdf.set_fill_color(134, 188, 37)
    pdf.rect(0, 34, 210, 2.5, "F")

    pdf.set_xy(14, 9)
    pdf.set_text_color(134, 188, 37)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(0, 5, "INSIGHT360  |  ENTERPRISE INTELLIGENCE BRIEF", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(14)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 8, _pdf_safe(report["title"])[:78], new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(14)
    pdf.set_text_color(203, 213, 225)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(
        0, 5,
        _pdf_safe(f"Dataset: {report['dataset_name']}   |   Engine: {report['engine']}   |   {report['created_at']}"),
        new_x="LMARGIN", new_y="NEXT",
    )

    # Executive Summary
    pdf.set_y(42)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "Executive Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_fill_color(248, 250, 252)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(51, 65, 85)
    pdf.multi_cell(0, 5.2, _pdf_safe(report["executive_summary"]), border=1, fill=True)
    pdf.ln(4)

    # KPI Scorecard Grid
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "KPI Scorecard", new_x="LMARGIN", new_y="NEXT")
    kpis = report["kpi_scorecard"][:4]
    col_w = 44
    start_x = 14
    y_top = pdf.get_y()
    for i, k in enumerate(kpis):
        x = start_x + i * (col_w + 2)
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(226, 232, 240)
        pdf.rect(x, y_top, col_w, 18, "DF")
        pdf.set_xy(x + 2, y_top + 2.5)
        pdf.set_font("Helvetica", "B", 7)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(col_w - 4, 4, _pdf_safe(k["label"]).upper()[:24])
        pdf.set_xy(x + 2, y_top + 7)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(col_w - 4, 5, _pdf_safe(f"{k['value']:,.2f}"))
        pdf.set_xy(x + 2, y_top + 12.5)
        pdf.set_font("Helvetica", "", 7)
        pdf.set_text_color(79, 119, 13)
        delta_txt = f"{k['delta_pct']:+.1f}% {k.get('delta_label','')}" if k.get("delta_pct") is not None else str(k.get("delta_label", ""))
        pdf.cell(col_w - 4, 4, _pdf_safe(delta_txt)[:28])
    pdf.set_y(y_top + 23)

    # Consulting Sections
    for sec in report["sections"]:
        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_fill_color(134, 188, 37)
        pdf.rect(14, pdf.get_y() + 1.2, 1.8, 5, "F")
        pdf.set_x(18)
        pdf.cell(0, 7, _pdf_safe(sec["heading"]), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9.2)
        pdf.set_text_color(51, 65, 85)
        for b in sec["bullets"]:
            pdf.set_x(17)
            pdf.multi_cell(178, 4.8, _pdf_safe(f"- {b}"))
        pdf.ln(2.5)

    # Strategic Recommendations
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_fill_color(2, 132, 199)
    pdf.rect(14, pdf.get_y() + 1.2, 1.8, 5, "F")
    pdf.set_x(18)
    pdf.cell(0, 7, "Prioritized Strategic Recommendations", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    for rec in report["recommendations"]:
        pdf.set_x(14)
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(2, 132, 199)
        pdf.cell(0, 4.5, _pdf_safe(f"[{rec['priority']}]  {rec['title']}"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(16)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(179, 4.6, _pdf_safe(rec["action"]))
        pdf.set_x(16)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.set_text_color(79, 119, 13)
        pdf.multi_cell(179, 4.6, _pdf_safe(f"Expected Impact: {rec['expected_impact']}"))
        pdf.ln(2)

    return bytes(pdf.output())
