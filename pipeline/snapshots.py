"""Month-end snapshots of Studio North customer economics.

For every month M from January 2024 to December 2025 the pipeline rebuilds the
lab's canonical SQL tables using only records available by the end of M
(``data_as_of`` = first instant of M+1, exclusive), then refits the lab's
baseline model (hierarchical shifted-Beta-Geometric retention + Gamma revenue,
NumPyro NUTS) on that history alone. Nothing dated after the cutoff is read.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
VIEWS_SQL = (Path(__file__).resolve().parent / "01_views.sql").read_text(encoding="utf-8")

# Column types copied from the lab's cohort_lab/data.py (only the files we use).
SCHEMAS = {
    "people": {"person_id": "VARCHAR", "record_created_at": "TIMESTAMP", "attributes_recorded_at": "TIMESTAMP",
               "age_band": "VARCHAR", "household_type": "VARCHAR", "primary_need": "VARCHAR", "region": "VARCHAR"},
    "subscription_periods": {"period_id": "VARCHAR", "subscription_id": "VARCHAR", "person_id": "VARCHAR",
                             "period_start": "DATE", "period_end": "DATE", "renewal_due_at": "TIMESTAMP",
                             "renewal_outcome": "VARCHAR", "cancellation_effective_at": "TIMESTAMP", "plan_tier": "VARCHAR"},
    "transactions": {"transaction_id": "VARCHAR", "person_id": "VARCHAR", "period_id": "VARCHAR",
                     "occurred_at": "TIMESTAMP", "transaction_type": "VARCHAR", "related_transaction_id": "VARCHAR",
                     "order_id": "VARCHAR", "charge_type": "VARCHAR", "quantity": "INTEGER",
                     "unit_price": "DECIMAL(12,2)", "gross_amount": "DECIMAL(12,2)", "discount_amount": "DECIMAL(12,2)",
                     "refund_amount": "DECIMAL(12,2)", "variable_cost": "DECIMAL(12,2)"},
    "campaign_spend": {"campaign_id": "VARCHAR", "spend_date": "DATE", "channel": "VARCHAR", "target_need": "VARCHAR",
                       "media_spend": "DECIMAL(12,2)", "other_acquisition_spend": "DECIMAL(12,2)"},
    "acquisition_attribution": {"person_id": "VARCHAR", "first_paid_transaction_id": "VARCHAR",
                                "credited_campaign_id": "VARCHAR", "source_type": "VARCHAR",
                                "attribution_rule": "VARCHAR", "credited_at": "TIMESTAMP"},
    "channel_holdouts": {"test_id": "VARCHAR", "channel": "VARCHAR", "primary_need": "VARCHAR",
                         "assigned_at": "TIMESTAMP", "followup_end_at": "TIMESTAMP", "arm": "VARCHAR",
                         "n_assigned": "INTEGER", "n_buyers": "INTEGER", "media_spend": "DECIMAL(12,2)",
                         "other_acquisition_spend": "DECIMAL(12,2)"},
}

# What "available by month-end" means for each source (as_of is exclusive).
CUTOFF_RULES = {
    "transactions": "occurred_at < {as_of}",
    "subscription_periods": "renewal_due_at < {as_of}",
    "campaign_spend": "spend_date < CAST({as_of} AS DATE)",
    # A holdout result exists only after its fixed 31-day window has closed.
    "channel_holdouts": "followup_end_at <= {as_of}",
    "people": "record_created_at < {as_of}",
    "acquisition_attribution": "credited_at < {as_of}",
}

TABLES = ["cohort_age_summary", "cohort_acquisition_costs", "cohort_cash_economics",
          "channel_cac", "channel_cac_current", "company_totals"]


def connect(raw_dir: Path = RAW) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("SET threads=1; SET TimeZone='UTC';")
    for name, columns in SCHEMAS.items():
        types = ", ".join(f"'{k}': '{v}'" for k, v in columns.items())
        path = (raw_dir / f"{name}.csv").as_posix()
        con.execute(f"CREATE TABLE raw_{name} AS SELECT * FROM read_csv('{path}', header=true, "
                    f"columns={{{types}}}, nullstr='', strict_mode=true)")
    return con


def tables_at(con: duckdb.DuckDBPyConnection, as_of: str) -> dict[str, pd.DataFrame]:
    """Canonical lab tables computed from records available before ``as_of``."""
    stamp = f"TIMESTAMP '{as_of}'"
    con.execute(f"CREATE OR REPLACE VIEW lab_settings AS SELECT {stamp} AS data_as_of")
    for name, rule in CUTOFF_RULES.items():
        con.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM raw_{name} WHERE {rule.format(as_of=stamp)}")
    con.execute(VIEWS_SQL)
    out = {}
    for name in TABLES:
        df = con.execute(f"SELECT * FROM {name}").df()
        for col in df.columns:
            if str(df[col].dtype).startswith("datetime") or col.endswith("_month") and df[col].dtype == object:
                df[col] = pd.to_datetime(df[col]).dt.strftime("%Y-%m-%d")
            elif df[col].dtype == object and len(df) and hasattr(df[col].iloc[0], "is_finite"):
                df[col] = df[col].astype(float)
        out[name] = df
    return out
