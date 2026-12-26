"""Insight360 — Enterprise Intelligence Platform FastAPI application."""
from __future__ import annotations

import io
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response

from app.core.config import settings
from app.db.database import delete_dataset_record, get_dataset, init_db, list_datasets
from app.schemas.models import (
    AnomalyRequest,
    AnomalyStatusUpdate,
    CleaningRules,
    DashboardFilterRequest,
    ForecastRequest,
    NL2SQLRequest,
    ReportRequest,
    SQLQueryRequest,
)
from app.services.analytics import compute_dashboard
from app.services.anomaly import detect_anomalies, update_anomaly_status
from app.services.cleaning import get_cleaning_logs, run_and_persist_cleaning
from app.services.forecasting import run_forecast
from app.services.ingestion import (
    dataframe_to_records,
    list_excel_sheets,
    load_dataset_df,
    read_uploaded_file,
    save_dataframe_as_dataset,
)
from app.services.nl2sql import get_suggested_questions, translate_and_run_nl2sql
from app.services.powerbi_export import (
    build_dax_measures,
    build_power_query_m,
    build_powerbi_theme_json,
    build_star_schema_xlsx,
)
from app.services.profiling import profile_dataframe
from app.services.reporting import (
    generate_business_report,
    get_report,
    list_reports,
    render_report_html,
    render_report_markdown,
    render_report_pdf,
)
from app.services.sample_data import (
    generate_enterprise_sales_df,
    generate_messy_sample_df,
    write_sample_files,
)
from app.services.sql_engine import (
    build_sql_templates,
    execute_readonly_sql,
    get_query_history,
    get_schema_explorer,
)


SEED_CLEAN_ID = "demo_enterprise_sales"
SEED_MESSY_ID = "demo_raw_erp_messy"


def _seed_demo_datasets() -> None:
    """Ensure enterprise sample datasets and downloadable sample CSV/XLSX files exist."""
    existing = {d["id"] for d in list_datasets()}
    need_clean = SEED_CLEAN_ID not in existing
    need_messy = SEED_MESSY_ID not in existing
    sample_files_missing = not (settings.sample_dir / "enterprise_sales_workbook.xlsx").exists()

    if need_clean or need_messy or sample_files_missing:
        clean_df = generate_enterprise_sales_df(seed=42, n_rows=2400)
        messy_df = generate_messy_sample_df(clean_df)
        write_sample_files(settings.sample_dir, clean_df, messy_df)

        if need_clean:
            save_dataframe_as_dataset(
                clean_df,
                name="Enterprise Sales FY2024–2026",
                source_filename="enterprise_sales_fy2024_2026.csv",
                description="2,400 realistic B2B enterprise transactions across 4 regions, 4 business units, and 12 products with injected pricing/margin anomalies.",
                is_sample=True,
                fixed_dataset_id=SEED_CLEAN_ID,
                fixed_table_name="enterprise_sales",
            )
        if need_messy:
            save_dataframe_as_dataset(
                messy_df,
                name="Raw ERP Extract (Needs Cleaning)",
                source_filename="raw_erp_sales_dirty_sample.csv",
                description="318-row messy extract with duplicates, currency strings ($), % symbols, inconsistent casing, mixed dates, and missing values.",
                is_sample=True,
                fixed_dataset_id=SEED_MESSY_ID,
                fixed_table_name="raw_erp_extract",
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    _seed_demo_datasets()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Enterprise Data Analytics, Automated Cleaning, Read-Only SQL Studio, Power BI Export, ML Forecasting, Anomaly Detection, AI Reports & NL2SQL.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _require_dataset(dataset_id: str) -> dict[str, Any]:
    meta = get_dataset(dataset_id)
    if not meta:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    return meta


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "ai_mode": "gemini_hybrid" if settings.has_gemini else "grounded_offline",
        "gemini_model": settings.gemini_model if settings.has_gemini else None,
        "datasets_count": len(list_datasets()),
    }


# ---------------------------------------------------------------------------
# Datasets & File Upload
# ---------------------------------------------------------------------------
@app.get("/api/datasets")
def api_list_datasets() -> dict[str, Any]:
    return {"datasets": list_datasets()}


@app.get("/api/datasets/{dataset_id}")
def api_get_dataset(dataset_id: str) -> dict[str, Any]:
    return _require_dataset(dataset_id)


@app.get("/api/datasets/{dataset_id}/preview")
def api_preview_dataset(
    dataset_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    meta = _require_dataset(dataset_id)
    df = load_dataset_df(meta)
    slice_df = df.iloc[offset : offset + limit]
    return {
        "dataset_id": dataset_id,
        "table_name": meta["table_name"],
        "total_rows": len(df),
        "offset": offset,
        "limit": limit,
        "columns": list(df.columns),
        "rows": dataframe_to_records(slice_df),
    }


@app.post("/api/datasets/inspect-sheets")
async def api_inspect_sheets(file: UploadFile = File(...)) -> dict[str, Any]:
    filename = file.filename or "upload.xlsx"
    if not filename.lower().endswith((".xlsx", ".xlsm")):
        return {"filename": filename, "sheets": []}
    content = await file.read()
    max_bytes = settings.insight360_max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.insight360_max_upload_mb} MB limit.")
    try:
        sheets = list_excel_sheets(content)
        return {"filename": filename, "sheets": sheets}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read Excel workbook: {exc}")


@app.post("/api/datasets/upload")
async def api_upload_dataset(
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    sheet_name: str | None = Form(default=None),
    description: str = Form(default=""),
) -> dict[str, Any]:
    filename = file.filename or "dataset.csv"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    max_bytes = settings.insight360_max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.insight360_max_upload_mb} MB limit.")
    try:
        df = read_uploaded_file(content, filename, sheet_name=sheet_name or None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse file: {exc}")

    if df.empty or len(df.columns) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file contains no rows or columns.")

    display_name = (name or "").strip() or Path(filename).stem.replace("_", " ").title()
    saved = save_dataframe_as_dataset(
        df,
        name=display_name,
        source_filename=filename,
        description=description or f"Uploaded from {filename}" + (f" (sheet: {sheet_name})" if sheet_name else ""),
    )
    return {"dataset": saved, "profile": profile_dataframe(load_dataset_df(saved))}


@app.delete("/api/datasets/{dataset_id}")
def api_delete_dataset(dataset_id: str) -> dict[str, Any]:
    ok = delete_dataset_record(dataset_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    return {"deleted": True, "dataset_id": dataset_id}


@app.get("/api/datasets/{dataset_id}/export")
def api_export_dataset(dataset_id: str, format: str = Query(default="csv", pattern="^(csv|xlsx)$")):
    meta = _require_dataset(dataset_id)
    df = load_dataset_df(meta)
    safe_stem = meta["table_name"]
    if format == "xlsx":
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="Data", index=False)
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{safe_stem}.xlsx"'},
        )
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}.csv"'},
    )


@app.get("/api/samples/files")
def api_list_sample_files() -> dict[str, Any]:
    files = []
    for p in sorted(settings.sample_dir.glob("*")):
        if p.is_file() and p.suffix.lower() in (".csv", ".xlsx"):
            files.append({
                "filename": p.name,
                "size_kb": round(p.stat().st_size / 1024.0, 1),
                "url": f"/api/samples/files/{p.name}",
            })
    return {"files": files}


@app.get("/api/samples/files/{filename}")
def api_download_sample_file(filename: str):
    safe_name = Path(filename).name
    target = (settings.sample_dir / safe_name).resolve()
    if not target.exists() or target.parent != settings.sample_dir.resolve():
        raise HTTPException(status_code=404, detail="Sample file not found.")
    return FileResponse(path=str(target), filename=safe_name)


# ---------------------------------------------------------------------------
# Profiling & Automated Data Cleaning
# ---------------------------------------------------------------------------
@app.get("/api/datasets/{dataset_id}/profile")
def api_profile_dataset(dataset_id: str) -> dict[str, Any]:
    meta = _require_dataset(dataset_id)
    df = load_dataset_df(meta)
    return {
        "dataset_id": dataset_id,
        "dataset_name": meta["name"],
        "profile": profile_dataframe(df),
    }


@app.post("/api/datasets/{dataset_id}/clean")
def api_clean_dataset(dataset_id: str, rules: CleaningRules) -> dict[str, Any]:
    meta = _require_dataset(dataset_id)
    try:
        return run_and_persist_cleaning(meta, rules)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Cleaning failed: {exc}")


@app.get("/api/cleaning/logs")
def api_cleaning_logs(dataset_id: str | None = Query(default=None)) -> dict[str, Any]:
    return {"logs": get_cleaning_logs(dataset_id)}


# ---------------------------------------------------------------------------
# SQL Studio (Strict Read-Only)
# ---------------------------------------------------------------------------
@app.get("/api/sql/schema")
def api_sql_schema() -> dict[str, Any]:
    return {"tables": get_schema_explorer()}


@app.get("/api/sql/templates/{dataset_id}")
def api_sql_templates(dataset_id: str) -> dict[str, Any]:
    meta = _require_dataset(dataset_id)
    return {"templates": build_sql_templates(meta)}


@app.get("/api/sql/history")
def api_sql_history(limit: int = Query(default=30, ge=1, le=100)) -> dict[str, Any]:
    return {"history": get_query_history(limit)}


@app.post("/api/sql/execute")
def api_sql_execute(req: SQLQueryRequest) -> dict[str, Any]:
    try:
        return execute_readonly_sql(
            req.sql,
            dataset_id=req.dataset_id,
            limit=req.limit,
            source=req.source,
            record_history=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"SQL execution error: {exc}")


# ---------------------------------------------------------------------------
# Power BI-Style Dashboard Analytics
# ---------------------------------------------------------------------------
@app.post("/api/dashboard")
def api_dashboard(req: DashboardFilterRequest) -> dict[str, Any]:
    meta = _require_dataset(req.dataset_id)
    try:
        return compute_dashboard(meta, req)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Dashboard computation error: {exc}")


# ---------------------------------------------------------------------------
# Power BI Integration Pack Exports
# ---------------------------------------------------------------------------
@app.get("/api/datasets/{dataset_id}/powerbi/xlsx")
def api_powerbi_xlsx(dataset_id: str):
    meta = _require_dataset(dataset_id)
    data = build_star_schema_xlsx(meta)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="insight360_{meta["table_name"]}_star_schema.xlsx"'},
    )


@app.get("/api/datasets/{dataset_id}/powerbi/theme")
def api_powerbi_theme(dataset_id: str):
    _require_dataset(dataset_id)
    payload = json.dumps(build_powerbi_theme_json(), indent=2)
    return Response(
        content=payload.encode("utf-8"),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="insight360-powerbi-theme.json"'},
    )


@app.get("/api/datasets/{dataset_id}/powerbi/dax")
def api_powerbi_dax(dataset_id: str):
    meta = _require_dataset(dataset_id)
    dax = build_dax_measures(meta)
    return PlainTextResponse(
        content=dax,
        headers={"Content-Disposition": f'attachment; filename="{meta["table_name"]}_measures.dax"'},
    )


@app.get("/api/datasets/{dataset_id}/powerbi/m-script")
def api_powerbi_m_script(dataset_id: str):
    meta = _require_dataset(dataset_id)
    script = build_power_query_m(meta)
    return PlainTextResponse(
        content=script,
        headers={"Content-Disposition": f'attachment; filename="{meta["table_name"]}_power_query.pq"'},
    )


# ---------------------------------------------------------------------------
# Business Forecasting (Scikit-learn)
# ---------------------------------------------------------------------------
@app.post("/api/forecast")
def api_forecast(req: ForecastRequest) -> dict[str, Any]:
    meta = _require_dataset(req.dataset_id)
    try:
        return run_forecast(meta, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Forecasting error: {exc}")


# ---------------------------------------------------------------------------
# Anomaly Detection (Isolation Forest / MAD / IQR / Ensemble)
# ---------------------------------------------------------------------------
@app.post("/api/anomalies/detect")
def api_detect_anomalies(req: AnomalyRequest) -> dict[str, Any]:
    meta = _require_dataset(req.dataset_id)
    try:
        return detect_anomalies(meta, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Anomaly detection error: {exc}")


@app.post("/api/anomalies/status")
def api_update_anomaly_status(req: AnomalyStatusUpdate) -> dict[str, Any]:
    _require_dataset(req.dataset_id)
    return update_anomaly_status(req.dataset_id, req.row_key, req.status, req.note)


# ---------------------------------------------------------------------------
# Natural-Language-to-SQL (NL2SQL)
# ---------------------------------------------------------------------------
@app.get("/api/nl2sql/suggestions/{dataset_id}")
def api_nl2sql_suggestions(dataset_id: str) -> dict[str, Any]:
    meta = _require_dataset(dataset_id)
    return {
        "suggestions": get_suggested_questions(meta),
        "engine_mode": "gemini_hybrid" if settings.has_gemini else "semantic_offline",
    }


@app.post("/api/nl2sql")
def api_nl2sql(req: NL2SQLRequest) -> dict[str, Any]:
    meta = _require_dataset(req.dataset_id)
    try:
        return translate_and_run_nl2sql(req.question, meta, execute=req.execute, use_llm=req.use_llm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"NL2SQL error: {exc}")


# ---------------------------------------------------------------------------
# AI-Generated Executive Business Reports
# ---------------------------------------------------------------------------
@app.post("/api/reports/generate")
def api_generate_report(req: ReportRequest) -> dict[str, Any]:
    meta = _require_dataset(req.dataset_id)
    try:
        return generate_business_report(meta, req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report generation error: {exc}")


@app.get("/api/reports")
def api_list_reports(dataset_id: str | None = Query(default=None)) -> dict[str, Any]:
    return {"reports": list_reports(dataset_id)}


@app.get("/api/reports/{report_id}")
def api_get_report(report_id: str) -> dict[str, Any]:
    report = get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    return report


@app.get("/api/reports/{report_id}/export")
def api_export_report(report_id: str, format: str = Query(default="pdf", pattern="^(pdf|html|md|json)$")):
    report = get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    if format == "pdf":
        pdf_bytes = render_report_pdf(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="insight360_report_{report_id}.pdf"'},
        )
    if format == "html":
        html_str = render_report_html(report)
        return HTMLResponse(
            content=html_str,
            headers={"Content-Disposition": f'attachment; filename="insight360_report_{report_id}.html"'},
        )
    if format == "md":
        md_str = render_report_markdown(report)
        return PlainTextResponse(
            content=md_str,
            headers={"Content-Disposition": f'attachment; filename="insight360_report_{report_id}.md"'},
        )
    return JSONResponse(
        content=report,
        headers={"Content-Disposition": f'attachment; filename="insight360_report_{report_id}.json"'},
    )
