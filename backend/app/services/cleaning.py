"""Automated Data Cleaning Pipeline with full auditable transformation log."""
from __future__ import annotations

import json
import re
from typing import Any

import numpy as np
import pandas as pd

from app.db.database import get_conn, utc_now_iso
from app.schemas.models import CleaningRules
from app.services.ingestion import (
    detect_currency_or_percent,
    detect_date_like,
    is_numeric_series,
    is_text_series,
    load_dataset_df,
    save_dataframe_as_dataset,
)
from app.services.profiling import profile_dataframe


def _strip_numeric_string(val: Any) -> float | Any:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return np.nan
    s = str(val).strip()
    if s == "" or s.lower() in ("null", "none", "nan", "n/a", "na", "-"):
        return np.nan
    cleaned = re.sub(r"[\$€£₹,%\s]", "", s)
    try:
        return float(cleaned)
    except ValueError:
        return np.nan


def clean_dataframe(df: pd.DataFrame, rules: CleaningRules) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run configurable enterprise cleaning rules and return (cleaned_df, audit_report)."""
    before_profile = profile_dataframe(df)
    work = df.copy()
    steps: list[dict[str, Any]] = []
    cells_modified = 0
    rows_before = len(work)

    # Step 1: Normalize empty sentinel strings to NaN across text columns
    sentinel_replaced = 0
    for col in work.columns:
        if is_text_series(work[col]):
            raw = work[col]
            lower_stripped = raw.astype("string").str.strip().str.lower()
            mask = raw.notna() & lower_stripped.isin(["", "null", "none", "nan", "n/a", "na", "nil"])
            cnt = int(mask.sum())
            if cnt > 0:
                work.loc[mask, col] = np.nan
                sentinel_replaced += cnt
    if sentinel_replaced > 0:
        cells_modified += sentinel_replaced
        steps.append({
            "step": "Normalize Empty Sentinels",
            "column": "(text columns)",
            "affected": sentinel_replaced,
            "detail": f"Converted {sentinel_replaced} blank/N/A/null text token(s) to proper missing values.",
        })

    # Step 2: Parse currency & percentage strings to numeric
    if rules.parse_numeric_strings:
        for col in work.columns:
            is_curr_pct, fmt = detect_currency_or_percent(work[col])
            if is_curr_pct:
                non_null_before = int(work[col].notna().sum())
                parsed = work[col].apply(_strip_numeric_string)
                work[col] = pd.to_numeric(parsed, errors="coerce")
                converted = int(work[col].notna().sum())
                cells_modified += converted
                steps.append({
                    "step": "Parse Numeric Strings",
                    "column": col,
                    "affected": converted,
                    "detail": f"Converted {converted}/{non_null_before} formatted {fmt} string(s) to numeric float.",
                })

    # Step 3: Parse & standardize dates to ISO YYYY-MM-DD
    if rules.parse_dates:
        for col in work.columns:
            if detect_date_like(work[col]):
                before_vals = work[col].astype("string").fillna("")
                try:
                    parsed = pd.to_datetime(work[col], errors="coerce", format="mixed")
                except TypeError:
                    parsed = pd.to_datetime(work[col], errors="coerce")
                if parsed.notna().mean() >= 0.7:
                    iso_series = parsed.dt.strftime("%Y-%m-%d").where(parsed.notna(), None)
                    changed = int((before_vals != iso_series.fillna("")).sum())
                    work[col] = iso_series
                    if changed > 0:
                        cells_modified += changed
                        steps.append({
                            "step": "Standardize Dates (ISO-8601)",
                            "column": col,
                            "affected": changed,
                            "detail": f"Standardized {changed} date value(s) to YYYY-MM-DD format.",
                        })

    # Step 4: Trim whitespace
    if rules.trim_whitespace:
        for col in work.columns:
            if is_text_series(work[col]) and not detect_date_like(work[col]):
                non_null_mask = work[col].notna()
                trimmed = work.loc[non_null_mask, col].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
                changed = int((work.loc[non_null_mask, col].astype(str) != trimmed).sum())
                if changed > 0:
                    work.loc[non_null_mask, col] = trimmed
                    cells_modified += changed
                    steps.append({
                        "step": "Trim Whitespace",
                        "column": col,
                        "affected": changed,
                        "detail": f"Removed excess leading/trailing/repeated whitespace in {changed} cell(s).",
                    })

    # Step 5: Standardize casing for low-cardinality categorical text columns
    if rules.standardize_case != "none":
        for col in work.columns:
            if not is_text_series(work[col]):
                continue
            col_lower = col.lower()
            if "id" in col_lower or "email" in col_lower or "url" in col_lower or detect_date_like(work[col]):
                continue
            non_null_mask = work[col].notna()
            non_null = work.loc[non_null_mask, col].astype(str)
            if len(non_null) == 0 or non_null.nunique() > max(60, int(0.5 * len(work))):
                continue
            # Only apply automatically to columns with casing conflicts or clearly inconsistent case
            lower_groups = non_null.groupby(non_null.str.lower()).nunique()
            if int((lower_groups > 1).sum()) == 0:
                continue

            if rules.standardize_case == "title":
                # Build canonical form preferring most frequent non-all-caps form, else title case
                canonical: dict[str, str] = {}
                for k_lower, grp in non_null.groupby(non_null.str.lower()):
                    vc = grp.value_counts()
                    mixed = [v for v in vc.index if not v.isupper() and not v.islower()]
                    canonical[str(k_lower)] = mixed[0] if mixed else str(k_lower).title()
                transformed = non_null.str.lower().map(canonical)
            elif rules.standardize_case == "upper":
                transformed = non_null.str.upper()
            else:
                transformed = non_null.str.lower()

            changed = int((non_null != transformed).sum())
            if changed > 0:
                work.loc[non_null_mask, col] = transformed
                cells_modified += changed
                steps.append({
                    "step": f"Standardize Casing ({rules.standardize_case})",
                    "column": col,
                    "affected": changed,
                    "detail": f"Harmonized {changed} inconsistent casing value(s) in '{col}'.",
                })

    # Step 6: Remove exact duplicate rows
    if rules.drop_duplicates:
        dup_count = int(work.duplicated().sum())
        if dup_count > 0:
            work = work.drop_duplicates().reset_index(drop=True)
            steps.append({
                "step": "Drop Duplicate Rows",
                "column": "(row-level)",
                "affected": dup_count,
                "detail": f"Removed {dup_count} exact duplicate row(s).",
            })

    # Step 7: Impute or drop missing values
    for col in list(work.columns):
        null_cnt = int(work[col].isna().sum())
        if null_cnt == 0:
            continue
        override = rules.column_overrides.get(col)
        if is_numeric_series(work[col]):
            strategy = override or rules.numeric_imputation
            if strategy == "median":
                fill_val = float(work[col].median()) if work[col].notna().any() else 0.0
                work[col] = work[col].fillna(round(fill_val, 4))
                cells_modified += null_cnt
                steps.append({
                    "step": "Impute Missing (Median)",
                    "column": col,
                    "affected": null_cnt,
                    "detail": f"Filled {null_cnt} missing value(s) with column median ({round(fill_val, 2)}).",
                })
            elif strategy == "mean":
                fill_val = float(work[col].mean()) if work[col].notna().any() else 0.0
                work[col] = work[col].fillna(round(fill_val, 4))
                cells_modified += null_cnt
                steps.append({
                    "step": "Impute Missing (Mean)",
                    "column": col,
                    "affected": null_cnt,
                    "detail": f"Filled {null_cnt} missing value(s) with column mean ({round(fill_val, 2)}).",
                })
            elif strategy == "zero":
                work[col] = work[col].fillna(0)
                cells_modified += null_cnt
                steps.append({
                    "step": "Impute Missing (Zero)",
                    "column": col,
                    "affected": null_cnt,
                    "detail": f"Filled {null_cnt} missing value(s) with 0.",
                })
            elif strategy == "drop":
                work = work.dropna(subset=[col]).reset_index(drop=True)
                steps.append({
                    "step": "Drop Missing Rows",
                    "column": col,
                    "affected": null_cnt,
                    "detail": f"Dropped {null_cnt} row(s) missing '{col}'.",
                })
        else:
            strategy = override or rules.categorical_imputation
            if strategy == "mode":
                modes = work[col].dropna().mode()
                fill_val = str(modes.iloc[0]) if len(modes) > 0 else "Unknown"
                work[col] = work[col].fillna(fill_val)
                cells_modified += null_cnt
                steps.append({
                    "step": "Impute Missing (Mode)",
                    "column": col,
                    "affected": null_cnt,
                    "detail": f"Filled {null_cnt} missing value(s) with mode ('{fill_val}').",
                })
            elif strategy == "unknown":
                work[col] = work[col].fillna("Unknown")
                cells_modified += null_cnt
                steps.append({
                    "step": "Impute Missing (Unknown)",
                    "column": col,
                    "affected": null_cnt,
                    "detail": f"Filled {null_cnt} missing value(s) with 'Unknown'.",
                })
            elif strategy == "drop":
                work = work.dropna(subset=[col]).reset_index(drop=True)
                steps.append({
                    "step": "Drop Missing Rows",
                    "column": col,
                    "affected": null_cnt,
                    "detail": f"Dropped {null_cnt} row(s) missing '{col}'.",
                })

    # Step 8: Optional IQR Winsorization for numeric outliers
    if rules.cap_outliers_iqr:
        for col in work.columns:
            if not is_numeric_series(work[col]):
                continue
            if "id" in col.lower():
                continue
            vals = work[col].dropna()
            if len(vals) < 12:
                continue
            q1 = float(vals.quantile(0.25))
            q3 = float(vals.quantile(0.75))
            iqr = q3 - q1
            if iqr <= 0:
                continue
            low = q1 - rules.outlier_iqr_factor * iqr
            high = q3 + rules.outlier_iqr_factor * iqr
            clipped = work[col].clip(lower=low, upper=high)
            changed = int(((work[col] < low) | (work[col] > high)).sum())
            if changed > 0:
                work[col] = clipped.round(4)
                cells_modified += changed
                steps.append({
                    "step": "Cap Outliers (IQR Winsorize)",
                    "column": col,
                    "affected": changed,
                    "detail": f"Capped {changed} extreme value(s) to [{round(low, 2)}, {round(high, 2)}].",
                })

    after_profile = profile_dataframe(work)
    report = {
        "before_score": before_profile["quality_score"],
        "after_score": after_profile["quality_score"],
        "score_delta": round(after_profile["quality_score"] - before_profile["quality_score"], 1),
        "rows_before": rows_before,
        "rows_after": len(work),
        "rows_removed": rows_before - len(work),
        "cells_modified": cells_modified,
        "steps": steps,
        "before_profile": before_profile,
        "after_profile": after_profile,
    }
    return work, report


def run_and_persist_cleaning(dataset_meta: dict[str, Any], rules: CleaningRules) -> dict[str, Any]:
    """Execute automated cleaning on a persisted dataset and store log + cleaned table."""
    df = load_dataset_df(dataset_meta)
    cleaned_df, report = clean_dataframe(df, rules)

    if rules.save_as_new:
        new_name = rules.new_name or f"{dataset_meta['name']} (Cleaned)"
        saved = save_dataframe_as_dataset(
            cleaned_df,
            name=new_name,
            source_filename=f"cleaned_{dataset_meta['source_filename']}",
            description=f"Cleaned version of '{dataset_meta['name']}' (Quality: {report['before_score']} → {report['after_score']}).",
            parent_dataset_id=dataset_meta["id"],
            is_sample=False,
            quality_score=report["after_score"],
        )
        target_id = saved["id"]
    else:
        saved = save_dataframe_as_dataset(
            cleaned_df,
            name=dataset_meta["name"],
            source_filename=dataset_meta["source_filename"],
            description=dataset_meta.get("description", ""),
            parent_dataset_id=dataset_meta.get("parent_dataset_id"),
            is_sample=dataset_meta.get("is_sample", False),
            quality_score=report["after_score"],
            fixed_dataset_id=dataset_meta["id"],
            fixed_table_name=dataset_meta["table_name"],
        )
        target_id = saved["id"]

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO _i360_cleaning_logs
            (dataset_id, target_dataset_id, before_score, after_score, rows_before, rows_after,
             cells_modified, steps_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_meta["id"],
                target_id,
                report["before_score"],
                report["after_score"],
                report["rows_before"],
                report["rows_after"],
                report["cells_modified"],
                json.dumps(report["steps"]),
                utc_now_iso(),
            ),
        )

    return {
        "dataset": saved,
        "audit": report,
    }


def get_cleaning_logs(dataset_id: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if dataset_id:
            rows = conn.execute(
                "SELECT * FROM _i360_cleaning_logs WHERE dataset_id = ? OR target_dataset_id = ? ORDER BY id DESC LIMIT 25",
                (dataset_id, dataset_id),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM _i360_cleaning_logs ORDER BY id DESC LIMIT 25"
            ).fetchall()
    out = []
    for r in rows:
        item = dict(r)
        item["steps"] = json.loads(item.pop("steps_json"))
        out.append(item)
    return out
