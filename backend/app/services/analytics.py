"""Power BI-style Dashboard Analytics Engine with dynamic slicers & cross-filtering."""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from app.schemas.models import DashboardFilterRequest
from app.services.ingestion import is_numeric_series, load_dataset_df, safe_json_value


def apply_filters(
    df: pd.DataFrame,
    filters: dict[str, list[str]],
    date_col: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> pd.DataFrame:
    out = df.copy()
    if date_col and date_col in out.columns and (date_from or date_to):
        dt = pd.to_datetime(out[date_col], errors="coerce", format="mixed")
        if date_from:
            out = out[dt >= pd.to_datetime(date_from)]
            dt = dt.loc[out.index]
        if date_to:
            out = out[dt <= pd.to_datetime(date_to)]
    for col, values in (filters or {}).items():
        if col in out.columns and values:
            allowed = {str(v) for v in values}
            out = out[out[col].astype(str).isin(allowed)]
    return out


def compute_dashboard(dataset_meta: dict[str, Any], req: DashboardFilterRequest) -> dict[str, Any]:
    raw_df = load_dataset_df(dataset_meta)
    roles = dataset_meta["roles"]
    all_cols = set(raw_df.columns)

    date_col = req.date_column if req.date_column in all_cols else roles.get("default_date")
    m1 = req.primary_metric if req.primary_metric in all_cols else roles.get("default_primary_measure")
    m2 = req.secondary_metric if req.secondary_metric in all_cols else roles.get("default_secondary_measure")
    # Prefer 'profit' as secondary measure if present and not already m1
    if not req.secondary_metric and "profit" in all_cols and m1 != "profit":
        m2 = "profit"
    elif m2 == m1:
        others = [c for c in roles.get("measure_columns", []) if c != m1]
        m2 = others[0] if others else None

    d1 = req.primary_dimension if req.primary_dimension in all_cols else roles.get("default_primary_dimension")
    d2 = req.secondary_dimension if req.secondary_dimension in all_cols else roles.get("default_secondary_dimension")
    if not req.secondary_dimension and "category" in all_cols and d1 != "category":
        d2 = "category"
    elif d2 == d1:
        others = [c for c in roles.get("dimension_columns", []) if c != d1]
        d2 = others[0] if others else d1

    mat_row = req.matrix_row_dim if req.matrix_row_dim in all_cols else ("segment" if "segment" in all_cols else d1)
    mat_col = req.matrix_col_dim if req.matrix_col_dim in all_cols else ("category" if "category" in all_cols and mat_row != "category" else d2)

    # Build slicer options from UNFILTERED dataset so users can switch/combine freely
    slicer_candidates = roles.get("dimension_columns", [])[:4]
    slicer_options: dict[str, list[str]] = {}
    for sc in slicer_candidates:
        if sc in raw_df.columns:
            uniq = sorted([str(v) for v in raw_df[sc].dropna().unique()])
            if 1 < len(uniq) <= 40:
                slicer_options[sc] = uniq

    date_bounds: dict[str, str | None] = {"min": None, "max": None}
    if date_col and date_col in raw_df.columns:
        parsed_all_dt = pd.to_datetime(raw_df[date_col], errors="coerce", format="mixed").dropna()
        if len(parsed_all_dt) > 0:
            date_bounds = {
                "min": parsed_all_dt.min().strftime("%Y-%m-%d"),
                "max": parsed_all_dt.max().strftime("%Y-%m-%d"),
            }

    # Apply active cross-filters & date range
    df = apply_filters(raw_df, req.filters, date_col, req.date_from, req.date_to)
    total_rows = len(df)

    # Build time series first (used for KPI sparklines + prior-period delta)
    trend: list[dict[str, Any]] = []
    if date_col and date_col in df.columns and total_rows > 0:
        dt_series = pd.to_datetime(df[date_col], errors="coerce", format="mixed")
        tdf = df.assign(_dt=dt_series).dropna(subset=["_dt"])
        if len(tdf) > 0:
            if req.granularity == "year":
                tdf["_period"] = tdf["_dt"].dt.strftime("%Y")
            elif req.granularity == "quarter":
                tdf["_period"] = tdf["_dt"].dt.year.astype(str) + "-Q" + tdf["_dt"].dt.quarter.astype(str)
            else:
                tdf["_period"] = tdf["_dt"].dt.strftime("%Y-%m")

            agg_spec: dict[str, Any] = {"_count": ("_period", "count")}
            if m1 and is_numeric_series(tdf[m1]):
                agg_spec["primary"] = (m1, "sum")
            if m2 and is_numeric_series(tdf[m2]):
                agg_spec["secondary"] = (m2, "sum")

            grouped = tdf.groupby("_period", as_index=False).agg(**agg_spec).sort_values("_period")
            if "primary" in grouped.columns:
                grouped["rolling_avg"] = grouped["primary"].rolling(window=3, min_periods=1).mean()
            for _, row in grouped.iterrows():
                pt: dict[str, Any] = {
                    "period": str(row["_period"]),
                    "count": int(row["_count"]),
                    "primary": round(float(row["primary"]), 2) if "primary" in grouped.columns else int(row["_count"]),
                    "rolling_avg": round(float(row["rolling_avg"]), 2) if "rolling_avg" in grouped.columns else int(row["_count"]),
                }
                if "secondary" in grouped.columns:
                    pt["secondary"] = round(float(row["secondary"]), 2)
                if "primary" in grouped.columns and "secondary" in grouped.columns and row["primary"]:
                    pt["ratio_pct"] = round(float(row["secondary"]) / float(row["primary"]) * 100.0, 2)
                trend.append(pt)

    # Prior-half vs recent-half delta calculation for realistic executive KPI cards
    def _half_delta(series_vals: list[float]) -> float | None:
        if len(series_vals) < 2:
            return None
        mid = len(series_vals) // 2
        prev = float(np.sum(series_vals[:mid]))
        curr = float(np.sum(series_vals[mid:]))
        if prev == 0:
            return None
        return round(((curr - prev) / abs(prev)) * 100.0, 1)

    spark_primary = [float(p.get("primary", 0)) for p in trend[-12:]]
    spark_secondary = [float(p.get("secondary", 0)) for p in trend[-12:]]
    spark_count = [float(p.get("count", 0)) for p in trend[-12:]]

    kpis: list[dict[str, Any]] = []
    primary_sum = float(pd.to_numeric(df[m1], errors="coerce").sum()) if m1 and m1 in df.columns and total_rows > 0 else float(total_rows)
    secondary_sum = float(pd.to_numeric(df[m2], errors="coerce").sum()) if m2 and m2 in df.columns and total_rows > 0 else 0.0

    is_currency_m1 = bool(m1 and any(k in m1.lower() for k in ("revenue", "sales", "profit", "cost", "amount", "price", "income", "budget", "spend", "value")))
    is_currency_m2 = bool(m2 and any(k in m2.lower() for k in ("revenue", "sales", "profit", "cost", "amount", "price", "income", "budget", "spend", "value")))

    kpis.append({
        "id": "primary_total",
        "label": f"Total {_pretty(m1)}" if m1 else "Total Records",
        "value": round(primary_sum, 2),
        "format": "currency" if is_currency_m1 else "number",
        "delta_pct": _half_delta(spark_primary),
        "delta_label": "vs prior half",
        "sparkline": spark_primary,
    })

    if m2:
        kpis.append({
            "id": "secondary_total",
            "label": f"Total {_pretty(m2)}",
            "value": round(secondary_sum, 2),
            "format": "currency" if is_currency_m2 else "number",
            "delta_pct": _half_delta(spark_secondary),
            "delta_label": "vs prior half",
            "sparkline": spark_secondary,
        })

    if m1 and m2 and "profit" in m2.lower() and ("revenue" in m1.lower() or "sales" in m1.lower()):
        margin = round((secondary_sum / primary_sum) * 100.0, 2) if primary_sum else 0.0
        spark_margin = [float(p.get("ratio_pct", 0)) for p in trend[-12:]]
        kpis.append({
            "id": "margin_pct",
            "label": "Gross Margin %",
            "value": margin,
            "format": "percent",
            "delta_pct": round(spark_margin[-1] - spark_margin[0], 1) if len(spark_margin) >= 2 else None,
            "delta_label": "pp change",
            "sparkline": spark_margin,
        })
    elif m1 and total_rows > 0:
        avg_val = round(primary_sum / total_rows, 2)
        kpis.append({
            "id": "avg_primary",
            "label": f"Avg {_pretty(m1)}",
            "value": avg_val,
            "format": "currency" if is_currency_m1 else "number",
            "delta_pct": None,
            "delta_label": "per record",
            "sparkline": spark_primary,
        })

    kpis.append({
        "id": "record_count",
        "label": "Transactions",
        "value": total_rows,
        "format": "integer",
        "delta_pct": _half_delta(spark_count),
        "delta_label": "vs prior half",
        "sparkline": spark_count,
    })

    disc_series = pd.to_numeric(df["discount_pct"], errors="coerce") if "discount_pct" in df.columns else pd.Series(dtype=float)
    if total_rows > 0 and disc_series.notna().any():
        avg_disc = round(float(disc_series.mean()), 2)
        kpis.append({
            "id": "avg_discount",
            "label": "Avg Discount",
            "value": avg_disc,
            "format": "percent",
            "delta_pct": None,
            "delta_label": "portfolio avg",
            "sparkline": [],
        })
    else:
        kpis.append({
            "id": "quality_score",
            "label": "Data Quality Score",
            "value": dataset_meta.get("quality_score", 100.0),
            "format": "score",
            "delta_pct": None,
            "delta_label": "governance rating",
            "sparkline": [],
        })

    # Dimension breakdowns (clickable for Power BI-style cross-filtering!)
    def _dim_breakdown(dim_col: str | None, top_n: int = 10) -> list[dict[str, Any]]:
        if not dim_col or dim_col not in df.columns or total_rows == 0:
            return []
        grp_col = df[dim_col].fillna("Unknown").astype(str)
        tmp = df.assign(_g=grp_col)
        agg_kw: dict[str, Any] = {"count": ("_g", "count")}
        if m1 and is_numeric_series(tmp[m1]):
            agg_kw["primary"] = (m1, "sum")
        if m2 and is_numeric_series(tmp[m2]):
            agg_kw["secondary"] = (m2, "sum")
        res = tmp.groupby("_g", as_index=False).agg(**agg_kw)
        sort_key = "primary" if "primary" in res.columns else "count"
        res = res.sort_values(sort_key, ascending=False).head(top_n)
        denom = float(res[sort_key].sum()) or 1.0
        rows_out = []
        for _, r in res.iterrows():
            val = float(r[sort_key])
            entry: dict[str, Any] = {
                "name": str(r["_g"]),
                "value": round(val, 2),
                "count": int(r["count"]),
                "share_pct": round((val / denom) * 100.0, 1),
            }
            if "secondary" in res.columns:
                sec = float(r["secondary"])
                entry["secondary"] = round(sec, 2)
                if "primary" in res.columns and r["primary"]:
                    entry["margin_pct"] = round((sec / float(r["primary"])) * 100.0, 1)
            rows_out.append(entry)
        return rows_out

    primary_breakdown = _dim_breakdown(d1, top_n=10)
    secondary_breakdown = _dim_breakdown(d2, top_n=8)

    # Power BI Matrix Heatmap (row_dim x col_dim)
    matrix: dict[str, Any] = {"row_dim": mat_row, "col_dim": mat_col, "columns": [], "rows": [], "max_value": 0.0}
    if mat_row and mat_col and mat_row in df.columns and mat_col in df.columns and mat_row != mat_col and total_rows > 0:
        r_vals = df[mat_row].fillna("Unknown").astype(str)
        c_vals = df[mat_col].fillna("Unknown").astype(str)
        val_col = m1 if (m1 and m1 in df.columns and is_numeric_series(df[m1])) else None
        pivot_src = pd.DataFrame({"r": r_vals, "c": c_vals, "v": pd.to_numeric(df[val_col], errors="coerce").fillna(0) if val_col else 1.0})
        piv = pivot_src.pivot_table(index="r", columns="c", values="v", aggfunc="sum", fill_value=0.0)
        # Keep top 8 rows and top 6 columns by total
        top_r = piv.sum(axis=1).sort_values(ascending=False).head(8).index
        top_c = piv.sum(axis=0).sort_values(ascending=False).head(6).index
        piv = piv.loc[top_r, top_c]
        matrix["columns"] = [str(c) for c in piv.columns]
        matrix["max_value"] = round(float(piv.values.max()) if piv.size else 0.0, 2)
        for idx_name, row_s in piv.iterrows():
            row_total = float(row_s.sum())
            matrix["rows"].append({
                "label": str(idx_name),
                "total": round(row_total, 2),
                "cells": {str(c): round(float(row_s[c]), 2) for c in piv.columns},
            })

    # Top Entities leaderboard (product / customer / first unused high-cardinality dim)
    leader_col = "product" if "product" in df.columns else ("customer_name" if "customer_name" in df.columns else d2)
    leaderboard: list[dict[str, Any]] = []
    if leader_col and leader_col in df.columns and total_rows > 0:
        leaderboard = _dim_breakdown(leader_col, top_n=8)

    # Preview rows (for quick drill-through inside dashboard)
    preview_rows = [
        {k: safe_json_value(v) for k, v in row.items()}
        for row in df.head(12).to_dict(orient="records")
    ]

    return {
        "dataset_id": dataset_meta["id"],
        "dataset_name": dataset_meta["name"],
        "quality_score": dataset_meta["quality_score"],
        "filtered_row_count": total_rows,
        "total_row_count": len(raw_df),
        "config": {
            "date_column": date_col,
            "primary_metric": m1,
            "secondary_metric": m2,
            "primary_dimension": d1,
            "secondary_dimension": d2,
            "matrix_row_dim": mat_row,
            "matrix_col_dim": mat_col,
            "granularity": req.granularity,
            "leader_column": leader_col,
            "is_currency_primary": is_currency_m1,
            "is_currency_secondary": is_currency_m2,
        },
        "available_fields": {
            "dates": roles.get("date_columns", []),
            "measures": roles.get("measure_columns", []),
            "dimensions": roles.get("dimension_columns", []),
        },
        "date_bounds": date_bounds,
        "slicer_options": slicer_options,
        "active_filters": req.filters,
        "kpis": kpis,
        "trend": trend,
        "primary_breakdown": primary_breakdown,
        "secondary_breakdown": secondary_breakdown,
        "matrix": matrix,
        "leaderboard": leaderboard,
        "preview_rows": preview_rows,
    }


def _pretty(col: str | None) -> str:
    if not col:
        return "Value"
    return col.replace("_", " ").title().replace(" Pct", " %").replace("Id", "ID")
