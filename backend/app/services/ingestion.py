"""Dataset ingestion (CSV/Excel), semantic role detection, and SQLite persistence."""
from __future__ import annotations

import io
import json
import math
import re
import uuid
from typing import Any

import numpy as np
import pandas as pd

from app.db.database import get_conn, quote_ident, sanitize_identifier, utc_now_iso


ID_HINTS = ("id", "uuid", "code", "sku", "key", "number", "no", "invoice", "order_id", "txn")
DATE_HINTS = ("date", "time", "timestamp", "created", "updated", "month", "year", "period", "day")
MEASURE_HINTS = (
    "revenue", "sales", "profit", "cost", "amount", "price", "margin", "discount",
    "qty", "quantity", "total", "value", "score", "rate", "units", "income", "expense",
    "budget", "forecast", "target", "balance", "salary", "spend", "ltv", "cac", "fee",
)


def safe_json_value(val: Any) -> Any:
    """Convert numpy/pandas scalars to strict JSON-safe Python values."""
    if val is None:
        return None
    if isinstance(val, (pd.Timestamp,)):
        if pd.isna(val):
            return None
        return val.isoformat()
    if isinstance(val, (np.bool_, bool)):
        return bool(val)
    if isinstance(val, (np.integer, int)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, 6)
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    return str(val)


def dataframe_to_records(df: pd.DataFrame, max_rows: int | None = None) -> list[dict[str, Any]]:
    view = df.head(max_rows) if max_rows is not None else df
    raw_records = view.to_dict(orient="records")
    return [{k: safe_json_value(v) for k, v in row.items()} for row in raw_records]


def is_text_series(s: pd.Series) -> bool:
    return bool(pd.api.types.is_string_dtype(s) or s.dtype == object)


def is_numeric_series(s: pd.Series) -> bool:
    return bool(pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s))


def list_excel_sheets(file_bytes: bytes) -> list[str]:
    xl = pd.ExcelFile(io.BytesIO(file_bytes), engine="openpyxl")
    return [str(name) for name in xl.sheet_names]


def read_uploaded_file(file_bytes: bytes, filename: str, sheet_name: str | None = None) -> pd.DataFrame:
    lower = filename.lower()
    if lower.endswith(".csv") or lower.endswith(".tsv"):
        sep = "\t" if lower.endswith(".tsv") else ","
        last_err: Exception | None = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return pd.read_csv(io.BytesIO(file_bytes), sep=sep, encoding=encoding, low_memory=False)
            except Exception as exc:
                last_err = exc
        raise ValueError(f"Could not parse CSV file: {last_err}")
    if lower.endswith(".xlsx") or lower.endswith(".xlsm"):
        xl = pd.ExcelFile(io.BytesIO(file_bytes), engine="openpyxl")
        target = sheet_name if sheet_name and sheet_name in xl.sheet_names else xl.sheet_names[0]
        return pd.read_excel(xl, sheet_name=target)
    if lower.endswith(".xls"):
        raise ValueError("Legacy .xls binary format is not supported. Please save as .xlsx or .csv.")
    raise ValueError("Unsupported file type. Please upload a .csv, .tsv, or .xlsx file.")


def normalize_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """Sanitize and deduplicate column names for clean SQL compatibility."""
    seen: dict[str, int] = {}
    mapping: dict[str, str] = {}
    new_cols: list[str] = []
    for idx, col in enumerate(df.columns, start=1):
        base = sanitize_identifier(str(col), fallback=f"column_{idx}")
        if base in seen:
            seen[base] += 1
            candidate = f"{base}_{seen[base]}"
        else:
            seen[base] = 0
            candidate = base
        new_cols.append(candidate)
        mapping[str(col)] = candidate
    out = df.copy()
    out.columns = new_cols
    return out, mapping


def detect_currency_or_percent(series: pd.Series) -> tuple[bool, str]:
    """Detect whether a text series contains numeric currency/percent strings."""
    if not is_text_series(series):
        return False, "none"
    non_null = series.dropna().astype(str).str.strip()
    non_null = non_null[non_null != ""]
    if len(non_null) == 0:
        return False, "none"
    sample = non_null.head(200)
    currency_pat = re.compile(r"^[\-\+]?[\$€£₹]?\s*\d{1,3}(?:,\d{3})*(?:\.\d+)?$|^[\-\+]?[\$€£₹]?\d+(?:\.\d+)?$")
    pct_pat = re.compile(r"^[\-\+]?\d+(?:\.\d+)?\s*%$")

    pct_hits = sample.str.match(pct_pat).mean()
    if pct_hits >= 0.7:
        return True, "percent"

    has_symbol = sample.str.contains(r"[\$€£₹,]", regex=True).mean() > 0.15
    curr_hits = sample.str.match(currency_pat).mean()
    if has_symbol and curr_hits >= 0.7:
        return True, "currency"
    return False, "none"


def detect_date_like(series: pd.Series) -> bool:
    """Detect whether a text series represents parseable dates."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if not is_text_series(series):
        return False
    non_null = series.dropna().astype(str).str.strip()
    non_null = non_null[non_null != ""]
    if len(non_null) == 0:
        return False
    sample = non_null.head(150)
    # Require date separators or ISO structure so numeric IDs aren't treated as dates
    date_pattern = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}|^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|^[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}")
    if sample.str.match(date_pattern).mean() < 0.75:
        return False
    try:
        parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
    except TypeError:
        parsed = pd.to_datetime(sample, errors="coerce")
    return bool(parsed.notna().mean() >= 0.75)


def infer_schema_and_roles(df: pd.DataFrame) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build column metadata and smart BI role assignments (date, measures, dimensions, ids)."""
    schema: list[dict[str, Any]] = []
    dates: list[str] = []
    measures: list[str] = []
    dimensions: list[str] = []
    ids: list[str] = []

    n_rows = max(len(df), 1)
    for col in df.columns:
        s = df[col]
        col_lower = col.lower()
        null_count = int(s.isna().sum())
        non_null = s.dropna()
        nunique = int(non_null.nunique())
        sql_type = "TEXT"
        role = "dimension"

        if pd.api.types.is_datetime64_any_dtype(s) or detect_date_like(s):
            sql_type = "DATE"
            role = "date"
            dates.append(col)
        elif is_numeric_series(s):
            sql_type = "INTEGER" if pd.api.types.is_integer_dtype(s) else "REAL"
            is_id_name = any(col_lower == h or col_lower.endswith(f"_{h}") for h in ID_HINTS)
            if is_id_name and nunique / n_rows > 0.85:
                role = "id"
                ids.append(col)
            else:
                role = "measure"
                measures.append(col)
        else:
            is_id_name = any(col_lower == h or col_lower.endswith(f"_{h}") for h in ID_HINTS)
            if is_id_name and nunique / n_rows > 0.8:
                role = "id"
                ids.append(col)
            elif nunique <= max(50, int(0.45 * n_rows)):
                role = "dimension"
                dimensions.append(col)
            elif any(h in col_lower for h in DATE_HINTS) and detect_date_like(s):
                sql_type = "DATE"
                role = "date"
                dates.append(col)
            else:
                role = "text"
                dimensions.append(col)

        sample_vals = [safe_json_value(v) for v in non_null.unique()[:5]]
        schema.append({
            "name": col,
            "dtype": str(s.dtype),
            "sql_type": sql_type,
            "role": role,
            "null_count": null_count,
            "null_pct": round((null_count / n_rows) * 100.0, 2),
            "unique_count": nunique,
            "sample_values": sample_vals,
        })

    # Prioritize common BI measure/dimension names for default selections
    def _score_measure(name: str) -> int:
        nl = name.lower()
        for priority, kw in enumerate(("revenue", "sales", "amount", "profit", "income", "value", "total", "cost", "quantity", "qty")):
            if kw in nl:
                return priority
        return 100

    def _score_dim(name: str) -> int:
        nl = name.lower()
        for priority, kw in enumerate(("region", "category", "segment", "department", "country", "channel", "product", "customer")):
            if kw in nl:
                return priority
        return 100

    sorted_measures = sorted(measures, key=lambda c: (_score_measure(c), c))
    sorted_dims = sorted(
        [d for d in dimensions if any(s["name"] == d and s["unique_count"] <= 30 and s["unique_count"] >= 2 for s in schema)],
        key=lambda c: (_score_dim(c), c),
    ) or sorted(dimensions, key=lambda c: (_score_dim(c), c))

    roles = {
        "date_columns": dates,
        "measure_columns": sorted_measures,
        "dimension_columns": sorted_dims,
        "id_columns": ids,
        "default_date": dates[0] if dates else None,
        "default_primary_measure": sorted_measures[0] if sorted_measures else None,
        "default_secondary_measure": sorted_measures[1] if len(sorted_measures) > 1 else None,
        "default_primary_dimension": sorted_dims[0] if sorted_dims else None,
        "default_secondary_dimension": sorted_dims[1] if len(sorted_dims) > 1 else (sorted_dims[0] if sorted_dims else None),
    }
    return schema, roles


def save_dataframe_as_dataset(
    df: pd.DataFrame,
    name: str,
    source_filename: str,
    description: str = "",
    parent_dataset_id: str | None = None,
    is_sample: bool = False,
    quality_score: float | None = None,
    fixed_dataset_id: str | None = None,
    fixed_table_name: str | None = None,
) -> dict[str, Any]:
    """Persist DataFrame as a typed SQLite table and register metadata."""
    clean_df = df.copy()
    if not fixed_table_name:
        clean_df, _ = normalize_columns(clean_df)

    # Convert datetime columns to ISO date strings for portable SQLite querying
    for col in clean_df.columns:
        if pd.api.types.is_datetime64_any_dtype(clean_df[col]):
            clean_df[col] = clean_df[col].dt.strftime("%Y-%m-%d").where(clean_df[col].notna(), None)

    schema, roles = infer_schema_and_roles(clean_df)

    if quality_score is None:
        from app.services.profiling import compute_quick_quality_score
        quality_score = compute_quick_quality_score(clean_df)

    dataset_id = fixed_dataset_id or str(uuid.uuid4())[:8]
    if fixed_table_name:
        table_name = sanitize_identifier(fixed_table_name, fallback="dataset")
    else:
        slug = sanitize_identifier(name, fallback="dataset")[:36]
        table_name = f"ds_{slug}_{dataset_id[:6]}"

    with get_conn() as conn:
        # Ensure clean drop if re-seeding a fixed sample table
        if fixed_table_name:
            conn.execute(f"DROP TABLE IF EXISTS {quote_ident(table_name)}")

        # Write table using explicit SQLite types via pandas to_sql
        col_dtype_map: dict[str, str] = {}
        for col_info in schema:
            t = col_info["sql_type"]
            col_dtype_map[col_info["name"]] = "REAL" if t == "REAL" else ("INTEGER" if t == "INTEGER" else "TEXT")

        clean_df.to_sql(
            name=table_name,
            con=conn,
            if_exists="replace",
            index=False,
            dtype=col_dtype_map,
        )

        # Create helpful indexes on date + top 2 dimensions for snappy cross-filtering
        index_cols = list(dict.fromkeys(
            (roles["date_columns"][:1] + roles["dimension_columns"][:2])
        ))
        for ic in index_cols:
            idx_name = sanitize_identifier(f"idx_{table_name}_{ic}")[:60]
            try:
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS {quote_ident(idx_name)} "
                    f"ON {quote_ident(table_name)} ({quote_ident(ic)})"
                )
            except Exception:
                pass

        created_at = utc_now_iso()
        conn.execute(
            """
            INSERT OR REPLACE INTO _i360_datasets
            (id, name, table_name, source_filename, row_count, column_count, quality_score,
             schema_json, roles_json, parent_dataset_id, is_sample, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                name,
                table_name,
                source_filename,
                int(len(clean_df)),
                int(len(clean_df.columns)),
                float(round(quality_score, 1)),
                json.dumps(schema),
                json.dumps(roles),
                parent_dataset_id,
                1 if is_sample else 0,
                description,
                created_at,
            ),
        )

    return {
        "id": dataset_id,
        "name": name,
        "table_name": table_name,
        "source_filename": source_filename,
        "row_count": int(len(clean_df)),
        "column_count": int(len(clean_df.columns)),
        "quality_score": float(round(quality_score, 1)),
        "schema": schema,
        "roles": roles,
        "parent_dataset_id": parent_dataset_id,
        "is_sample": is_sample,
        "description": description,
        "created_at": created_at,
    }


def load_dataset_df(dataset_meta: dict[str, Any]) -> pd.DataFrame:
    """Read an entire dataset table from SQLite into a Pandas DataFrame."""
    table_name = dataset_meta["table_name"]
    with get_conn() as conn:
        df = pd.read_sql_query(f"SELECT * FROM {quote_ident(table_name)}", conn)
    # Restore numeric/text columns gracefully
    schema_map = {c["name"]: c for c in dataset_meta.get("schema", [])}
    for col in df.columns:
        info = schema_map.get(col)
        if info and info["sql_type"] in ("INTEGER", "REAL") and not is_numeric_series(df[col]):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df
