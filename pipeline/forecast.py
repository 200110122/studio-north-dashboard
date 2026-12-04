"""Refit the lab's baseline model at one cutoff and value every cohort/segment.

This mirrors ``fit_and_forecast`` in the lab's ``cohort_lab/model.py`` (vendored
here as ``lab_model.py``, MIT licence) but keeps the results in memory so the
same steps can be repeated at 24 month-end cutoffs.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import lab_model as lm

KEYS = lm.KEYS
HORIZON = lm.HORIZON
MIN_CELLS = 12  # the lab's _posterior refuses fewer retention or revenue cells


def model_ready(cas: pd.DataFrame) -> tuple[bool, str]:
    f = cas.sort_values(KEYS + ["age_month"]).copy()
    f["previous_retained"] = f.groupby(KEYS).n_retained.shift(1)
    h = f[(f.age_month > 0) & (f.previous_retained > 0)]
    if len(h) < MIN_CELLS:
        return False, (f"Only {len(h)} observed renewal cells (the lab model needs {MIN_CELLS}); "
                       "no forecast is made at this cutoff.")
    return True, ""


def fit(cas: pd.DataFrame, seed: int, steps: int) -> tuple[dict, dict]:
    frame = lm._validate(cas.copy())
    draws, diagnostic = lm._posterior(frame, seed, steps)
    diag = {k: diagnostic[k] for k in ["max_r_hat", "min_ess", "divergences", "n_retention_cells",
                                       "n_revenue_cells", "chains", "samples_per_chain"]}
    return draws, diag


def value_cells(cas: pd.DataFrame, costs: pd.DataFrame, cash: pd.DataFrame, draws: dict | None):
    """Return segment valuation, whole-cohort valuation and per-age curves.

    With ``draws=None`` only observed values are filled (forecast ages stay empty).
    """
    frame = lm._validate(cas.copy())
    cost_map = costs.set_index(KEYS)
    company = cash.query("age_month == 0").set_index("cohort_month")
    D = lm.DRAWS if draws is not None else 1
    cells, curves, agg = [], [], {}
    for key, g in frame.groupby(KEYS, sort=True):
        g = g.sort_values("age_month")
        n0 = int(g.n_acquired.iloc[0])
        obs_len = min(len(g), HORIZON)
        retained = np.zeros((D, HORIZON)); revenue = retained.copy(); contribution = retained.copy()
        retained[:, :obs_len] = g.n_retained.to_numpy()[:obs_len]
        revenue[:, :obs_len] = g.net_revenue.to_numpy()[:obs_len]
        contribution[:, :obs_len] = g.contribution.to_numpy()[:obs_len]
        observed = np.arange(HORIZON) < obs_len
        if obs_len < HORIZON and draws is not None:
            ages = list(range(obs_len, HORIZON))
            fut_n, fut_gross = lm._future(draws, g.iloc[-1], ages, float(g.n_retained.iloc[-1]))
            net_ratio, contrib_ratio = lm._economic_ratios(frame, g.iloc[-1], ages)
            retained[:, obs_len:] = fut_n
            revenue[:, obs_len:] = fut_gross * net_ratio
            contribution[:, obs_len:] = fut_gross * contrib_ratio
        cost = cost_map.loc[key] if key in cost_map.index else None
        supported = cost is not None and pd.notna(cost.cac)
        spend = float(cost.acquisition_spend) if cost is not None and pd.notna(cost.acquisition_spend) else 0.0
        complete = draws is not None or obs_len == HORIZON
        rec = lm._valuation_record(key, n0, spend, obs_len, contribution, observed, supported) if complete else {
            "cohort_month": key[0], "n_acquired": n0, "acquisition_spend": spend, "cac": spend / n0,
            "observed_months": obs_len, "observed_discounted_contribution_per_customer":
                float(lm.discounted_value(np.where(observed, contribution.mean(0), 0))) / n0}
        rec.update(channel=key[1], primary_need=key[2])
        cells.append(rec)
        mean_c = contribution.mean(0); mean_n = retained.mean(0)
        cum = np.cumsum(mean_c) - spend
        for age in range(HORIZON):
            if not observed[age] and draws is None:
                break
            curves.append({"cohort_month": key[0], "channel": key[1], "primary_need": key[2], "age_month": age,
                           "n_acquired": n0, "retained": float(mean_n[age]),
                           "retained_p05": float(np.quantile(retained[:, age], .05)),
                           "retained_p95": float(np.quantile(retained[:, age], .95)),
                           "contribution": float(mean_c[age]), "cash_after_cac": float(cum[age]),
                           "observed": bool(observed[age])})
        a = agg.setdefault(key[0], {"n": 0, "contribution": np.zeros((D, HORIZON)), "retained": np.zeros((D, HORIZON)),
                                    "obs": obs_len})
        a["n"] += n0; a["contribution"] += contribution; a["retained"] += retained
    cohorts = []
    for cohort, a in sorted(agg.items()):
        spend = float(company.loc[cohort, "acquisition_spend"])
        obs = np.arange(HORIZON) < a["obs"]
        if draws is not None or a["obs"] == HORIZON:
            rec = lm._valuation_record((cohort,), a["n"], spend, a["obs"], a["contribution"], obs)
        else:
            mean_c = a["contribution"].mean(0)
            pay = lm.cash_payback(mean_c[: a["obs"]], spend)
            rec = {"cohort_month": cohort, "n_acquired": a["n"], "acquisition_spend": spend, "cac": spend / a["n"],
                   "observed_months": a["obs"], "payback_age": pay,
                   "payback_month": None if pay is None else pay + 1,
                   "payback_status": "observed" if pay is not None else "not_yet_observed",
                   "observed_discounted_contribution_per_customer":
                       float(lm.discounted_value(np.where(obs, mean_c, 0))) / a["n"]}
        cohorts.append(rec)
    return pd.DataFrame(cells), pd.DataFrame(cohorts), pd.DataFrame(curves)


def value_decision(cells: pd.DataFrame, cac_current: pd.DataFrame) -> tuple[str | None, pd.DataFrame]:
    """Join the latest completed holdout iCAC to the latest cohort with six observed receipts
    in every tested cell, as the lab's channel_value_decision does."""
    if cac_current.empty or "ltv_before_cac_mean" not in cells:
        return None, pd.DataFrame()
    tested = cac_current[["channel", "primary_need"]]
    elig = cells.merge(tested, on=["channel", "primary_need"])
    full = elig[elig.observed_months >= 6].groupby("cohort_month").size()
    full = full[full == len(tested)]
    if full.empty:
        return None, pd.DataFrame()
    bench = max(full.index)
    v = elig[elig.cohort_month == bench][["channel", "primary_need", "cohort_month", "n_acquired", "observed_months",
                                         "ltv_before_cac_mean", "ltv_before_cac_p05", "ltv_before_cac_p95",
                                         "forecast_share"]]
    d = cac_current.merge(v, on=["channel", "primary_need"], how="left")
    d["value_less_icac"] = d.ltv_before_cac_mean - d.icac
    return bench, d
