"""Pydantic request and response schemas for Insight360 API."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class CleaningRules(BaseModel):
    drop_duplicates: bool = True
    trim_whitespace: bool = True
    standardize_case: Literal["none", "title", "upper", "lower"] = "title"
    parse_numeric_strings: bool = True
    parse_dates: bool = True
    numeric_imputation: Literal["median", "mean", "zero", "drop", "none"] = "median"
    categorical_imputation: Literal["mode", "unknown", "drop", "none"] = "unknown"
    cap_outliers_iqr: bool = False
    outlier_iqr_factor: float = Field(default=1.5, ge=1.0, le=5.0)
    column_overrides: dict[str, str] = Field(default_factory=dict)
    save_as_new: bool = True
    new_name: str | None = None


class SQLQueryRequest(BaseModel):
    sql: str = Field(..., min_length=1, max_length=20000)
    dataset_id: str | None = None
    limit: int = Field(default=500, ge=1, le=5000)
    source: str = "sql_studio"


class NL2SQLRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    dataset_id: str
    execute: bool = True
    use_llm: bool = True


class DashboardFilterRequest(BaseModel):
    dataset_id: str
    date_column: str | None = None
    primary_metric: str | None = None
    secondary_metric: str | None = None
    primary_dimension: str | None = None
    secondary_dimension: str | None = None
    matrix_row_dim: str | None = None
    matrix_col_dim: str | None = None
    granularity: Literal["month", "quarter", "year"] = "month"
    date_from: str | None = None
    date_to: str | None = None
    filters: dict[str, list[str]] = Field(default_factory=dict)


class ForecastRequest(BaseModel):
    dataset_id: str
    date_column: str | None = None
    target_column: str | None = None
    frequency: Literal["W", "ME", "QE"] = "ME"
    horizon: int = Field(default=6, ge=1, le=24)
    model: Literal["auto", "ensemble", "ridge", "random_forest", "gradient_boosting", "seasonal_naive"] = "auto"
    confidence_level: Literal[80, 90, 95] = 90
    filter_column: str | None = None
    filter_value: str | None = None
    growth_scenario_pct: float = Field(default=0.0, ge=-50.0, le=100.0)


class AnomalyRequest(BaseModel):
    dataset_id: str
    features: list[str] = Field(default_factory=list)
    method: Literal["ensemble", "isolation_forest", "modified_zscore", "iqr"] = "ensemble"
    contamination: float = Field(default=0.05, ge=0.01, le=0.20)
    group_by: str | None = None
    filters: dict[str, list[str]] = Field(default_factory=dict)


class AnomalyStatusUpdate(BaseModel):
    dataset_id: str
    row_key: str
    status: Literal["Open", "Reviewed", "Dismissed"]
    note: str = ""


class ReportRequest(BaseModel):
    dataset_id: str
    title: str | None = None
    focus_area: Literal["executive", "sales_growth", "risk_governance", "operations"] = "executive"
    horizon: int = Field(default=6, ge=3, le=12)
    use_llm: bool = True
    filters: dict[str, list[str]] = Field(default_factory=dict)
