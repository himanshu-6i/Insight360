"""Scikit-learn Business Forecasting Engine with walk-forward backtesting & scenario modeling."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.schemas.models import ForecastRequest
from app.services.ingestion import is_numeric_series, load_dataset_df


Z_SCORES = {80: 1.2816, 90: 1.6449, 95: 1.96}


def _period_len_per_year(freq: str) -> int:
    return {"W": 52, "ME": 12, "QE": 4}.get(freq, 12)


def _format_period_label(ts: pd.Timestamp, freq: str) -> str:
    if freq == "QE":
        return f"{ts.year}-Q{ts.quarter}"
    if freq == "W":
        return ts.strftime("%Y-%m-%d")
    return ts.strftime("%Y-%m")


def _build_features_row(idx: int, ts: pd.Timestamp, history: list[float], freq: str) -> list[float]:
    period_k = _period_len_per_year(freq)
    angle1 = 2.0 * math.pi * (idx / period_k)
    angle2 = 4.0 * math.pi * (idx / period_k)
    lag1 = history[-1] if len(history) >= 1 else 0.0
    lag2 = history[-2] if len(history) >= 2 else lag1
    lag3 = history[-3] if len(history) >= 3 else lag1
    lag_season = history[-period_k] if len(history) >= period_k else lag1
    roll3 = float(np.mean(history[-3:])) if history else 0.0
    roll6 = float(np.mean(history[-6:])) if history else roll3
    month_num = float(ts.month)
    return [
        float(idx),
        math.sin(angle1),
        math.cos(angle1),
        math.sin(angle2),
        math.cos(angle2),
        month_num,
        lag1,
        lag2,
        lag3,
        lag_season,
        roll3,
        roll6,
    ]


def _make_training_matrix(values: list[float], dates: list[pd.Timestamp], freq: str, start_idx: int) -> tuple[np.ndarray, np.ndarray]:
    X_rows: list[list[float]] = []
    y_rows: list[float] = []
    for i in range(start_idx, len(values)):
        hist = values[:i]
        X_rows.append(_build_features_row(i, dates[i], hist, freq))
        y_rows.append(values[i])
    return np.asarray(X_rows, dtype=float), np.asarray(y_rows, dtype=float)


def _make_model(name: str):
    if name == "ridge":
        return Pipeline([("scaler", StandardScaler()), ("reg", Ridge(alpha=2.5))])
    if name == "random_forest":
        return RandomForestRegressor(n_estimators=160, max_depth=6, random_state=42)
    if name == "gradient_boosting":
        return GradientBoostingRegressor(n_estimators=120, max_depth=3, learning_rate=0.06, random_state=42)
    raise ValueError(f"Unknown model: {name}")


def _recursive_predict(
    model: Any,
    model_name: str,
    train_vals: list[float],
    train_dates: list[pd.Timestamp],
    future_dates: list[pd.Timestamp],
    freq: str,
) -> list[float]:
    if model_name == "seasonal_naive":
        period_k = _period_len_per_year(freq)
        n = len(train_vals)
        x = np.arange(n, dtype=float)
        slope = float(np.polyfit(x, np.asarray(train_vals, dtype=float), 1)[0]) if n >= 3 else 0.0
        preds = []
        for h in range(len(future_dates)):
            step_idx = n + h
            if n >= period_k:
                base = train_vals[step_idx - period_k * ((h // period_k) + 1)]
                preds.append(float(base + slope * period_k * 0.5))
            else:
                preds.append(float(train_vals[-1] + slope * (h + 1)))
        return preds

    hist = list(train_vals)
    base_idx = len(train_vals)
    preds = []
    for h, ts in enumerate(future_dates):
        feat = np.asarray([_build_features_row(base_idx + h, ts, hist, freq)], dtype=float)
        y_hat = float(model.predict(feat)[0])
        # Keep non-negative when historical target is strictly non-negative
        if min(train_vals) >= 0 and y_hat < 0:
            y_hat = 0.0
        preds.append(y_hat)
        hist.append(y_hat)
    return preds


def _calc_metrics(y_true: list[float], y_pred: list[float]) -> dict[str, float]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    mae = float(mean_absolute_error(yt, yp))
    rmse = float(math.sqrt(mean_squared_error(yt, yp)))
    denom = np.where(np.abs(yt) < 1e-9, np.nan, np.abs(yt))
    mape_vals = np.abs(yt - yp) / denom
    mape = float(np.nanmean(mape_vals) * 100.0) if np.any(~np.isnan(mape_vals)) else 0.0
    r2 = float(r2_score(yt, yp)) if len(yt) >= 2 and np.var(yt) > 1e-9 else 0.0
    return {
        "mape": round(mape, 2),
        "rmse": round(rmse, 2),
        "mae": round(mae, 2),
        "r2": round(r2, 3),
    }


def _future_timestamps(last_ts: pd.Timestamp, horizon: int, freq: str) -> list[pd.Timestamp]:
    rng = pd.date_range(start=last_ts, periods=horizon + 1, freq=freq)
    return [pd.Timestamp(t) for t in rng[1:]]


def run_forecast(dataset_meta: dict[str, Any], req: ForecastRequest) -> dict[str, Any]:
    df = load_dataset_df(dataset_meta)
    roles = dataset_meta["roles"]

    date_col = req.date_column if req.date_column in df.columns else roles.get("default_date")
    target_col = req.target_column if req.target_column in df.columns else roles.get("default_primary_measure")

    if not date_col or date_col not in df.columns:
        raise ValueError("Dataset does not contain a usable date column for time-series forecasting.")
    if not target_col or target_col not in df.columns or not is_numeric_series(df[target_col]):
        raise ValueError("Please select a valid numeric target metric to forecast.")

    # Optional segment filter (e.g., forecast only North America or AI & Analytics)
    scope_label = "Full Portfolio"
    if req.filter_column and req.filter_value and req.filter_column in df.columns:
        df = df[df[req.filter_column].astype(str) == str(req.filter_value)].copy()
        scope_label = f"{req.filter_column} = {req.filter_value}"

    dt = pd.to_datetime(df[date_col], errors="coerce", format="mixed")
    ts_df = pd.DataFrame({"dt": dt, "y": pd.to_numeric(df[target_col], errors="coerce")}).dropna()
    if len(ts_df) < 10:
        raise ValueError("Insufficient valid timestamped records to run forecasting (need at least 10 rows).")

    agg = ts_df.set_index("dt")["y"].resample(req.frequency).sum().sort_index()
    # Drop trailing partial zero periods if dataset ended cleanly at boundary, keep internal zeros
    agg = agg[agg.index.notna()]
    if len(agg) < 8:
        raise ValueError(f"Only {len(agg)} aggregated periods found for frequency '{req.frequency}'. Try switching frequency to Weekly or Monthly.")

    dates = [pd.Timestamp(t) for t in agg.index]
    values = [float(v) for v in agg.values]
    n = len(values)

    holdout = min(max(3, n // 5), 6) if n >= 12 else max(2, n // 4)
    train_end = n - holdout
    start_idx = min(3, max(1, train_end // 4))

    train_vals = values[:train_end]
    train_dates = dates[:train_end]
    test_vals = values[train_end:]
    test_dates = dates[train_end:]

    candidate_models = ["ridge", "random_forest", "gradient_boosting", "seasonal_naive"]
    leaderboard: list[dict[str, Any]] = []
    backtest_preds: dict[str, list[float]] = {}
    full_forecasts: dict[str, list[float]] = {}
    future_dates = _future_timestamps(dates[-1], req.horizon, req.frequency)

    X_train_bt, y_train_bt = _make_training_matrix(train_vals, train_dates, req.frequency, start_idx)
    X_full, y_full = _make_training_matrix(values, dates, req.frequency, start_idx)

    for m_name in candidate_models:
        if m_name == "seasonal_naive":
            bt_pred = _recursive_predict(None, m_name, train_vals, train_dates, test_dates, req.frequency)
            fc_pred = _recursive_predict(None, m_name, values, dates, future_dates, req.frequency)
        else:
            bt_model = _make_model(m_name)
            bt_model.fit(X_train_bt, y_train_bt)
            bt_pred = _recursive_predict(bt_model, m_name, train_vals, train_dates, test_dates, req.frequency)

            full_model = _make_model(m_name)
            full_model.fit(X_full, y_full)
            fc_pred = _recursive_predict(full_model, m_name, values, dates, future_dates, req.frequency)

        metrics = _calc_metrics(test_vals, bt_pred)
        backtest_preds[m_name] = bt_pred
        full_forecasts[m_name] = fc_pred
        leaderboard.append({
            "model": m_name,
            "label": _model_label(m_name),
            **metrics,
        })

    # Compute inverse-MAPE weighted ensemble across top 3 base models
    sorted_base = sorted(leaderboard, key=lambda x: x["mape"])
    top_k = sorted_base[:3]
    weights = {}
    inv_sum = 0.0
    for item in top_k:
        w = 1.0 / max(item["mape"], 0.5)
        weights[item["model"]] = w
        inv_sum += w
    weights = {k: v / inv_sum for k, v in weights.items()}

    ens_bt = [
        sum(backtest_preds[m][i] * w for m, w in weights.items())
        for i in range(len(test_vals))
    ]
    ens_fc = [
        sum(full_forecasts[m][i] * w for m, w in weights.items())
        for i in range(len(future_dates))
    ]
    ens_metrics = _calc_metrics(test_vals, ens_bt)
    backtest_preds["ensemble"] = ens_bt
    full_forecasts["ensemble"] = ens_fc
    leaderboard.append({
        "model": "ensemble",
        "label": "Weighted Ensemble Blend",
        "weights": {k: round(v, 3) for k, v in weights.items()},
        **ens_metrics,
    })

    leaderboard.sort(key=lambda x: (x["mape"], x["rmse"]))

    if req.model == "auto":
        selected_model = leaderboard[0]["model"]
    else:
        selected_model = req.model

    chosen_entry = next(x for x in leaderboard if x["model"] == selected_model)
    chosen_bt = backtest_preds[selected_model]
    chosen_fc_base = full_forecasts[selected_model]

    # Residual std from holdout backtest to build honest expanding prediction intervals
    residuals = np.asarray(test_vals, dtype=float) - np.asarray(chosen_bt, dtype=float)
    resid_std = float(np.std(residuals, ddof=1)) if len(residuals) > 1 else float(np.mean(np.abs(residuals)))
    if resid_std < 1e-6:
        resid_std = float(np.std(values) * 0.08)
    z = Z_SCORES.get(req.confidence_level, 1.6449)

    # Apply What-If Growth Scenario compounding smoothly across horizon
    scenario_factor = req.growth_scenario_pct / 100.0
    non_negative = min(values) >= 0

    timeline: list[dict[str, Any]] = []
    for i in range(n):
        point: dict[str, Any] = {
            "period": _format_period_label(dates[i], req.frequency),
            "actual": round(values[i], 2),
            "backtest": round(chosen_bt[i - train_end], 2) if i >= train_end else None,
            "forecast": None,
            "scenario_forecast": None,
            "lower": None,
            "upper": None,
            "is_future": False,
        }
        timeline.append(point)

    forecast_rows: list[dict[str, Any]] = []
    for h, ts in enumerate(future_dates):
        base_val = chosen_fc_base[h]
        # Gradually ramp scenario adjustment to requested % over horizon
        adj_mult = 1.0 + scenario_factor * ((h + 1) / max(req.horizon, 1))
        scen_val = base_val * adj_mult
        band = z * resid_std * math.sqrt(1.0 + 0.18 * h)
        low = scen_val - band
        high = scen_val + band
        if non_negative:
            low = max(0.0, low)
            scen_val = max(0.0, scen_val)
            base_val = max(0.0, base_val)

        label = _format_period_label(ts, req.frequency)
        row = {
            "period": label,
            "actual": None,
            "backtest": None,
            "forecast": round(base_val, 2),
            "scenario_forecast": round(scen_val, 2),
            "lower": round(low, 2),
            "upper": round(high, 2),
            "is_future": True,
        }
        timeline.append(row)
        forecast_rows.append(row)

    # Summary KPIs for Forecast Studio
    recent_window = values[-req.horizon:] if n >= req.horizon else values
    recent_total = float(np.sum(recent_window))
    forecast_total = float(sum(r["scenario_forecast"] for r in forecast_rows))
    base_forecast_total = float(sum(r["forecast"] for r in forecast_rows))
    projected_growth_pct = round(((forecast_total - recent_total) / abs(recent_total)) * 100.0, 1) if recent_total else 0.0

    # Linear trend slope summary
    slope_val = float(np.polyfit(np.arange(n, dtype=float), np.asarray(values, dtype=float), 1)[0])
    trend_direction = "Upward" if slope_val > 0 else ("Downward" if slope_val < 0 else "Flat")

    # Feature-based insights from Ridge or Random Forest on full history
    drivers = [
        f"Historical {trend_direction.lower()} drift of {round(slope_val, 2):+,.2f} per period across {n} observed periods.",
        f"Best backtested model: {chosen_entry['label']} (MAPE {chosen_entry['mape']}%, R² {chosen_entry['r2']}).",
        f"Next {req.horizon} period projection totals {forecast_total:,.2f} ({projected_growth_pct:+.1f}% vs prior {len(recent_window)} periods).",
    ]
    if abs(req.growth_scenario_pct) > 0:
        drivers.append(f"What-If scenario ({req.growth_scenario_pct:+.1f}% target shift) adds {forecast_total - base_forecast_total:+,.2f} relative to baseline.")

    # Available filter values for segment selector
    filter_dims = {}
    for col in roles.get("dimension_columns", [])[:3]:
        uniq = sorted([str(v) for v in df[col].dropna().unique()]) if col in df.columns else []
        if not req.filter_column and 1 < len(uniq) <= 25:
            filter_dims[col] = uniq

    return {
        "dataset_id": dataset_meta["id"],
        "scope": scope_label,
        "date_column": date_col,
        "target_column": target_col,
        "frequency": req.frequency,
        "horizon": req.horizon,
        "confidence_level": req.confidence_level,
        "growth_scenario_pct": req.growth_scenario_pct,
        "selected_model": selected_model,
        "selected_model_label": chosen_entry["label"],
        "holdout_periods": holdout,
        "history_periods": n,
        "metrics": {
            "mape": chosen_entry["mape"],
            "rmse": chosen_entry["rmse"],
            "mae": chosen_entry["mae"],
            "r2": chosen_entry["r2"],
        },
        "summary": {
            "recent_total": round(recent_total, 2),
            "base_forecast_total": round(base_forecast_total, 2),
            "scenario_forecast_total": round(forecast_total, 2),
            "projected_growth_pct": projected_growth_pct,
            "trend_direction": trend_direction,
            "slope_per_period": round(slope_val, 2),
            "peak_period": max(forecast_rows, key=lambda r: r["scenario_forecast"])["period"] if forecast_rows else None,
        },
        "leaderboard": leaderboard,
        "timeline": timeline,
        "forecast_rows": forecast_rows,
        "drivers": drivers,
        "filter_options": filter_dims,
    }


def _model_label(name: str) -> str:
    return {
        "ridge": "Ridge Regression (Trend + Fourier)",
        "random_forest": "Random Forest Regressor",
        "gradient_boosting": "Gradient Boosting Regressor",
        "seasonal_naive": "Seasonal Naive + Drift",
        "ensemble": "Weighted Ensemble Blend",
    }.get(name, name)
