"""Comprehensive Data Quality Profiling Engine (Pandas + NumPy)."""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from app.services.ingestion import (
    detect_currency_or_percent,
    detect_date_like,
    is_numeric_series,
    is_text_series,
    safe_json_value,
)


def _count_text_hygiene_issues(series: pd.Series) -> tuple[int, int]:
    """Return (whitespace_issues, casing_inconsistency_count)."""
    if not is_text_series(series):
        return 0, 0
    non_null = series.dropna().astype(str)
    if len(non_null) == 0:
        return 0, 0
    ws_count = int((non_null != non_null.str.strip()).sum())
    stripped = non_null.str.strip()
    lower_groups = stripped.groupby(stripped.str.lower()).nunique()
    inconsistent_keys = int((lower_groups > 1).sum())
    return ws_count, inconsistent_keys


def _count_mixed_date_formats(series: pd.Series) -> int:
    """Count non-ISO date strings in a date-like text column."""
    if not is_text_series(series):
        return 0
    non_null = series.dropna().astype(str).str.strip()
    if len(non_null) == 0:
        return 0
    iso_mask = non_null.str.match(r"^\d{4}-\d{2}-\d{2}")
    return int((~iso_mask).sum())


def _iqr_outlier_count(series: pd.Series) -> tuple[int, float | None, float | None]:
    vals = pd.to_numeric(series, errors="coerce").dropna()
    if len(vals) < 10:
        return 0, None, None
    q1 = float(vals.quantile(0.25))
    q3 = float(vals.quantile(0.75))
    iqr = q3 - q1
    if iqr == 0:
        return 0, round(q1, 4), round(q3, 4)
    low = q1 - 1.5 * iqr
    high = q3 + 1.5 * iqr
    cnt = int(((vals < low) | (vals > high)).sum())
    return cnt, round(low, 4), round(high, 4)


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """Return full profiling diagnostics, column statistics, issues list, and Data Quality Score."""
    n_rows = len(df)
    n_cols = len(df.columns)
    total_cells = max(n_rows * n_cols, 1)

    total_nulls = int(df.isna().sum().sum())
    dup_rows = int(df.duplicated().sum())

    total_ws_issues = 0
    total_casing_groups = 0
    total_string_numeric_cols = 0
    total_mixed_date_cells = 0
    total_outlier_cells = 0

    issues: list[dict[str, Any]] = []
    columns_profile: list[dict[str, Any]] = []

    if dup_rows > 0:
        issues.append({
            "severity": "high" if dup_rows / max(n_rows, 1) > 0.03 else "medium",
            "category": "Duplicates",
            "column": "(row-level)",
            "count": dup_rows,
            "message": f"{dup_rows} exact duplicate row(s) detected ({round(dup_rows / max(n_rows, 1) * 100, 1)}% of dataset).",
            "recommended_action": "Remove exact duplicate rows",
        })

    for col in df.columns:
        s = df[col]
        null_cnt = int(s.isna().sum())
        null_pct = round((null_cnt / max(n_rows, 1)) * 100.0, 2)
        non_null = s.dropna()
        nunique = int(non_null.nunique())

        col_info: dict[str, Any] = {
            "name": col,
            "dtype": str(s.dtype),
            "null_count": null_cnt,
            "null_pct": null_pct,
            "unique_count": nunique,
            "kind": "text",
            "issues": [],
            "stats": {},
            "top_values": [],
        }

        if null_cnt > 0:
            col_info["issues"].append(f"{null_cnt} missing")
            issues.append({
                "severity": "high" if null_pct >= 10 else ("medium" if null_pct >= 3 else "low"),
                "category": "Missing Values",
                "column": col,
                "count": null_cnt,
                "message": f"{null_cnt} missing values ({null_pct}%).",
                "recommended_action": "Impute numeric median or categorical mode/Unknown",
            })

        is_curr_pct, num_fmt = detect_currency_or_percent(s)
        is_date = detect_date_like(s)

        if is_numeric_series(s):
            col_info["kind"] = "numeric"
            vals = pd.to_numeric(s, errors="coerce").dropna()
            if len(vals) > 0:
                outliers, low_b, high_b = _iqr_outlier_count(vals)
                total_outlier_cells += outliers
                col_info["stats"] = {
                    "min": safe_json_value(vals.min()),
                    "max": safe_json_value(vals.max()),
                    "mean": round(float(vals.mean()), 4),
                    "median": round(float(vals.median()), 4),
                    "std": round(float(vals.std(ddof=1)) if len(vals) > 1 else 0.0, 4),
                    "q25": round(float(vals.quantile(0.25)), 4),
                    "q75": round(float(vals.quantile(0.75)), 4),
                    "outliers_iqr": outliers,
                    "iqr_lower": low_b,
                    "iqr_upper": high_b,
                }
                if outliers > 0:
                    col_info["issues"].append(f"{outliers} IQR outliers")
        elif is_curr_pct:
            col_info["kind"] = f"formatted_{num_fmt}"
            total_string_numeric_cols += 1
            col_info["issues"].append(f"stored as {num_fmt} text")
            issues.append({
                "severity": "high",
                "category": "Type Mismatch",
                "column": col,
                "count": int(len(non_null)),
                "message": f"Numeric {num_fmt} values stored as formatted text strings (blocks SQL aggregation & ML).",
                "recommended_action": "Auto-parse formatted currency/percentage strings to numeric",
            })
        elif is_date:
            col_info["kind"] = "date"
            non_iso = _count_mixed_date_formats(s)
            total_mixed_date_cells += non_iso
            if non_iso > 0:
                col_info["issues"].append(f"{non_iso} non-ISO dates")
                issues.append({
                    "severity": "medium",
                    "category": "Date Format",
                    "column": col,
                    "count": non_iso,
                    "message": f"{non_iso} value(s) are not in ISO YYYY-MM-DD format.",
                    "recommended_action": "Standardize date columns to ISO YYYY-MM-DD",
                })
        else:
            ws_cnt, case_cnt = _count_text_hygiene_issues(s)
            total_ws_issues += ws_cnt
            total_casing_groups += case_cnt
            if ws_cnt > 0:
                col_info["issues"].append(f"{ws_cnt} whitespace issues")
                issues.append({
                    "severity": "medium",
                    "category": "Whitespace",
                    "column": col,
                    "count": ws_cnt,
                    "message": f"{ws_cnt} cell(s) have leading/trailing whitespace.",
                    "recommended_action": "Trim whitespace",
                })
            if case_cnt > 0:
                col_info["issues"].append(f"{case_cnt} casing conflicts")
                issues.append({
                    "severity": "medium",
                    "category": "Inconsistent Casing",
                    "column": col,
                    "count": case_cnt,
                    "message": f"{case_cnt} distinct label(s) appear with conflicting letter casing.",
                    "recommended_action": "Standardize text casing (Title Case)",
                })

        if is_text_series(s) and len(non_null) > 0:
            vc = non_null.astype(str).value_counts().head(6)
            col_info["top_values"] = [{"value": str(k), "count": int(v)} for k, v in vc.items()]

        columns_profile.append(col_info)

    # Composite Data Quality Score (0-100): transparent weighted rubric
    completeness = max(0.0, 1.0 - (total_nulls / total_cells)) * 100.0
    uniqueness = max(0.0, 1.0 - (dup_rows / max(n_rows, 1))) * 100.0
    consistency_penalty = (
        (total_ws_issues / total_cells) * 180.0
        + total_casing_groups * 2.2
        + total_mixed_date_cells / max(n_rows, 1) * 12.0
    )
    consistency = max(0.0, 100.0 - consistency_penalty)
    type_validity = max(0.0, 100.0 - (total_string_numeric_cols * 14.0))

    quality_score = round(
        0.35 * completeness + 0.25 * uniqueness + 0.20 * consistency + 0.20 * type_validity,
        1,
    )
    quality_score = float(np.clip(quality_score, 0.0, 100.0))

    # Severity sorting
    sev_order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda x: (sev_order.get(x["severity"], 3), -x["count"]))

    return {
        "row_count": n_rows,
        "column_count": n_cols,
        "duplicate_rows": dup_rows,
        "total_missing_cells": total_nulls,
        "missing_pct": round((total_nulls / total_cells) * 100.0, 2),
        "whitespace_issues": total_ws_issues,
        "casing_conflicts": total_casing_groups,
        "formatted_numeric_columns": total_string_numeric_cols,
        "mixed_date_cells": total_mixed_date_cells,
        "outlier_cells": total_outlier_cells,
        "quality_score": quality_score,
        "dimensions": {
            "completeness": round(completeness, 1),
            "uniqueness": round(uniqueness, 1),
            "consistency": round(consistency, 1),
            "type_validity": round(type_validity, 1),
        },
        "issues": issues,
        "columns": columns_profile,
    }


def compute_quick_quality_score(df: pd.DataFrame) -> float:
    return float(profile_dataframe(df)["quality_score"])
