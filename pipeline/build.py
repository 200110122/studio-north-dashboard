"""Build all month-end snapshots and write dashboard/data.js.

Usage (from the repository root):
    uv run python pipeline/build.py            # all 24 month-ends, full MCMC (slow)
    uv run python pipeline/build.py --months 2024-03 2025-12
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import forecast as fc  # noqa: E402
from snapshots import ROOT, connect, tables_at  # noqa: E402

SEED = 20261116   # the lab's default seed, also used by the executive report
STEPS = 3000      # the lab's minimum (1000 warmup + 1000 draws per chain, 4 chains)
SEGMENTS = [("search", "build_skill"), ("partner", "build_skill"), ("search", "save_time"), ("partner", "save_time")]
OUT = ROOT / "outputs" / "snapshots"


def month_ends() -> list[str]:
    return [str(p) for p in pd.period_range("2024-01", "2025-12", freq="M")]


def as_of(month: str) -> str:
    return (pd.Period(month, "M") + 1).start_time.strftime("%Y-%m-%d 00:00:00")


def clean(value):
    if isinstance(value, (np.floating, float)):
        return None if not math.isfinite(float(value)) else round(float(value), 4)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if value is pd.NA or value is None:
        return None
    return value


def records(df: pd.DataFrame, cols: list[str]) -> list[list]:
    have = [c for c in cols if c in df.columns]
    return {"columns": have, "rows": [[clean(v) for v in row] for row in df[have].itertuples(index=False)]}


def decision_rows(cells: pd.DataFrame, cac_current: pd.DataFrame) -> tuple[str | None, pd.DataFrame]:
    """Value benchmark = latest cohort with >= 6 observed receipts in all four paid cells."""
    if "ltv_before_cac_mean" not in cells:
        return None, pd.DataFrame()
    full = cells[cells.observed_months >= 6].groupby("cohort_month").size()
    full = full[full == len(SEGMENTS)]
    if full.empty:
        return None, pd.DataFrame()
    bench = max(full.index)
    v = cells[cells.cohort_month == bench].copy()
    keep = ["channel", "primary_need", "cohort_month", "n_acquired", "observed_months", "cac", "ltv_before_cac_mean",
            "ltv_before_cac_p05", "ltv_before_cac_p95", "forecast_share", "payback_month", "payback_status"]
    v = v[keep].rename(columns={"cac": "historical_cac"})
    if not cac_current.empty:
        c = cac_current[["channel", "primary_need", "test_id", "test_month", "followup_end_at", "icac", "icac_ci_lower",
                         "icac_ci_upper", "incremental_buyers", "credited_cac"]]
        v = v.merge(c, on=["channel", "primary_need"], how="left")
    else:
        for col in ["test_id", "test_month", "followup_end_at", "icac", "icac_ci_lower", "icac_ci_upper",
                    "incremental_buyers", "credited_cac"]:
            v[col] = np.nan
    v["value_less_historical_cac"] = v.ltv_before_cac_mean - v.historical_cac
    v["value_less_icac"] = v.ltv_before_cac_mean - v.icac
    return bench, v


def judge(dec: pd.DataFrame) -> dict:
    """Does this month's evidence support the report's recommendation?

    Recommendation (saved at checkpoint 17): fund Search·build skill first, hold Partner·build skill,
    cut save-time campaigns in both channels, keep monthly holdouts.
    """
    if dec.empty or dec.icac.isna().any():
        return {"status": "no_icac", "parts": {}}
    g = {(r.channel, r.primary_need): r.value_less_icac for r in dec.itertuples()}
    sb, pb = g[("search", "build_skill")], g[("partner", "build_skill")]
    ss, ps = g[("search", "save_time")], g[("partner", "save_time")]
    parts = {
        "search_build_first": bool(sb > 0 and sb >= max(g.values())),
        "partner_build_positive_but_second": bool(0 < pb < sb),
        "save_time_negative": bool(ss < 0 and ps < 0),
    }
    return {"status": "supported" if all(parts.values()) else "partial", "parts": parts}


def build_month(con, month: str, fit: bool = True) -> dict:
    t0 = time.time()
    T = tables_at(con, as_of(month))
    cas = T["cohort_age_summary"]
    ready, reason = fc.model_ready(cas)
    draws, diag = None, None
    if ready and fit:
        draws, diag = fc.fit(cas, SEED, STEPS)
    cells, cohorts, curves = fc.value_cells(cas, T["cohort_acquisition_costs"], T["cohort_cash_economics"], draws)
    bench, dec = decision_rows(cells, T["channel_cac_current"])
    snap = {
        "month": month, "as_of": as_of(month)[:10],
        "model": {"fitted": draws is not None, "reason": reason if not ready else "", **(diag or {})},
        "observed": records(cas, ["cohort_month", "channel", "primary_need", "age_month", "calendar_month",
                                  "n_acquired", "n_retained", "net_revenue", "contribution"]),
        "curves": records(curves[~curves.observed] if len(curves) else curves,
                          ["cohort_month", "channel", "primary_need", "age_month", "retained", "retained_p05",
                           "retained_p95", "contribution"]),
        "cash": records(curves, ["cohort_month", "channel", "primary_need", "age_month", "cash_after_cac", "observed"]),
        "cells": records(cells, ["cohort_month", "channel", "primary_need", "n_acquired", "acquisition_spend", "cac",
                                 "observed_months", "ltv_before_cac_mean", "ltv_before_cac_p05", "ltv_before_cac_p95",
                                 "observed_discounted_contribution_per_customer", "forecast_share", "net_ltv_mean",
                                 "payback_month", "payback_status"]),
        "cohorts": records(cohorts, ["cohort_month", "n_acquired", "acquisition_spend", "cac", "observed_months",
                                     "ltv_before_cac_mean", "ltv_before_cac_p05", "ltv_before_cac_p95",
                                     "observed_discounted_contribution_per_customer", "forecast_share",
                                     "net_ltv_mean", "payback_month", "payback_status"]),
        "holdouts": records(T["channel_cac"], ["test_id", "channel", "primary_need", "test_month", "followup_end_at",
                                               "credited_cac", "icac", "icac_ci_lower", "icac_ci_upper",
                                               "incremental_buyers"]),
        "company": records(T["company_totals"], ["calendar_month", "n_retained", "net_revenue", "contribution",
                                                 "acquisition_spend"]),
        "benchmark_cohort": bench,
        "decision": records(dec, list(dec.columns)) if len(dec) else {"columns": [], "rows": []},
        "judgement": judge(dec),
        "build_seconds": round(time.time() - t0, 1),
    }
    return snap


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", nargs="*", default=None)
    ap.add_argument("--no-fit", action="store_true", help="observed values only (fast smoke test)")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    con = connect()
    for month in args.months or month_ends():
        path = OUT / f"{month}.json"
        snap = build_month(con, month, fit=not args.no_fit)
        path.write_text(json.dumps(snap, separators=(",", ":")), encoding="utf-8")
        print(f"{month}: model={'fit' if snap['model']['fitted'] else 'none'} "
              f"bench={snap['benchmark_cohort']} judgement={snap['judgement']['status']} "
              f"({snap['build_seconds']}s)", flush=True)
    bundle()


def bundle() -> None:
    snaps = [json.loads((OUT / f"{m}.json").read_text()) for m in month_ends() if (OUT / f"{m}.json").exists()]
    meta = {"generated_by": "pipeline/build.py", "seed": SEED, "steps": STEPS,
            "source": "longxiutian/customer-economics-lab data 5.1 (commit e57bbbec463a40942c7ad6dae4d04f18b0e16ad8)",
            "segments": SEGMENTS}
    js = "window.SN_META=" + json.dumps(meta) + ";\nwindow.SN_SNAPSHOTS=" + json.dumps(snaps, separators=(",", ":")) + ";\n"
    (ROOT / "dashboard" / "data.js").write_text(js, encoding="utf-8")
    print(f"wrote dashboard/data.js with {len(snaps)} snapshots ({len(js)/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
