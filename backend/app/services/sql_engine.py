"""Strict read-only SQL Analytics Engine with guardrails, templates, and history."""
from __future__ import annotations

import re
import time
from typing import Any

from app.db.database import get_conn, get_readonly_conn, list_datasets, quote_ident, utc_now_iso
from app.services.ingestion import safe_json_value


FORBIDDEN_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "REPLACE",
    "TRUNCATE", "ATTACH", "DETACH", "VACUUM", "REINDEX", "PRAGMA",
    "ANALYZE", "GRANT", "REVOKE", "BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT",
    "LOAD_EXTENSION",
}


def strip_sql_comments_and_strings(sql: str) -> str:
    """Remove SQL comments and quoted string literals so validators inspect pure SQL structure."""
    pattern = re.compile(
        r"--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`(?:``|[^`])*`",
        re.MULTILINE,
    )
    def _repl(match: re.Match[str]) -> str:
        text = match.group(0)
        if text.startswith("'") or text.startswith('"') or text.startswith("`"):
            return " '' " if text.startswith("'") else " IDENT "
        return " "
    return pattern.sub(_repl, sql)


def validate_readonly_sql(sql: str) -> str:
    """Validate SQL is strictly a single read-only SELECT or WITH CTE query."""
    raw = (sql or "").strip()
    if not raw:
        raise ValueError("SQL query cannot be empty.")

    stripped = strip_sql_comments_and_strings(raw).strip()
    # Allow a single optional trailing semicolon
    if stripped.endswith(";"):
        stripped = stripped[:-1].strip()
    if ";" in stripped:
        raise ValueError("Only a single read-only SQL statement is permitted.")

    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", stripped)
    if not tokens:
        raise ValueError("SQL query does not contain a valid statement.")

    first = tokens[0].upper()
    if first not in ("SELECT", "WITH"):
        raise ValueError(f"Only SELECT / WITH read-only queries are allowed (got '{first}').")

    for tok in tokens:
        up = tok.upper()
        if up in FORBIDDEN_KEYWORDS:
            raise ValueError(f"Forbidden SQL keyword detected: '{up}'. Insight360 SQL Studio is strictly read-only.")
        if up.startswith("_I360_"):
            raise ValueError("Access to internal platform metadata tables is restricted.")

    # Return cleaned single statement without trailing semicolon
    cleaned_raw = raw.rstrip()
    if cleaned_raw.endswith(";"):
        cleaned_raw = cleaned_raw[:-1].rstrip()
    return cleaned_raw


def execute_readonly_sql(
    sql: str,
    dataset_id: str | None = None,
    limit: int = 500,
    source: str = "sql_studio",
    prompt: str | None = None,
    record_history: bool = True,
) -> dict[str, Any]:
    """Run validated read-only SQL with row limit and timeout guard."""
    validated_sql = validate_readonly_sql(sql)

    t0 = time.perf_counter()
    deadline = time.monotonic() + 5.0

    def _timeout_handler() -> int:
        return 1 if time.monotonic() > deadline else 0

    with get_readonly_conn() as conn:
        conn.set_progress_handler(_timeout_handler, 50000)
        cursor = conn.execute(validated_sql)
        col_names = [desc[0] for desc in (cursor.description or [])]
        fetched = cursor.fetchmany(limit + 1)
        truncated = len(fetched) > limit
        rows = fetched[:limit]

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    records = [{col: safe_json_value(row[idx]) for idx, col in enumerate(col_names)} for row in rows]

    # Suggest best chart type from returned result shape
    chart_hint = _infer_chart_hint(col_names, records)

    if record_history:
        try:
            with get_conn() as conn:
                conn.execute(
                    """
                    INSERT INTO _i360_query_history
                    (dataset_id, source, prompt, sql_text, row_count, execution_ms, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (dataset_id, source, prompt, validated_sql, len(records), elapsed_ms, utc_now_iso()),
                )
        except Exception:
            pass

    return {
        "sql": validated_sql,
        "columns": col_names,
        "rows": records,
        "row_count": len(records),
        "truncated": truncated,
        "execution_ms": elapsed_ms,
        "chart_hint": chart_hint,
    }


def _infer_chart_hint(columns: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not columns or not rows:
        return {"type": "table", "x": None, "y": []}
    numeric_cols = []
    cat_cols = []
    for c in columns:
        sample = [r[c] for r in rows[:30] if r[c] is not None]
        if sample and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in sample):
            numeric_cols.append(c)
        else:
            cat_cols.append(c)
    if not numeric_cols or not cat_cols or len(rows) < 2:
        return {"type": "table", "x": None, "y": []}
    x_col = cat_cols[0]
    x_lower = x_col.lower()
    is_time = any(k in x_lower for k in ("month", "date", "quarter", "year", "period", "week"))
    return {
        "type": "line" if is_time else "bar",
        "x": x_col,
        "y": numeric_cols[:3],
    }


def get_schema_explorer() -> list[dict[str, Any]]:
    datasets = list_datasets()
    tables = []
    for ds in datasets:
        tables.append({
            "dataset_id": ds["id"],
            "name": ds["name"],
            "table_name": ds["table_name"],
            "row_count": ds["row_count"],
            "quality_score": ds["quality_score"],
            "columns": ds["schema"],
        })
    return tables


def get_query_history(limit: int = 30) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM _i360_query_history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def build_sql_templates(dataset_meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate schema-aware enterprise SQL templates (including CTEs & window functions)."""
    t = quote_ident(dataset_meta["table_name"])
    roles = dataset_meta["roles"]
    cols = {c["name"] for c in dataset_meta["schema"]}
    date_col = roles.get("default_date")
    m1 = roles.get("default_primary_measure")
    m2 = roles.get("default_secondary_measure")
    d1 = roles.get("default_primary_dimension")
    d2 = roles.get("default_secondary_dimension")

    templates: list[dict[str, Any]] = []

    if d1 and m1:
        extra_profit = f",\n    ROUND(SUM({quote_ident('profit')}), 2) AS total_profit,\n    ROUND(SUM({quote_ident('profit')}) * 100.0 / NULLIF(SUM({quote_ident(m1)}), 0), 2) AS margin_pct" if "profit" in cols and m1 != "profit" else ""
        templates.append({
            "id": "exec_region_summary",
            "title": "Executive Performance Summary",
            "category": "KPI Aggregation",
            "description": f"Aggregate {m1} share and profitability grouped by {d1}.",
            "sql": (
                f"SELECT\n"
                f"    {quote_ident(d1)},\n"
                f"    COUNT(*) AS record_count,\n"
                f"    ROUND(SUM({quote_ident(m1)}), 2) AS total_{m1},\n"
                f"    ROUND(AVG({quote_ident(m1)}), 2) AS avg_{m1}{extra_profit},\n"
                f"    ROUND(SUM({quote_ident(m1)}) * 100.0 / SUM(SUM({quote_ident(m1)})) OVER (), 2) AS share_pct\n"
                f"FROM {t}\n"
                f"GROUP BY {quote_ident(d1)}\n"
                f"ORDER BY total_{m1} DESC;"
            ),
        })

    if date_col and m1:
        templates.append({
            "id": "mom_growth_window",
            "title": "Monthly Trend & MoM Growth (LAG)",
            "category": "Window Functions",
            "description": f"Compute monthly {m1}, rolling 3-month average, and MoM % growth using CTE + window functions.",
            "sql": (
                f"WITH monthly AS (\n"
                f"    SELECT\n"
                f"        SUBSTR({quote_ident(date_col)}, 1, 7) AS period,\n"
                f"        ROUND(SUM({quote_ident(m1)}), 2) AS total_{m1},\n"
                f"        COUNT(*) AS orders\n"
                f"    FROM {t}\n"
                f"    WHERE {quote_ident(date_col)} IS NOT NULL\n"
                f"    GROUP BY 1\n"
                f")\n"
                f"SELECT\n"
                f"    period,\n"
                f"    total_{m1},\n"
                f"    orders,\n"
                f"    ROUND(AVG(total_{m1}) OVER (ORDER BY period ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS rolling_3m_avg,\n"
                f"    ROUND((total_{m1} - LAG(total_{m1}) OVER (ORDER BY period)) * 100.0 /\n"
                f"          NULLIF(LAG(total_{m1}) OVER (ORDER BY period), 0), 2) AS mom_growth_pct\n"
                f"FROM monthly\n"
                f"ORDER BY period;"
            ),
        })

    entity_col = "customer_name" if "customer_name" in cols else ("product" if "product" in cols else d2)
    if entity_col and m1:
        templates.append({
            "id": "pareto_abc",
            "title": "Pareto 80/20 Concentration (ABC)",
            "category": "Strategic Analytics",
            "description": f"Rank {entity_col} by cumulative {m1} contribution using running sum window functions.",
            "sql": (
                f"WITH ranked AS (\n"
                f"    SELECT\n"
                f"        {quote_ident(entity_col)},\n"
                f"        ROUND(SUM({quote_ident(m1)}), 2) AS total_{m1},\n"
                f"        COUNT(*) AS transactions\n"
                f"    FROM {t}\n"
                f"    GROUP BY {quote_ident(entity_col)}\n"
                f"),\n"
                f"cum AS (\n"
                f"    SELECT\n"
                f"        *,\n"
                f"        ROUND(SUM(total_{m1}) OVER (ORDER BY total_{m1} DESC) * 100.0 /\n"
                f"              SUM(total_{m1}) OVER (), 2) AS cumulative_pct\n"
                f"    FROM ranked\n"
                f")\n"
                f"SELECT\n"
                f"    *,\n"
                f"    CASE\n"
                f"        WHEN cumulative_pct <= 80 THEN 'A (Core)'\n"
                f"        WHEN cumulative_pct <= 95 THEN 'B (Growth)'\n"
                f"        ELSE 'C (Tail)'\n"
                f"    END AS pareto_tier\n"
                f"FROM cum\n"
                f"ORDER BY total_{m1} DESC\n"
                f"LIMIT 20;"
            ),
        })

    if "discount_pct" in cols and "profit" in cols:
        templates.append({
            "id": "margin_leakage",
            "title": "Margin Leakage & Heavy Discounts",
            "category": "Risk & Governance",
            "description": "Identify high-discount deals driving negative or eroded gross profit.",
            "sql": (
                f"SELECT\n"
                f"    order_id, order_date, region, category, product,\n"
                f"    ROUND(discount_pct, 1) AS discount_pct,\n"
                f"    ROUND(revenue, 2) AS revenue,\n"
                f"    ROUND(profit, 2) AS profit,\n"
                f"    ROUND(profit_margin_pct, 2) AS margin_pct\n"
                f"FROM {t}\n"
                f"WHERE discount_pct >= 25 OR profit < 0\n"
                f"ORDER BY profit ASC\n"
                f"LIMIT 30;"
            ),
        })
    elif m1 and m2:
        templates.append({
            "id": "top_records",
            "title": "Top 25 High-Value Records",
            "category": "Discovery",
            "description": f"Inspect top 25 records ranked by {m1}.",
            "sql": (
                f"SELECT *\n"
                f"FROM {t}\n"
                f"ORDER BY {quote_ident(m1)} DESC\n"
                f"LIMIT 25;"
            ),
        })

    if d1 and d2 and d1 != d2 and m1:
        templates.append({
            "id": "cross_tab_matrix",
            "title": f"Top Combinations: {d1} × {d2}",
            "category": "Segmentation",
            "description": f"Find highest-performing {d1} and {d2} pairs using DENSE_RANK.",
            "sql": (
                f"WITH combo AS (\n"
                f"    SELECT\n"
                f"        {quote_ident(d1)},\n"
                f"        {quote_ident(d2)},\n"
                f"        ROUND(SUM({quote_ident(m1)}), 2) AS total_{m1},\n"
                f"        COUNT(*) AS records\n"
                f"    FROM {t}\n"
                f"    GROUP BY {quote_ident(d1)}, {quote_ident(d2)}\n"
                f")\n"
                f"SELECT\n"
                f"    *,\n"
                f"    DENSE_RANK() OVER (PARTITION BY {quote_ident(d1)} ORDER BY total_{m1} DESC) AS rank_in_{d1}\n"
                f"FROM combo\n"
                f"ORDER BY {quote_ident(d1)}, rank_in_{d1}\n"
                f"LIMIT 40;"
            ),
        })

    return templates
