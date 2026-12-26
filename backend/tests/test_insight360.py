"""Comprehensive pytest verification suite for Insight360 backend."""
from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use isolated temporary SQLite database for tests
TEST_DB = BACKEND_DIR / "data" / "test_insight360.db"
os.environ["INSIGHT360_DB_PATH"] = str(TEST_DB)

from app.main import SEED_CLEAN_ID, SEED_MESSY_ID, app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    if TEST_DB.exists():
        TEST_DB.unlink()
    with TestClient(app) as c:
        yield c
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except OSError:
            pass


def test_health_and_seeded_datasets(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    ds_res = client.get("/api/datasets")
    assert ds_res.status_code == 200
    ids = {d["id"] for d in ds_res.json()["datasets"]}
    assert SEED_CLEAN_ID in ids
    assert SEED_MESSY_ID in ids


def test_upload_csv_and_xlsx_roundtrip(client: TestClient):
    csv_buf = io.BytesIO(
        b"Order Date,Region,Revenue,Cost,Units\n"
        b"2025-01-10,North,$1200.50,$700.00,5\n"
        b"2025-02-14,South,$850.00,$490.00,3\n"
        b"2025-02-14,South,$850.00,$490.00,3\n"
    )
    res = client.post(
        "/api/datasets/upload",
        files={"file": ("test_sales.csv", csv_buf, "text/csv")},
        data={"name": "Unit Test CSV"},
    )
    assert res.status_code == 200
    created_id = res.json()["dataset"]["id"]
    assert res.json()["dataset"]["row_count"] == 3

    # Test Excel upload + sheet inspect
    xlsx_buf = io.BytesIO()
    with pd.ExcelWriter(xlsx_buf, engine="openpyxl") as w:
        pd.DataFrame({"region": ["East", "West"], "sales": [100, 200]}).to_excel(w, sheet_name="Summary", index=False)
        pd.DataFrame({"a": [1, 2]}).to_excel(w, sheet_name="Raw", index=False)
    xlsx_bytes = xlsx_buf.getvalue()

    sh_res = client.post(
        "/api/datasets/inspect-sheets",
        files={"file": ("multi.xlsx", io.BytesIO(xlsx_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert sh_res.status_code == 200
    assert sh_res.json()["sheets"] == ["Summary", "Raw"]

    up_xlsx = client.post(
        "/api/datasets/upload",
        files={"file": ("multi.xlsx", io.BytesIO(xlsx_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"name": "Unit Test XLSX", "sheet_name": "Summary"},
    )
    assert up_xlsx.status_code == 200
    assert up_xlsx.json()["dataset"]["column_count"] == 2

    # Clean up uploaded datasets
    assert client.delete(f"/api/datasets/{created_id}").status_code == 200
    assert client.delete(f"/api/datasets/{up_xlsx.json()['dataset']['id']}").status_code == 200


def test_automated_data_cleaning_improves_quality(client: TestClient):
    prof_before = client.get(f"/api/datasets/{SEED_MESSY_ID}/profile")
    assert prof_before.status_code == 200
    before_score = prof_before.json()["profile"]["quality_score"]
    assert before_score < 90.0
    assert prof_before.json()["profile"]["duplicate_rows"] > 0

    clean_res = client.post(
        f"/api/datasets/{SEED_MESSY_ID}/clean",
        json={
            "drop_duplicates": True,
            "trim_whitespace": True,
            "standardize_case": "title",
            "parse_numeric_strings": True,
            "parse_dates": True,
            "numeric_imputation": "median",
            "categorical_imputation": "unknown",
            "save_as_new": True,
            "new_name": "Cleaned ERP Test",
        },
    )
    assert clean_res.status_code == 200
    payload = clean_res.json()
    assert payload["audit"]["after_score"] > before_score
    assert payload["audit"]["rows_after"] < payload["audit"]["rows_before"]
    assert len(payload["audit"]["steps"]) >= 4

    # Cleanup
    client.delete(f"/api/datasets/{payload['dataset']['id']}")


def test_sql_readonly_sandbox_and_templates(client: TestClient):
    # Safe SELECT & CTE
    res = client.post(
        "/api/sql/execute",
        json={"sql": "SELECT region, ROUND(SUM(revenue), 2) AS rev FROM enterprise_sales GROUP BY region ORDER BY rev DESC;"},
    )
    assert res.status_code == 200
    assert len(res.json()["rows"]) == 4

    # Reject DDL/DML/multi-statement/metadata access
    dangerous_queries = [
        "DROP TABLE enterprise_sales;",
        "DELETE FROM enterprise_sales WHERE region = 'Europe';",
        "UPDATE enterprise_sales SET revenue = 0;",
        "SELECT 1; DROP TABLE enterprise_sales;",
        "PRAGMA table_info(enterprise_sales);",
        "SELECT * FROM _i360_datasets;",
    ]
    for q in dangerous_queries:
        bad = client.post("/api/sql/execute", json={"sql": q})
        assert bad.status_code == 400, f"Expected 400 for dangerous SQL: {q}"

    tpl_res = client.get(f"/api/sql/templates/{SEED_CLEAN_ID}")
    assert tpl_res.status_code == 200
    for tpl in tpl_res.json()["templates"]:
        run = client.post("/api/sql/execute", json={"sql": tpl["sql"], "dataset_id": SEED_CLEAN_ID})
        assert run.status_code == 200, f"Template {tpl['id']} failed: {run.text}"


def test_dashboard_cross_filtering(client: TestClient):
    full = client.post("/api/dashboard", json={"dataset_id": SEED_CLEAN_ID})
    assert full.status_code == 200
    full_rows = full.json()["filtered_row_count"]
    assert full_rows == 2400

    filtered = client.post(
        "/api/dashboard",
        json={"dataset_id": SEED_CLEAN_ID, "filters": {"region": ["North America"]}},
    )
    assert filtered.status_code == 200
    assert 0 < filtered.json()["filtered_row_count"] < full_rows
    assert len(filtered.json()["matrix"]["rows"]) > 0


def test_forecasting_backtest_and_scenario(client: TestClient):
    base = client.post(
        "/api/forecast",
        json={
            "dataset_id": SEED_CLEAN_ID,
            "frequency": "ME",
            "horizon": 6,
            "model": "auto",
            "confidence_level": 90,
            "growth_scenario_pct": 0.0,
        },
    )
    assert base.status_code == 200
    bdata = base.json()
    assert len(bdata["forecast_rows"]) == 6
    assert len(bdata["leaderboard"]) == 5
    assert bdata["metrics"]["mape"] >= 0

    scen = client.post(
        "/api/forecast",
        json={
            "dataset_id": SEED_CLEAN_ID,
            "frequency": "ME",
            "horizon": 6,
            "model": "ensemble",
            "confidence_level": 95,
            "growth_scenario_pct": 15.0,
        },
    )
    assert scen.status_code == 200
    assert scen.json()["summary"]["scenario_forecast_total"] > scen.json()["summary"]["base_forecast_total"]


def test_anomaly_detection_and_status_persistence(client: TestClient):
    res = client.post(
        "/api/anomalies/detect",
        json={
            "dataset_id": SEED_CLEAN_ID,
            "method": "ensemble",
            "contamination": 0.05,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["summary"]["anomaly_count"] > 0
    first_key = data["anomalies"][0]["row_key"]

    upd = client.post(
        "/api/anomalies/status",
        json={"dataset_id": SEED_CLEAN_ID, "row_key": first_key, "status": "Reviewed", "note": "Deal-desk check"},
    )
    assert upd.status_code == 200

    res2 = client.post("/api/anomalies/detect", json={"dataset_id": SEED_CLEAN_ID, "method": "ensemble", "contamination": 0.05})
    matched = [a for a in res2.json()["anomalies"] if a["row_key"] == first_key]
    assert matched and matched[0]["status"] == "Reviewed"


def test_nl2sql_offline_queries(client: TestClient):
    prompts = [
        "Show top 5 products by total revenue and profit margin",
        "Monthly revenue growth rate",
        "Which orders have discount greater than 35% and negative profit?",
        "Average order value by customer segment ordered descending",
        "Compare total revenue by region in 2025",
        "Check missing null values across columns",
    ]
    for p in prompts:
        res = client.post("/api/nl2sql", json={"question": p, "dataset_id": SEED_CLEAN_ID, "execute": True, "use_llm": False})
        assert res.status_code == 200, f"NL2SQL failed for '{p}': {res.text}"
        assert res.json()["result"]["row_count"] >= 0
        assert res.json()["sql"].strip().upper().startswith(("SELECT", "WITH"))


def test_business_report_and_exports(client: TestClient):
    rep = client.post("/api/reports/generate", json={"dataset_id": SEED_CLEAN_ID, "horizon": 6, "use_llm": False})
    assert rep.status_code == 200
    rid = rep.json()["id"]

    pdf = client.get(f"/api/reports/{rid}/export?format=pdf")
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"

    html = client.get(f"/api/reports/{rid}/export?format=html")
    assert html.status_code == 200
    assert "Executive Summary" in html.text

    md = client.get(f"/api/reports/{rid}/export?format=md")
    assert md.status_code == 200
    assert "# Executive" in md.text


def test_powerbi_pack_exports(client: TestClient):
    xlsx = client.get(f"/api/datasets/{SEED_CLEAN_ID}/powerbi/xlsx")
    assert xlsx.status_code == 200
    assert len(xlsx.content) > 5000

    theme = client.get(f"/api/datasets/{SEED_CLEAN_ID}/powerbi/theme")
    assert theme.status_code == 200
    assert "dataColors" in theme.json()

    dax = client.get(f"/api/datasets/{SEED_CLEAN_ID}/powerbi/dax")
    assert dax.status_code == 200
    assert "Gross Margin %" in dax.text

    pq = client.get(f"/api/datasets/{SEED_CLEAN_ID}/powerbi/m-script")
    assert pq.status_code == 200
    assert "Csv.Document" in pq.text
