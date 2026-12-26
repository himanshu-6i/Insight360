"""Realistic enterprise FY2024-FY2026 datasets (clean + messy demo) and sample files."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import numpy as np
import pandas as pd


REGIONS = [
    ("North America", 0.36, ["United States", "Canada"]),
    ("Europe", 0.27, ["United Kingdom", "Germany", "France", "Netherlands"]),
    ("Asia-Pacific", 0.24, ["India", "Singapore", "Australia", "Japan"]),
    ("Latin America", 0.13, ["Brazil", "Mexico"]),
]

CATEGORIES = [
    ("Cloud Platform", [
        ("InsightCloud Core", 4200, 0.34),
        ("DataLake Enterprise", 6800, 0.31),
        ("EdgeSync Gateway", 2900, 0.38),
    ]),
    ("AI & Analytics", [
        ("PredictIQ Suite", 8500, 0.42),
        ("GenAI Copilot Pro", 9800, 0.45),
        ("RiskShield ML", 7400, 0.39),
    ]),
    ("Advisory Services", [
        ("ERP Transformation", 14500, 0.27),
        ("Data Governance Audit", 9200, 0.30),
        ("BI Modernization", 11200, 0.29),
    ]),
    ("Cyber & Identity", [
        ("ZeroTrust Access", 5600, 0.36),
        ("SOC Sentinel", 7900, 0.33),
        ("Compliance Vault", 4900, 0.37),
    ]),
]

SEGMENTS = [
    ("Enterprise", 0.44, 1.45),
    ("Mid-Market", 0.34, 0.92),
    ("Public Sector", 0.22, 1.15),
]

CHANNELS = ["Direct Sales", "Partner Alliance", "Digital Marketplace"]
SALES_REPS = [
    "Aarav Mehta", "Elena Vance", "Marcus Chen", "Priya Nair",
    "Daniel Brooks", "Sofia Morales", "Liam O'Connor", "Hana Sato",
    "Rohan Kapoor", "Claire Dubois", "Noah Alvarez", "Maya Patel",
]
CUSTOMERS = [
    "Meridian Financial", "Vertex Health", "Apex Manufacturing", "Helios Energy",
    "Nordic Telecom", "Pacific Logistics", "Titan Retail Group", "Aegis Insurance",
    "Crestwood Bio", "Stratos Aviation", "Vanguard Foods", "Beacon Infrastructure",
    "Kestrel Media", "Solstice Utilities", "Harbor Bank", "Orion Semiconductors",
    "Evergreen Pharma", "Metro Transit Auth", "Cascade Mining", "Summit Capital",
    "Redwood Systems", "Polaris Defense", "Silverline Rail", "Atlas Holdings",
]


def generate_enterprise_sales_df(seed: int = 42, n_rows: int = 2400) -> pd.DataFrame:
    """Create a rich, realistic multi-year enterprise B2B dataset with trends, seasonality, and true anomalies."""
    rng = np.random.default_rng(seed)
    start = date(2024, 1, 1)
    end = date(2026, 11, 30)
    total_days = (end - start).days

    region_names = [r[0] for r in REGIONS]
    region_probs = [r[1] for r in REGIONS]
    cat_names = [c[0] for c in CATEGORIES]
    cat_probs = [0.30, 0.27, 0.24, 0.19]
    seg_names = [s[0] for s in SEGMENTS]
    seg_probs = [s[1] for s in SEGMENTS]
    seg_mult_map = {s[0]: s[2] for s in SEGMENTS}
    region_country_map = {r[0]: r[2] for r in REGIONS}
    cat_products_map = {c[0]: c[1] for c in CATEGORIES}

    # Generate weighted dates skewed gently upward over time to simulate organic YoY growth
    raw_u = rng.random(n_rows)
    day_offsets = np.clip((raw_u ** 0.86) * total_days, 0, total_days).astype(int)
    day_offsets.sort()

    records = []
    for idx, offset in enumerate(day_offsets, start=1):
        order_date = start + timedelta(days=int(offset))
        month = order_date.month
        year_idx = order_date.year - 2024

        # Q4 enterprise budget flush & Q1 softening seasonality
        seasonal = {
            1: 0.82, 2: 0.86, 3: 1.04, 4: 0.94, 5: 0.98, 6: 1.11,
            7: 0.93, 8: 0.90, 9: 1.08, 10: 1.06, 11: 1.18, 12: 1.30,
        }[month]
        growth = 1.0 + 0.16 * year_idx + 0.01 * (month / 12.0)

        region = str(rng.choice(region_names, p=region_probs))
        country = str(rng.choice(region_country_map[region]))
        category = str(rng.choice(cat_names, p=cat_probs))
        # AI & Analytics accelerating faster in FY2025-FY2026
        cat_growth = growth * (1.14 ** year_idx if category == "AI & Analytics" else 1.0)
        prod_list = cat_products_map[category]
        prod_name, base_price, target_margin = prod_list[int(rng.integers(0, len(prod_list)))]

        segment = str(rng.choice(seg_names, p=seg_probs))
        channel = str(rng.choice(CHANNELS, p=[0.52, 0.30, 0.18]))
        rep = str(rng.choice(SALES_REPS))
        customer = str(rng.choice(CUSTOMERS))

        qty = int(np.clip(rng.poisson(3.2 * seg_mult_map[segment]), 1, 18))
        unit_price = round(base_price * seasonal * cat_growth * float(rng.normal(1.0, 0.07)), 2)

        discount = float(np.clip(rng.beta(2.0, 14.0), 0.0, 0.32))
        if segment == "Public Sector":
            discount = float(np.clip(discount + 0.03, 0.0, 0.30))

        gross = unit_price * qty
        revenue = round(gross * (1.0 - discount), 2)
        cogs_ratio = float(np.clip((1.0 - target_margin) + rng.normal(0, 0.035), 0.35, 0.85))
        cost = round(gross * cogs_ratio, 2)
        profit = round(revenue - cost, 2)
        margin_pct = round((profit / revenue) * 100.0, 2) if revenue else 0.0
        csat = round(float(np.clip(rng.normal(4.35 - discount * 0.6, 0.42), 1.8, 5.0)), 1)

        records.append({
            "order_id": f"ORD-{order_date.year}-{idx:05d}",
            "order_date": order_date.isoformat(),
            "region": region,
            "country": country,
            "segment": segment,
            "channel": channel,
            "category": category,
            "product": prod_name,
            "customer_name": customer,
            "sales_rep": rep,
            "quantity": qty,
            "unit_price": unit_price,
            "discount_pct": round(discount * 100.0, 2),
            "revenue": revenue,
            "cost": cost,
            "profit": profit,
            "profit_margin_pct": margin_pct,
            "satisfaction_score": csat,
        })

    df = pd.DataFrame(records)

    # Inject realistic business anomalies (~1.8% of records) for compelling anomaly detection demos
    anom_indices = rng.choice(len(df), size=34, replace=False)
    for k, i in enumerate(anom_indices):
        kind = k % 3
        if kind == 0:
            # Excessive unauthorized discount wiping out profit margin
            disc = round(float(rng.uniform(42.0, 58.0)), 2)
            gross = df.at[i, "unit_price"] * df.at[i, "quantity"]
            rev = round(gross * (1 - disc / 100.0), 2)
            prof = round(rev - df.at[i, "cost"], 2)
            df.at[i, "discount_pct"] = disc
            df.at[i, "revenue"] = rev
            df.at[i, "profit"] = prof
            df.at[i, "profit_margin_pct"] = round((prof / max(rev, 1.0)) * 100.0, 2)
            df.at[i, "satisfaction_score"] = round(float(rng.uniform(2.0, 3.1)), 1)
        elif kind == 1:
            # Mega enterprise deal revenue spike
            qty = int(rng.integers(32, 58))
            gross = df.at[i, "unit_price"] * qty
            disc = df.at[i, "discount_pct"]
            rev = round(gross * (1 - disc / 100.0), 2)
            cost = round(gross * 0.58, 2)
            prof = round(rev - cost, 2)
            df.at[i, "quantity"] = qty
            df.at[i, "revenue"] = rev
            df.at[i, "cost"] = cost
            df.at[i, "profit"] = prof
            df.at[i, "profit_margin_pct"] = round((prof / max(rev, 1.0)) * 100.0, 2)
        else:
            # Cost overrun (delivery escalation on advisory / cloud deal)
            cost = round(df.at[i, "revenue"] * float(rng.uniform(1.18, 1.48)), 2)
            prof = round(df.at[i, "revenue"] - cost, 2)
            df.at[i, "cost"] = cost
            df.at[i, "profit"] = prof
            df.at[i, "profit_margin_pct"] = round((prof / max(df.at[i, "revenue"], 1.0)) * 100.0, 2)
            df.at[i, "satisfaction_score"] = round(float(rng.uniform(1.9, 2.9)), 1)

    return df


def generate_messy_sample_df(base_df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Create a deliberately messy enterprise extract to showcase Automated Data Cleaning."""
    if base_df is None:
        base_df = generate_enterprise_sales_df(seed=99, n_rows=320)
    rng = np.random.default_rng(123)
    df = base_df.sample(n=min(300, len(base_df)), random_state=123).reset_index(drop=True).copy()

    # Select subset of columns typical of a raw ERP export
    df = df[
        [
            "order_id", "order_date", "region", "segment", "category",
            "product", "customer_name", "quantity", "discount_pct", "revenue", "cost", "profit",
        ]
    ].copy()

    # 1. Convert revenue/cost/discount to messy formatted strings on object dtype
    df["revenue"] = df["revenue"].apply(lambda v: f"${v:,.2f}")
    df["cost"] = df["cost"].apply(lambda v: f"${v:,.2f}")
    df["discount_pct"] = df["discount_pct"].apply(lambda v: f"{v:.1f}%")

    # 2. Introduce inconsistent casing & leading/trailing whitespace
    for idx in rng.choice(len(df), size=48, replace=False):
        r = str(df.at[idx, "region"])
        df.at[idx, "region"] = f"  {r.upper()} " if idx % 2 == 0 else f" {r.lower()}  "
    for idx in rng.choice(len(df), size=36, replace=False):
        c = str(df.at[idx, "category"])
        df.at[idx, "category"] = f" {c.lower()}" if idx % 2 == 0 else f"{c.upper()}  "

    # 3. Introduce missing values
    for idx in rng.choice(len(df), size=22, replace=False):
        df.at[idx, "revenue"] = None
    for idx in rng.choice(len(df), size=18, replace=False):
        df.at[idx, "segment"] = None
    for idx in rng.choice(len(df), size=15, replace=False):
        df.at[idx, "quantity"] = np.nan

    # 4. Mixed date formats
    for idx in rng.choice(len(df), size=40, replace=False):
        iso = str(df.at[idx, "order_date"])
        y, m, d = iso.split("-")
        df.at[idx, "order_date"] = f"{m}/{d}/{y}" if idx % 2 == 0 else f"{d}-{m}-{y}"

    # 5. Append duplicate rows
    dups = df.sample(n=18, random_state=7)
    df = pd.concat([df, dups], ignore_index=True)

    return df


def write_sample_files(sample_dir: Path, clean_df: pd.DataFrame, messy_df: pd.DataFrame) -> dict[str, Path]:
    """Export downloadable CSV & multi-sheet Excel sample files into sample_data/."""
    sample_dir.mkdir(parents=True, exist_ok=True)
    clean_csv = sample_dir / "enterprise_sales_fy2024_2026.csv"
    clean_xlsx = sample_dir / "enterprise_sales_workbook.xlsx"
    messy_csv = sample_dir / "raw_erp_sales_dirty_sample.csv"

    clean_df.to_csv(clean_csv, index=False)
    messy_df.to_csv(messy_csv, index=False)

    # Multi-sheet Excel workbook to showcase sheet selection on upload
    summary = (
        clean_df.groupby(["region", "category"], as_index=False)
        .agg(total_revenue=("revenue", "sum"), total_profit=("profit", "sum"), orders=("order_id", "count"))
        .round(2)
    )
    with pd.ExcelWriter(clean_xlsx, engine="openpyxl") as writer:
        clean_df.to_excel(writer, sheet_name="Sales_Transactions", index=False)
        summary.to_excel(writer, sheet_name="Regional_Summary", index=False)

    return {
        "enterprise_sales_csv": clean_csv,
        "enterprise_sales_xlsx": clean_xlsx,
        "messy_erp_csv": messy_csv,
    }
