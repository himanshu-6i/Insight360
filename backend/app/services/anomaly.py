"""Multi-method Anomaly Detection Engine with root-cause diagnostics & status persistence."""
from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from app.db.database import get_conn, utc_now_iso
from app.schemas.models import AnomalyRequest
from app.services.analytics import apply_filters
from app.services.ingestion import load_dataset_df, safe_json_value


def _modified_zscore_flags(values: np.ndarray, threshold: float = 3.5) -> tuple[np.ndarray, np.ndarray]:
    median = float(np.median(values))
    abs_dev = np.abs(values - median)
    mad = float(np.median(abs_dev))
    if mad < 1e-9:
        std = float(np.std(values))
        if std < 1e-9:
            return np.zeros(len(values), dtype=bool), np.zeros(len(values), dtype=float)
        scores = np.abs((values - np.mean(values)) / std)
    else:
        scores = 0.6745 * abs_dev / mad
    return scores > threshold, scores


def _iqr_flags(values: np.ndarray, factor: float = 1.5) -> tuple[np.ndarray, np.ndarray]:
    q1 = float(np.percentile(values, 25))
    q3 = float(np.percentile(values, 75))
    iqr = q3 - q1
    if iqr < 1e-9:
        return np.zeros(len(values), dtype=bool), np.zeros(len(values), dtype=float)
    low = q1 - factor * iqr
    high = q3 + factor * iqr
    dist = np.where(values < low, (low - values) / iqr, np.where(values > high, (values - high) / iqr, 0.0))
    return (values < low) | (values > high), dist


def _row_key(row: pd.Series, idx: int, id_col: str | None) -> str:
    if id_col and id_col in row.index and pd.notna(row[id_col]):
        return str(row[id_col])
    raw = f"{idx}_" + "_".join(str(row.get(c, "")) for c in list(row.index)[:4])
    return hashlib.md5(raw.encode("utf-8", errors="ignore")).hexdigest()[:12]


def _get_saved_statuses(dataset_id: str) -> dict[str, dict[str, str]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT row_key, status, note, updated_at FROM _i360_anomaly_statuses WHERE dataset_id = ?",
            (dataset_id,),
        ).fetchall()
    return {r["row_key"]: {"status": r["status"], "note": r["note"], "updated_at": r["updated_at"]} for r in rows}


def update_anomaly_status(dataset_id: str, row_key: str, status: str, note: str = "") -> dict[str, str]:
    now = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO _i360_anomaly_statuses (dataset_id, row_key, status, note, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(dataset_id, row_key) DO UPDATE SET
                status = excluded.status,
                note = excluded.note,
                updated_at = excluded.updated_at
            """,
            (dataset_id, row_key, status, note, now),
        )
    return {"dataset_id": dataset_id, "row_key": row_key, "status": status, "note": note, "updated_at": now}


def detect_anomalies(dataset_meta: dict[str, Any], req: AnomalyRequest) -> dict[str, Any]:
    raw_df = load_dataset_df(dataset_meta)
    df = apply_filters(raw_df, req.filters)
    roles = dataset_meta["roles"]
    measure_cols = roles.get("measure_columns", [])

    # Choose sensible default feature set for multivariate detection
    selected = [f for f in req.features if f in df.columns]
    if not selected:
        preferred = [c for c in ("revenue", "profit", "discount_pct", "profit_margin_pct", "cost", "quantity") if c in measure_cols]
        selected = preferred[:4] if preferred else measure_cols[:4]

    if not selected:
        raise ValueError("No numeric columns available for anomaly detection.")

    work = df.reset_index(drop=True).copy()
    feat_df = pd.DataFrame({c: pd.to_numeric(work[c], errors="coerce") for c in selected})
    valid_mask = feat_df.notna().all(axis=1)
    if valid_mask.sum() < 15:
        # Impute with medians so small-missing datasets still work smoothly
        for c in selected:
            feat_df[c] = feat_df[c].fillna(feat_df[c].median() if feat_df[c].notna().any() else 0.0)
    else:
        work = work.loc[valid_mask].reset_index(drop=True)
        feat_df = feat_df.loc[valid_mask].reset_index(drop=True)

    n = len(work)
    if n < 10:
        raise ValueError("Need at least 10 numeric records to run anomaly detection.")

    group_col = req.group_by if req.group_by and req.group_by in work.columns else None
    X = feat_df.to_numpy(dtype=float)

    # Method 1: Isolation Forest (multivariate)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    iso = IsolationForest(
        n_estimators=180,
        contamination=req.contamination,
        random_state=42,
    )
    iso_pred = iso.fit_predict(X_scaled)  # -1 = anomaly
    iso_raw = -iso.decision_function(X_scaled)  # higher = more anomalous
    iso_flags = iso_pred == -1
    # Normalize ISO score to 0-100
    iso_min, iso_max = float(iso_raw.min()), float(iso_raw.max())
    iso_norm = (iso_raw - iso_min) / max(iso_max - iso_min, 1e-9) * 100.0

    # Method 2 & 3: Modified Z-Score (MAD) and IQR per feature (optionally grouped!)
    mad_flags = np.zeros(n, dtype=bool)
    mad_max_score = np.zeros(n, dtype=float)
    iqr_flags = np.zeros(n, dtype=bool)
    iqr_max_score = np.zeros(n, dtype=float)

    # Dynamic Z-threshold mapped slightly to contamination so sensitivity slider reacts visibly
    z_thresh = float(np.clip(4.0 - req.contamination * 10.0, 2.4, 3.8))
    iqr_factor = float(np.clip(2.0 - req.contamination * 4.5, 1.3, 2.2))

    feature_z_matrix = np.zeros((n, len(selected)), dtype=float)
    feature_baseline_mean: dict[str, dict[str, float]] = {}

    if group_col:
        groups = work[group_col].fillna("Unknown").astype(str)
        for g_val in groups.unique():
            mask = (groups == g_val).to_numpy()
            idxs = np.where(mask)[0]
            if len(idxs) < 8:
                continue
            for j, col in enumerate(selected):
                vals = X[idxs, j]
                mf, ms = _modified_zscore_flags(vals, z_thresh)
                qf, qs = _iqr_flags(vals, iqr_factor)
                mad_flags[idxs] |= mf
                mad_max_score[idxs] = np.maximum(mad_max_score[idxs], ms)
                iqr_flags[idxs] |= qf
                iqr_max_score[idxs] = np.maximum(iqr_max_score[idxs], qs)
                mu = float(np.mean(vals))
                sd = float(np.std(vals)) or 1.0
                feature_z_matrix[idxs, j] = (vals - mu) / sd
                feature_baseline_mean.setdefault(col, {})[g_val] = mu
    else:
        for j, col in enumerate(selected):
            vals = X[:, j]
            mf, ms = _modified_zscore_flags(vals, z_thresh)
            qf, qs = _iqr_flags(vals, iqr_factor)
            mad_flags |= mf
            mad_max_score = np.maximum(mad_max_score, ms)
            iqr_flags |= qf
            iqr_max_score = np.maximum(iqr_max_score, qs)
            mu = float(np.mean(vals))
            sd = float(np.std(vals)) or 1.0
            feature_z_matrix[:, j] = (vals - mu) / sd
            feature_baseline_mean[col] = {"__all__": mu}

    votes = iso_flags.astype(int) + mad_flags.astype(int) + iqr_flags.astype(int)
    if req.method == "isolation_forest":
        final_flags = iso_flags
    elif req.method == "modified_zscore":
        final_flags = mad_flags
    elif req.method == "iqr":
        final_flags = iqr_flags
    else:
        # Ensemble consensus: flagged by at least 2 of 3 algorithms
        final_flags = votes >= 2

    # Composite anomaly score (0-100)
    mad_norm = np.clip((mad_max_score / 6.0) * 100.0, 0.0, 100.0)
    iqr_norm = np.clip((iqr_max_score / 3.0) * 100.0, 0.0, 100.0)
    composite_score = np.round(0.45 * iso_norm + 0.30 * mad_norm + 0.25 * iqr_norm, 1)

    date_col = roles.get("default_date")
    id_col = roles["id_columns"][0] if roles.get("id_columns") else None
    saved_statuses = _get_saved_statuses(dataset_meta["id"])

    # Compute global means & stds for clean human-readable explanations
    global_stats = {
        col: (float(feat_df[col].mean()), float(feat_df[col].std()) or 1.0, float(feat_df[col].quantile(0.05)), float(feat_df[col].quantile(0.95)))
        for col in selected
    }

    flagged_indices = np.where(final_flags)[0]
    # Sort descending by composite score
    flagged_indices = flagged_indices[np.argsort(-composite_score[flagged_indices])]

    anomalies: list[dict[str, Any]] = []
    severity_counts = {"Critical": 0, "High": 0, "Medium": 0}
    total_profit_impact = 0.0

    for idx in flagged_indices[:250]:
        row = work.iloc[idx]
        score = float(composite_score[idx])
        v_cnt = int(votes[idx])
        if score >= 75 or v_cnt == 3 and score >= 62:
            severity = "Critical"
        elif score >= 52 or v_cnt >= 2:
            severity = "High"
        else:
            severity = "Medium"
        severity_counts[severity] += 1

        # Top driver feature explanation
        z_row = feature_z_matrix[idx]
        top_j = int(np.argmax(np.abs(z_row)))
        driver_col = selected[top_j]
        driver_val = float(feat_df.iat[idx, top_j])
        driver_z = float(z_row[top_j])
        g_mu, g_sd, p05, p95 = global_stats[driver_col]
        scope_text = f"{group_col}='{row[group_col]}'" if group_col else "dataset"
        direction = "above" if driver_z >= 0 else "below"
        reason = (
            f"{driver_col.replace('_', ' ').title()} ({driver_val:,.2f}) is "
            f"{abs(driver_z):.1f}σ {direction} {scope_text} baseline "
            f"(typical range {p05:,.1f}–{p95:,.1f})."
        )
        if "profit" in row.index and pd.notna(row["profit"]):
            pval = float(row["profit"])
            if pval < 0:
                reason += f" Negative profit exposure: {pval:,.2f}."
                total_profit_impact += abs(pval)

        rkey = _row_key(row, int(idx), id_col)
        st_info = saved_statuses.get(rkey, {"status": "Open", "note": ""})

        methods_hit = []
        if iso_flags[idx]:
            methods_hit.append("Isolation Forest")
        if mad_flags[idx]:
            methods_hit.append("MAD Z-Score")
        if iqr_flags[idx]:
            methods_hit.append("IQR Fence")

        record_preview = {k: safe_json_value(row[k]) for k in list(work.columns)}
        anomalies.append({
            "row_key": rkey,
            "score": score,
            "severity": severity,
            "votes": v_cnt,
            "methods_hit": methods_hit,
            "driver_feature": driver_col,
            "driver_value": round(driver_val, 2),
            "driver_zscore": round(driver_z, 2),
            "reason": reason,
            "status": st_info["status"],
            "note": st_info["note"],
            "date": safe_json_value(row[date_col]) if date_col and date_col in row.index else None,
            "record": record_preview,
        })

    # Time-series scatter overlay (first selected feature or revenue/profit)
    y_axis_col = "profit_margin_pct" if "profit_margin_pct" in selected else selected[0]
    x_axis_col = "discount_pct" if "discount_pct" in selected and y_axis_col != "discount_pct" else (selected[1] if len(selected) > 1 else selected[0])

    # Downsample normal points to keep chart responsive & razor sharp
    normal_indices = np.where(~final_flags)[0]
    rng = np.random.default_rng(42)
    sample_normal = rng.choice(normal_indices, size=min(280, len(normal_indices)), replace=False) if len(normal_indices) > 0 else []

    scatter_points: list[dict[str, Any]] = []
    for idx in sample_normal:
        scatter_points.append({
            "x": round(float(feat_df.at[idx, x_axis_col]), 2),
            "y": round(float(feat_df.at[idx, y_axis_col]), 2),
            "is_anomaly": False,
            "score": float(composite_score[idx]),
            "label": str(work.at[idx, id_col]) if id_col else f"Row {idx + 1}",
        })
    for idx in flagged_indices[:140]:
        scatter_points.append({
            "x": round(float(feat_df.at[idx, x_axis_col]), 2),
            "y": round(float(feat_df.at[idx, y_axis_col]), 2),
            "is_anomaly": True,
            "score": float(composite_score[idx]),
            "label": str(work.at[idx, id_col]) if id_col else f"Row {idx + 1}",
        })

    # Breakdown by dimension (which region/category produces most anomalies)
    breakdown_dim = "category" if "category" in work.columns else (roles["dimension_columns"][0] if roles.get("dimension_columns") else None)
    breakdown_by_dim: list[dict[str, Any]] = []
    if breakdown_dim:
        tmp_df = pd.DataFrame({
            "dim": work[breakdown_dim].fillna("Unknown").astype(str),
            "flag": final_flags.astype(int),
        })
        grp = tmp_df.groupby("dim", as_index=False).agg(total=("flag", "count"), anomalies=("flag", "sum"))
        grp["rate_pct"] = (grp["anomalies"] / grp["total"] * 100.0).round(2)
        grp = grp.sort_values("anomalies", ascending=False).head(8)
        breakdown_by_dim = grp.to_dict(orient="records")

    # Timeline anomaly trend
    timeline: list[dict[str, Any]] = []
    if date_col and date_col in work.columns:
        dt = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
        tdf = pd.DataFrame({
            "period": dt.dt.strftime("%Y-%m"),
            "flag": final_flags.astype(int),
        }).dropna()
        if len(tdf) > 0:
            tgrp = tdf.groupby("period", as_index=False).agg(total=("flag", "count"), anomalies=("flag", "sum")).sort_values("period")
            timeline = tgrp.to_dict(orient="records")

    return {
        "dataset_id": dataset_meta["id"],
        "method": req.method,
        "features": selected,
        "available_features": measure_cols,
        "group_by": group_col,
        "available_dimensions": roles.get("dimension_columns", []),
        "contamination": req.contamination,
        "summary": {
            "total_records": n,
            "anomaly_count": int(final_flags.sum()),
            "anomaly_rate_pct": round(float(final_flags.sum()) / n * 100.0, 2),
            "critical_count": severity_counts["Critical"],
            "high_count": severity_counts["High"],
            "medium_count": severity_counts["Medium"],
            "negative_profit_exposure": round(total_profit_impact, 2),
            "open_count": sum(1 for a in anomalies if a["status"] == "Open"),
        },
        "method_counts": {
            "isolation_forest": int(iso_flags.sum()),
            "modified_zscore": int(mad_flags.sum()),
            "iqr": int(iqr_flags.sum()),
            "ensemble": int((votes >= 2).sum()),
        },
        "scatter": {
            "x_label": x_axis_col,
            "y_label": y_axis_col,
            "points": scatter_points,
        },
        "breakdown_dim": breakdown_dim,
        "breakdown": breakdown_by_dim,
        "timeline": timeline,
        "anomalies": anomalies,
    }
