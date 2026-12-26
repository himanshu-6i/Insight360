"""Schema-aware Natural-Language-to-SQL Engine (offline semantic + optional Gemini LLM)."""
from __future__ import annotations

import re
from typing import Any

from app.core.config import settings
from app.db.database import get_readonly_conn, quote_ident
from app.services.sql_engine import execute_readonly_sql, validate_readonly_sql


SYNONYMS: dict[str, list[str]] = {
    "revenue": ["revenue", "sales", "turnover", "income", "billing", "gross sales", "topline", "top line"],
    "profit": ["profit", "earnings", "margin dollars", "net income", "net", "bottom line"],
    "profit_margin_pct": ["margin", "profit margin", "margin %", "margin pct", "profitability"],
    "cost": ["cost", "expense", "cogs", "spend", "expenditure"],
    "discount_pct": ["discount", "markdown", "rebate", "discount %"],
    "quantity": ["quantity", "qty", "units", "volume", "items"],
    "satisfaction_score": ["csat", "satisfaction", "rating", "score", "feedback"],
    "region": ["region", "geography", "geo", "area", "zone", "territory", "market"],
    "country": ["country", "nation"],
    "segment": ["segment", "tier", "cohort", "customer type", "sector"],
    "channel": ["channel", "source", "go to market", "gtm"],
    "category": ["category", "business unit", "unit", "department", "line of business", "lob", "vertical"],
    "product": ["product", "sku", "solution", "offering", "service", "item"],
    "customer_name": ["customer", "client", "account", "company", "buyer"],
    "sales_rep": ["rep", "sales rep", "representative", "owner", "seller", "executive", "employee"],
    "order_id": ["order", "orders", "transaction", "transactions", "deal", "deals", "invoice"],
    "order_date": ["date", "month", "quarter", "year", "time", "period", "trend"],
}


def _fetch_distinct_values(table_name: str, dim_cols: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    with get_readonly_conn() as conn:
        for col in dim_cols[:8]:
            try:
                rows = conn.execute(
                    f"SELECT DISTINCT {quote_ident(col)} AS v FROM {quote_ident(table_name)} "
                    f"WHERE {quote_ident(col)} IS NOT NULL LIMIT 40"
                ).fetchall()
                vals = [str(r["v"]) for r in rows if r["v"] is not None and str(r["v"]).strip()]
                if vals:
                    out[col] = vals
            except Exception:
                continue
    return out


def _match_columns(q_lower: str, schema: list[dict[str, Any]], role_filter: set[str] | None = None) -> list[str]:
    matched: list[tuple[int, str]] = []
    for col_info in schema:
        if role_filter and col_info["role"] not in role_filter:
            continue
        col = col_info["name"]
        col_spaced = col.replace("_", " ").lower()
        score = 0
        if re.search(rf"\b{re.escape(col.lower())}\b", q_lower) or re.search(rf"\b{re.escape(col_spaced)}\b", q_lower):
            score += 10
        for syn in SYNONYMS.get(col, []):
            if re.search(rf"\b{re.escape(syn)}\b", q_lower):
                score += 6 if " " in syn else 4
        if score > 0:
            matched.append((score, col))
    matched.sort(key=lambda x: (-x[0], x[1]))
    return [m[1] for m in matched]


def _extract_limit(q_lower: str) -> tuple[int | None, bool]:
    m_top = re.search(r"\b(?:top|best|highest|largest|leading)\s+(\d{1,3})\b", q_lower)
    if m_top:
        return min(int(m_top.group(1)), 200), False
    m_bot = re.search(r"\b(?:bottom|worst|lowest|smallest|least)\s+(\d{1,3})\b", q_lower)
    if m_bot:
        return min(int(m_bot.group(1)), 200), True
    return None, False


def _generate_with_gemini(question: str, dataset_meta: dict[str, Any], distinct_map: dict[str, list[str]]) -> tuple[str, str] | None:
    if not settings.has_gemini:
        return None
    try:
        from google import genai  # type: ignore

        schema_lines = [
            f"- {c['name']} ({c['sql_type']}, role={c['role']})"
            for c in dataset_meta["schema"]
        ]
        sample_vals = "\n".join(
            f"- {col}: {vals[:10]}" for col, vals in distinct_map.items()
        )
        prompt = (
            "You are a senior analytics engineer generating a single SQLite read-only SELECT or WITH query.\n"
            f"Table name: {dataset_meta['table_name']}\n"
            "Schema:\n" + "\n".join(schema_lines) + "\n\n"
            "Sample categorical values:\n" + sample_vals + "\n\n"
            "Rules:\n"
            "- Output ONLY the raw SQL query with no markdown fences or commentary.\n"
            "- Use SQLite syntax only (e.g. SUBSTR(date_col, 1, 7) for YYYY-MM, NULLIF for division).\n"
            "- Single SELECT or WITH statement. Never modify data.\n"
            f"User question: {question}"
        )
        client = genai.Client(api_key=settings.gemini_api_key)
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
        )
        text = (resp.text or "").strip()
        text = re.sub(r"^```(?:sql)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
        validated = validate_readonly_sql(text)
        return validated, f"Generated by Gemini ({settings.gemini_model}) and verified by Insight360 read-only SQL guardrails."
    except Exception:
        return None


def _build_semantic_sql(
    question: str,
    dataset_meta: dict[str, Any],
    distinct_map: dict[str, list[str]],
) -> tuple[str, str, dict[str, Any]]:
    q = question.strip()
    q_lower = q.lower()
    table = quote_ident(dataset_meta["table_name"])
    schema = dataset_meta["schema"]
    cols_set = {c["name"] for c in schema}
    roles = dataset_meta["roles"]

    date_col = roles.get("default_date")
    default_m1 = roles.get("default_primary_measure")
    default_d1 = roles.get("default_primary_dimension")

    # Special case: missing/null audit query
    if any(k in q_lower for k in ("null", "missing value", "empty value", "blank")):
        exprs = [
            f"SUM(CASE WHEN {quote_ident(c['name'])} IS NULL THEN 1 ELSE 0 END) AS {quote_ident(c['name'] + '_nulls')}"
            for c in schema[:14]
        ]
        sql = f"SELECT COUNT(*) AS total_rows,\n       " + ",\n       ".join(exprs) + f"\nFROM {table}"
        return sql, "Counts total rows and NULL values across dataset columns.", {"intent": "data_quality_audit"}

    # Detect matched dimensions and measures
    matched_measures = _match_columns(q_lower, schema, {"measure"})
    matched_dims = _match_columns(q_lower, schema, {"dimension", "text"})

    # Keep revenue/profit smart defaults if user asks e.g. "average order value"
    is_aov = "average order value" in q_lower or "aov" in q_lower
    is_growth = any(k in q_lower for k in ("growth", "mom", "month over month", "yoy", "year over year", "change"))
    is_monthly = any(k in q_lower for k in ("monthly", "by month", "per month", "each month", "month wise"))
    is_quarterly = any(k in q_lower for k in ("quarterly", "by quarter", "per quarter", "quarter"))
    is_yearly = any(k in q_lower for k in ("yearly", "annual", "by year", "per year"))
    is_trend = is_monthly or is_quarterly or is_yearly or ("trend" in q_lower and bool(date_col)) or ("over time" in q_lower and bool(date_col))

    # Determine aggregation function
    agg_fn = "SUM"
    if any(k in q_lower for k in ("average", "avg", "mean")) or is_aov:
        agg_fn = "AVG"
    elif any(k in q_lower for k in ("count", "how many", "number of")) and not matched_measures:
        agg_fn = "COUNT"
    elif any(k in q_lower for k in ("maximum", "max ", "highest single")):
        agg_fn = "MAX"
    elif any(k in q_lower for k in ("minimum", "min ", "lowest single")):
        agg_fn = "MIN"

    primary_measure = matched_measures[0] if matched_measures else default_m1
    secondary_measures = matched_measures[1:3]

    # Auto-add profit & margin if user mentions margin/profitability
    if "margin" in q_lower and "profit_margin_pct" in cols_set and "profit_margin_pct" not in matched_measures:
        secondary_measures.append("profit_margin_pct")

    # Detect WHERE filters from distinct dimension values mentioned in prompt
    where_clauses: list[str] = []
    detected_filters: list[str] = []

    for dim_col, vals in distinct_map.items():
        # Match longest values first to avoid partial collisions
        for v in sorted(vals, key=len, reverse=True):
            if len(v) < 3:
                continue
            if re.search(rf"(?<![a-z0-9]){re.escape(v.lower())}(?![a-z0-9])", q_lower):
                safe_v = v.replace("'", "''")
                where_clauses.append(f"{quote_ident(dim_col)} = '{safe_v}'")
                detected_filters.append(f"{dim_col} = '{v}'")
                # Don't group by a column already filtered to one exact value unless explicitly requested
                if dim_col in matched_dims and f"by {dim_col}" not in q_lower and len(matched_dims) > 1:
                    matched_dims.remove(dim_col)
                break

    # Detect year filters (e.g., "in 2025")
    if date_col:
        years = sorted(set(re.findall(r"\b(20\d{2})\b", q_lower)))
        if years:
            if len(years) == 1:
                where_clauses.append(f"SUBSTR({quote_ident(date_col)}, 1, 4) = '{years[0]}'")
                detected_filters.append(f"year = {years[0]}")
            else:
                quoted_years = ", ".join(f"'{y}'" for y in years)
                where_clauses.append(f"SUBSTR({quote_ident(date_col)}, 1, 4) IN ({quoted_years})")
                detected_filters.append(f"year IN ({', '.join(years)})")

        # Relative "last N months"
        m_last = re.search(r"\blast\s+(\d{1,2})\s+months?\b", q_lower)
        if m_last and not years:
            months_n = int(m_last.group(1))
            where_clauses.append(
                f"{quote_ident(date_col)} >= DATE((SELECT MAX({quote_ident(date_col)}) FROM {table}), '-{months_n} months')"
            )
            detected_filters.append(f"last {months_n} months")

    # Numeric comparison predicates: e.g., "discount greater than 25%", "revenue above 50000"
    num_patterns = [
        (r"\b(discount|revenue|profit|cost|quantity|margin|price|score|rating|satisfaction)\s*(?:pct|percent|%)?\s*(?:is\s+)?(?:greater than|above|over|more than|exceeds|>)\s*\$?(-?\d+(?:\.\d+)?)\s*%?", ">"),
        (r"\b(discount|revenue|profit|cost|quantity|margin|price|score|rating|satisfaction)\s*(?:pct|percent|%)?\s*(?:is\s+)?(?:less than|below|under|fewer than|<)\s*\$?(-?\d+(?:\.\d+)?)\s*%?", "<"),
        (r"\b(discount|revenue|profit|cost|quantity|margin|price|score|rating|satisfaction)\s*(?:pct|percent|%)?\s*(?:>=|at least)\s*\$?(-?\d+(?:\.\d+)?)\s*%?", ">="),
        (r"\b(discount|revenue|profit|cost|quantity|margin|price|score|rating|satisfaction)\s*(?:pct|percent|%)?\s*(?:<=|at most)\s*\$?(-?\d+(?:\.\d+)?)\s*%?", "<="),
    ]
    keyword_col_map = {
        "discount": "discount_pct" if "discount_pct" in cols_set else primary_measure,
        "revenue": "revenue" if "revenue" in cols_set else primary_measure,
        "profit": "profit" if "profit" in cols_set else primary_measure,
        "cost": "cost" if "cost" in cols_set else primary_measure,
        "quantity": "quantity" if "quantity" in cols_set else primary_measure,
        "margin": "profit_margin_pct" if "profit_margin_pct" in cols_set else primary_measure,
        "price": "unit_price" if "unit_price" in cols_set else primary_measure,
        "score": "satisfaction_score" if "satisfaction_score" in cols_set else primary_measure,
        "rating": "satisfaction_score" if "satisfaction_score" in cols_set else primary_measure,
        "satisfaction": "satisfaction_score" if "satisfaction_score" in cols_set else primary_measure,
    }
    row_level_intent = False
    for pat, op in num_patterns:
        for m in re.finditer(pat, q_lower):
            kw, num_val = m.group(1), m.group(2)
            target_c = keyword_col_map.get(kw)
            if target_c and target_c in cols_set:
                where_clauses.append(f"{quote_ident(target_c)} {op} {num_val}")
                detected_filters.append(f"{target_c} {op} {num_val}")
                row_level_intent = True

    if any(k in q_lower for k in ("negative profit", "loss-making", "loss making", "losing money", "unprofitable")):
        if "profit" in cols_set:
            where_clauses.append(f"{quote_ident('profit')} < 0")
            detected_filters.append("profit < 0")
            row_level_intent = True

    where_sql = ("\nWHERE " + "\n  AND ".join(where_clauses)) if where_clauses else ""
    limit_n, asc_order = _extract_limit(q_lower)
    order_dir = "ASC" if asc_order or any(k in q_lower for k in ("lowest", "worst", "smallest", "ascending")) else "DESC"

    # Case 1: Time-series trend + optional MoM growth window function
    if is_trend and date_col and primary_measure:
        if is_yearly:
            period_expr = f"SUBSTR({quote_ident(date_col)}, 1, 4)"
            period_alias = "year"
        elif is_quarterly:
            period_expr = (
                f"SUBSTR({quote_ident(date_col)}, 1, 4) || '-Q' || "
                f"((CAST(SUBSTR({quote_ident(date_col)}, 6, 2) AS INTEGER) - 1) / 3 + 1)"
            )
            period_alias = "quarter"
        else:
            period_expr = f"SUBSTR({quote_ident(date_col)}, 1, 7)"
            period_alias = "month"

        extra_dim = matched_dims[0] if (matched_dims and "by " in q_lower and len(matched_dims) >= 1 and ("region" in q_lower or "category" in q_lower or "segment" in q_lower)) else None
        if extra_dim:
            sql = (
                f"SELECT\n"
                f"    {period_expr} AS {period_alias},\n"
                f"    {quote_ident(extra_dim)},\n"
                f"    COUNT(*) AS record_count,\n"
                f"    ROUND({agg_fn}({quote_ident(primary_measure)}), 2) AS {agg_fn.lower()}_{primary_measure}\n"
                f"FROM {table}{where_sql}\n"
                f"GROUP BY 1, 2\n"
                f"ORDER BY 1 ASC, 4 DESC\n"
                f"LIMIT {limit_n or 120}"
            )
            explanation = f"Calculates {period_alias}ly {agg_fn.lower()} of {primary_measure} broken down by {extra_dim}."
            return sql, explanation, {"intent": "trend_segmented", "filters": detected_filters}

        if is_growth:
            sql = (
                f"WITH series AS (\n"
                f"    SELECT\n"
                f"        {period_expr} AS {period_alias},\n"
                f"        ROUND(SUM({quote_ident(primary_measure)}), 2) AS total_{primary_measure},\n"
                f"        COUNT(*) AS record_count\n"
                f"    FROM {table}{where_sql}\n"
                f"    GROUP BY 1\n"
                f")\n"
                f"SELECT\n"
                f"    {period_alias},\n"
                f"    total_{primary_measure},\n"
                f"    record_count,\n"
                f"    ROUND((total_{primary_measure} - LAG(total_{primary_measure}) OVER (ORDER BY {period_alias})) * 100.0 /\n"
                f"          NULLIF(LAG(total_{primary_measure}) OVER (ORDER BY {period_alias}), 0), 2) AS growth_pct\n"
                f"FROM series\n"
                f"ORDER BY {period_alias} ASC"
            )
            explanation = f"Computes {period_alias}ly {primary_measure} and period-over-period growth % using LAG()."
            return sql, explanation, {"intent": "growth_window", "filters": detected_filters}

        sql = (
            f"SELECT\n"
            f"    {period_expr} AS {period_alias},\n"
            f"    COUNT(*) AS record_count,\n"
            f"    ROUND({agg_fn}({quote_ident(primary_measure)}), 2) AS {agg_fn.lower()}_{primary_measure}\n"
            f"FROM {table}{where_sql}\n"
            f"GROUP BY 1\n"
            f"ORDER BY 1 ASC"
        )
        explanation = f"Aggregates {agg_fn.lower()} {primary_measure} by {period_alias}."
        return sql, explanation, {"intent": "time_trend", "filters": detected_filters}

    # Case 2: Row-level filter inquiry ("which orders have discount > 25% and negative profit?")
    if row_level_intent and not any(k in q_lower for k in ("by region", "by category", "by segment", "by product", "by customer", "group by")):
        preferred_cols = [c for c in ("order_id", "order_date", "region", "category", "product", "customer_name", "discount_pct", "revenue", "profit", "profit_margin_pct") if c in cols_set]
        sel_cols = ", ".join(quote_ident(c) for c in preferred_cols) if preferred_cols else "*"
        sort_col = "profit" if "profit" in cols_set and "negative" in q_lower else (primary_measure or "")
        order_sql = f"\nORDER BY {quote_ident(sort_col)} {'ASC' if 'negative' in q_lower else order_dir}" if sort_col else ""
        sql = f"SELECT {sel_cols}\nFROM {table}{where_sql}{order_sql}\nLIMIT {limit_n or 50}"
        explanation = f"Retrieves matching records filtered by {', '.join(detected_filters) or 'criteria'}."
        return sql, explanation, {"intent": "filtered_records", "filters": detected_filters}

    # Case 3: Grouped aggregation ("top 5 products by total revenue and profit margin")
    group_dims = matched_dims[:2] if matched_dims else ([default_d1] if default_d1 and any(k in q_lower for k in ("by ", "compare", "breakdown", "top", "bottom", "rank", "best", "worst")) else [])

    if group_dims:
        dim_select = ",\n    ".join(quote_ident(d) for d in group_dims)
        group_by = ", ".join(str(i + 1) for i in range(len(group_dims)))
        metric_selects: list[str] = ["COUNT(*) AS record_count"]

        sort_alias = "record_count"
        if primary_measure:
            m_alias = f"{agg_fn.lower()}_{primary_measure}"
            metric_selects.append(f"ROUND({agg_fn}({quote_ident(primary_measure)}), 2) AS {m_alias}")
            sort_alias = m_alias

        for sm in secondary_measures:
            if sm == primary_measure:
                continue
            sm_fn = "AVG" if ("pct" in sm or "score" in sm or "rate" in sm) else agg_fn
            metric_selects.append(f"ROUND({sm_fn}({quote_ident(sm)}), 2) AS {sm_fn.lower()}_{sm}")

        # Add weighted margin % automatically when grouping revenue & profit
        if primary_measure == "revenue" and "profit" in cols_set and "profit_margin_pct" not in secondary_measures:
            metric_selects.append("ROUND(SUM(profit) * 100.0 / NULLIF(SUM(revenue), 0), 2) AS weighted_margin_pct")

        limit_sql = f"\nLIMIT {limit_n or 25}"
        sql = (
            f"SELECT\n    {dim_select},\n    "
            + ",\n    ".join(metric_selects)
            + f"\nFROM {table}{where_sql}\nGROUP BY {group_by}\nORDER BY {sort_alias} {order_dir}{limit_sql}"
        )
        explanation = f"Groups records by {', '.join(group_dims)} and calculates {agg_fn.lower()} of {primary_measure or 'records'} ordered {order_dir}."
        return sql, explanation, {"intent": "grouped_aggregation", "filters": detected_filters}

    # Case 4: Single KPI summary
    if primary_measure:
        sql = (
            f"SELECT\n"
            f"    COUNT(*) AS record_count,\n"
            f"    ROUND(SUM({quote_ident(primary_measure)}), 2) AS total_{primary_measure},\n"
            f"    ROUND(AVG({quote_ident(primary_measure)}), 2) AS avg_{primary_measure},\n"
            f"    ROUND(MIN({quote_ident(primary_measure)}), 2) AS min_{primary_measure},\n"
            f"    ROUND(MAX({quote_ident(primary_measure)}), 2) AS max_{primary_measure}\n"
            f"FROM {table}{where_sql}"
        )
        explanation = f"Computes executive summary statistics (total, average, min, max) for {primary_measure}."
        return sql, explanation, {"intent": "kpi_summary", "filters": detected_filters}

    sql = f"SELECT * FROM {table}{where_sql} LIMIT {limit_n or 25}"
    return sql, "Returns a preview sample of records.", {"intent": "preview", "filters": detected_filters}


def translate_and_run_nl2sql(
    question: str,
    dataset_meta: dict[str, Any],
    execute: bool = True,
    use_llm: bool = True,
) -> dict[str, Any]:
    dim_cols = dataset_meta["roles"].get("dimension_columns", [])
    distinct_map = _fetch_distinct_values(dataset_meta["table_name"], dim_cols)

    engine = "Semantic Schema Engine"
    explanation = ""
    meta_info: dict[str, Any] = {}
    sql_text = ""

    if use_llm and settings.has_gemini:
        gem_res = _generate_with_gemini(question, dataset_meta, distinct_map)
        if gem_res is not None:
            sql_text, explanation = gem_res
            engine = f"Gemini ({settings.gemini_model}) + Guardrails"
            meta_info = {"intent": "llm_sql", "filters": []}

    if not sql_text:
        sql_text, explanation, meta_info = _build_semantic_sql(question, dataset_meta, distinct_map)
        sql_text = validate_readonly_sql(sql_text)

    response: dict[str, Any] = {
        "question": question,
        "dataset_id": dataset_meta["id"],
        "table_name": dataset_meta["table_name"],
        "engine": engine,
        "sql": sql_text,
        "explanation": explanation,
        "metadata": meta_info,
        "result": None,
        "suggestions": get_suggested_questions(dataset_meta),
    }

    if execute:
        response["result"] = execute_readonly_sql(
            sql_text,
            dataset_id=dataset_meta["id"],
            limit=500,
            source="nl2sql",
            prompt=question,
            record_history=True,
        )

    return response


def get_suggested_questions(dataset_meta: dict[str, Any]) -> list[str]:
    cols = {c["name"] for c in dataset_meta["schema"]}
    roles = dataset_meta["roles"]
    m1 = roles.get("default_primary_measure") or "value"
    d1 = roles.get("default_primary_dimension") or "category"

    if {"revenue", "profit", "region", "product", "discount_pct", "segment", "order_date"}.issubset(cols):
        return [
            "Show top 5 products by total revenue and profit margin",
            "Monthly revenue growth rate using trend comparison",
            "Which orders have discount greater than 35% and negative profit?",
            "Average order value by customer segment ordered descending",
            "Compare total revenue by region and category in 2025",
            "Top 8 customers contributing the highest revenue",
            "Total revenue by region for the last 6 months",
            "Check missing null values across columns",
        ]
    return [
        f"Show top 5 {d1} by total {m1}",
        f"Average {m1} by {d1} ordered descending",
        f"Total {m1} summary statistics",
        "Check missing null values across columns",
    ]
