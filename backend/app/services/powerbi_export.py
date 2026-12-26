"""Power BI Integration Pack generator (Star-Schema Excel, Power Query M, DAX, JSON Theme)."""
from __future__ import annotations

import io
import json
from typing import Any

import pandas as pd

from app.services.ingestion import load_dataset_df


def build_powerbi_theme_json() -> dict[str, Any]:
    """Deloitte-inspired enterprise Power BI custom theme JSON."""
    return {
        "name": "Insight360 Enterprise Theme",
        "dataColors": [
            "#86BC25",
            "#0F172A",
            "#0284C7",
            "#0D9488",
            "#4F770D",
            "#D97706",
            "#64748B",
            "#DC2626",
        ],
        "background": "#F4F6F9",
        "foreground": "#0F172A",
        "tableAccent": "#86BC25",
        "visualStyles": {
            "*": {
                "*": {
                    "background": [{"color": {"solid": {"color": "#FFFFFF"}}}],
                    "border": [{"show": True, "color": {"solid": {"color": "#E2E8F0"}}, "radius": 8}],
                    "title": [{"fontFamily": "Segoe UI Semibold", "fontSize": 12, "fontColor": {"solid": {"color": "#0F172A"}}}],
                }
            }
        },
    }


def build_dax_measures(dataset_meta: dict[str, Any]) -> str:
    cols = {c["name"] for c in dataset_meta["schema"]}
    m1 = dataset_meta["roles"].get("default_primary_measure") or "revenue"
    t = "Fact_Data"

    lines = [
        "// Insight360 — Enterprise Power BI DAX Measures Pack",
        f"// Dataset: {dataset_meta['name']}",
        "// Paste these measures into Power BI Desktop under Modeling -> New Measure",
        "",
        f"Total {m1.replace('_', ' ').title()} = SUM('{t}'[{m1}])",
        f"Average {m1.replace('_', ' ').title()} = AVERAGE('{t}'[{m1}])",
        f"Record Count = COUNTROWS('{t}')",
    ]
    if "profit" in cols:
        lines += [
            "Total Profit = SUM('Fact_Data'[profit])",
            "Gross Margin % = DIVIDE([Total Profit], [Total Revenue], 0)",
        ]
    if "discount_pct" in cols:
        lines += ["Avg Discount % = AVERAGE('Fact_Data'[discount_pct]) / 100"]
    if dataset_meta["roles"].get("default_date"):
        lines += [
            "",
            "// Time Intelligence (requires Dim_Date[date] marked as Date Table)",
            f"YTD {m1.replace('_', ' ').title()} = TOTALYTD([Total {m1.replace('_', ' ').title()}], 'Dim_Date'[date])",
            f"PY {m1.replace('_', ' ').title()} = CALCULATE([Total {m1.replace('_', ' ').title()}], SAMEPERIODLASTYEAR('Dim_Date'[date]))",
            f"YoY Growth % = DIVIDE([Total {m1.replace('_', ' ').title()}] - [PY {m1.replace('_', ' ').title()}], [PY {m1.replace('_', ' ').title()}], 0)",
            f"Rolling 3M {m1.replace('_', ' ').title()} = CALCULATE([Total {m1.replace('_', ' ').title()}], DATESINPERIOD('Dim_Date'[date], MAX('Dim_Date'[date]), -3, MONTH))",
        ]
    return "\n".join(lines)


def build_power_query_m(dataset_meta: dict[str, Any], api_base: str = "http://localhost:8000") -> str:
    ds_id = dataset_meta["id"]
    return (
        f"// Power Query (M) — Connect Power BI Desktop directly to Insight360 FastAPI\n"
        f"// Home -> Get Data -> Blank Query -> Advanced Editor\n"
        f"let\n"
        f"    Source = Csv.Document(\n"
        f"        Web.Contents(\"{api_base}/api/datasets/{ds_id}/export?format=csv\"),\n"
        f"        [Delimiter=\",\", Encoding=65001, QuoteStyle=QuoteStyle.Csv]\n"
        f"    ),\n"
        f"    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true])\n"
        f"in\n"
        f"    PromotedHeaders\n"
    )


def build_star_schema_xlsx(dataset_meta: dict[str, Any]) -> bytes:
    """Create a Power BI-ready Star Schema Excel workbook (Fact_Data, Dim_Date, Dim_Summary, Data_Dictionary)."""
    df = load_dataset_df(dataset_meta)
    roles = dataset_meta["roles"]
    date_col = roles.get("default_date")
    m1 = roles.get("default_primary_measure")
    d1 = roles.get("default_primary_dimension")

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        # Fact table
        df.to_excel(writer, sheet_name="Fact_Data", index=False)

        # Conformed Date Dimension
        if date_col and date_col in df.columns:
            dt = pd.to_datetime(df[date_col], errors="coerce", format="mixed").dropna()
            if len(dt) > 0:
                date_range = pd.date_range(dt.min(), dt.max(), freq="D")
                dim_date = pd.DataFrame({
                    "date": date_range.strftime("%Y-%m-%d"),
                    "year": date_range.year,
                    "quarter": "Q" + date_range.quarter.astype(str),
                    "month_num": date_range.month,
                    "month_name": date_range.strftime("%b"),
                    "year_month": date_range.strftime("%Y-%m"),
                    "day_of_week": date_range.strftime("%a"),
                    "is_weekend": (date_range.day_of_week >= 5).astype(int),
                })
                dim_date.to_excel(writer, sheet_name="Dim_Date", index=False)

        # Primary Dimension Summary
        if d1 and m1 and d1 in df.columns and m1 in df.columns:
            summary = (
                df.groupby(d1, as_index=False)
                .agg(records=(m1, "count"), total=(m1, "sum"), average=(m1, "mean"))
                .round(2)
            )
            summary.to_excel(writer, sheet_name="KPI_Summary", index=False)

        # Data Dictionary
        dd_rows = [
            {
                "column_name": c["name"],
                "sql_type": c["sql_type"],
                "bi_role": c["role"],
                "null_pct": c["null_pct"],
                "unique_count": c["unique_count"],
                "sample_values": ", ".join(str(x) for x in c["sample_values"][:3]),
            }
            for c in dataset_meta["schema"]
        ]
        pd.DataFrame(dd_rows).to_excel(writer, sheet_name="Data_Dictionary", index=False)

    return buf.getvalue()
