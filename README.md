# Studio North monthly customer-economics dashboard

An interactive dashboard that lets a manager step through Studio North month by month, from **January 2024 to December 2025**. Each month shows only what was known at that month-end:

- the cohort retention triangle
- the channel × need mix of new customers
- 12-receipt contribution LTV
- historical and incremental CAC
- cash payback

Observed numbers are drawn solid. Model forecasts are hatched or hollow.

Built for the MQM Customer Relationship Management Day 2 project (FAQ 4), using the public [customer-economics-lab](https://github.com/longxiutian/customer-economics-lab) data (dataset 5.1, commit `e57bbbe`).

## Open the dashboard (no install needed)

1. Download or clone this repository at the submitted commit.
2. Open **`dashboard/index.html`** in any modern browser by double-clicking it. Everything it needs is in `dashboard/data.js` and `dashboard/checks.js`. It loads nothing from the internet.
3. Use **◀ Prev / Next ▶**, the slider, the keyboard ← → keys, or **▶ Play** to move between month-ends. Hover over any cell, bar or point to see exact values.

```bash
git clone https://github.com/200110122/studio-north-dashboard.git
cd studio-north-dashboard
git checkout <commit-sha>   # the full SHA listed in our Canvas PDF
open dashboard/index.html        # macOS;  Windows: start dashboard\index.html
```

## Rebuild everything from the raw data (optional)

You only need this to regenerate `dashboard/data.js` and the checks. It requires [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
uv sync --frozen
uv run python pipeline/build.py        # 24 month-end refits; about 25 min on 2 CPU cores
uv run python checks/run_checks.py     # early-month check + final-month reconciliation
```

To rebuild selected months only, use `uv run python pipeline/build.py --months 2024-03 2025-12`.

## How a month-end snapshot is built

For month *M*, the cutoff is the first instant of *M+1*, and it is exclusive. The pipeline (`pipeline/snapshots.py`) filters every source before any calculation:

| Source | Rule: included only if… |
|---|---|
| `transactions.csv` | `occurred_at` < cutoff |
| `subscription_periods.csv` | `renewal_due_at` < cutoff (a renewal is only known once it is due) |
| `campaign_spend.csv` | `spend_date` < cutoff |
| `channel_holdouts.csv` | `followup_end_at` ≤ cutoff (a holdout counts only after its 31-day window closes) |
| `people.csv`, `acquisition_attribution.csv` | `record_created_at` / `credited_at` < cutoff |

The filtered tables then run through the lab's own canonical SQL (`pipeline/01_views.sql`, unchanged). That SQL produces the cohort table, acquisition costs, cash economics and holdout iCAC.

Next, the lab's baseline model is **refit on that month's history only**. The model is hierarchical shifted-Beta-Geometric retention plus Gamma revenue, fit with NumPyro NUTS (4 chains × 1,000 warm-up + 1,000 draws, seed 20261116). It is vendored unchanged as `pipeline/lab_model.py`. The refit fills each cohort's unobserved months up to the 12-receipt value horizon. Package versions are pinned to the lab's release, so the December 2025 snapshot reproduces the executive report's fit.

In January and February 2024 there are fewer than 12 observed renewal cells, which is the model's minimum. Those snapshots therefore show observed data only and say so.

The definitions follow the lab:

- **Contribution LTV:** discounted contribution over the first 12 monthly receipts, at 1% per month, before acquisition cost.
- **Historical CAC:** recorded operating acquisition spend ÷ first-paid customers in the cohort.
- **iCAC:** additional spend ÷ additional buyers in the latest completed holdout for that channel/need cell.
- **Payback:** the first receipt at which cumulative undiscounted contribution covers historical CAC.

## What each part of the dashboard shows

| Panel | What it shows | Observed vs forecast |
|---|---|---|
| Evidence banner | Whether the month's evidence supports the report's recommendation (three conditions, below) | Uses LTV (part forecast) and iCAC (observed) |
| KPI tiles | Active paying members, contribution, new customers, spend, newest-cohort LTV | Each tile labels whether it is observed |
| Decision view | For each segment: benchmark-cohort LTV, historical CAC, latest iCAC with 95% CI, value − iCAC, signal | LTV shows its forecast share |
| Retention triangle | % of each cohort still subscribed, by month since acquisition; filter by segment | Hatched italic cells are forecasts |
| Channel × need mix | Share of new customers in each of the four paid segments | All observed |
| Contribution LTV | 12-receipt LTV per customer by cohort and segment | Filled dot = fully observed; hollow = includes forecast |
| Acquisition cost | Historical CAC lines and holdout iCAC diamonds with CI whiskers | All observed |
| Cash payback | Payback receipt by cohort; filter by segment | Solid = observed, hatched = forecast, ▲ = not within 12 |

## When the evidence first supports the recommendation

The executive report recommends three things:

- Fund **Search · build skill** first.
- Hold **Partner · build skill** near its current level.
- Cut back both **save-time** campaigns, and keep monthly holdouts running.

The dashboard treats the recommendation as supported in a month when all three of these conditions hold. Each uses value − iCAC for the latest value-benchmark cohort:

1. Search · build skill has the largest positive value − iCAC.
2. Partner · build skill is positive but second.
3. Both save-time cells are negative.

| Month-end | Value benchmark cohort | Search · build | Partner · build | Search · save | Partner · save | Recommendation |
|---|---|---:|---:|---:|---:|---|
| Jan 2024 – Jun 2025 | – | – | – | – | – | Cannot be tested yet: only historical CAC exists |
| **Jul 2025** | Feb 2025 | +$40 | **+$81** | −$77 | −$112 | Partly supported: **save-time cut supported from here** |
| Aug 2025 | Mar 2025 | +$42 | +$100 | −$32 | −$126 | Partly supported |
| Sep 2025 | Apr 2025 | +$55 | +$106 | −$27 | −$60 | Partly supported |
| **Oct 2025** | May 2025 | **+$92** | +$89 | −$29 | −$63 | **All three conditions hold for the first time** (by only $3) |
| Nov 2025 | Jun 2025 | +$49 | **+$65** | −$33 | −$112 | Partly supported (Partner leads again) |
| **Dec 2025** | Jul 2025 | **+$133** | +$60 | −$69 | −$82 | Clearly supported; matches the report |

Values are value − iCAC per additional customer.

**What this means**

- **Before July 2025.** Historical CAC (about $70–$110) is below every segment's 12-receipt value, so every campaign looks profitable. The dashboard cannot yet tell which customers would have bought anyway.
- **End of July 2025.** The first holdout wave closes. From this month on, both save-time campaigns cost more per incremental customer than that customer is worth. This part of the recommendation holds in every later month.
- **Search vs. Partner (build skill).** Which build-skill channel should come first stays unsettled until late in the year. Search first takes the lead in October 2025, but only by $3, and loses it again in November. It becomes clear in December 2025: Search · build skill iCAC falls to $151 while Partner · build skill rises to $239.

So the evidence first supports the full recommendation at the **end of October 2025**, and robustly at the **end of December 2025**.

## Checks

`checks/run_checks.py` writes `checks/early_month_check.md` and `checks/final_month_reconciliation.md`. The same results also appear at the bottom of the dashboard.

- **Early month (March 2024):** the raw files are physically truncated to records dated before 1 April 2024 and the snapshot is rebuilt from them. Every figure is then recomputed independently in pandas. The result matches the dashboard exactly: 24 of 24 cells, $0.00 differences. The check also confirms that no later calendar month or holdout result is present.
- **Final month (December 2025):** the snapshot is reconciled with the executive report's saved tables, kept in `checks/report_reference/`.
  - All 1,200 observed cohort cells and all four current iCACs are identical to the report.
  - Model LTVs differ by at most $0.55 per customer. The sampler is the same, but it ran on Linux x86-64 instead of the Mac arm64 machine that produced the report.
  - Every payback month, sign, ranking and the recommendation are unchanged.

## Repository layout

```
dashboard/index.html     the dashboard (plain HTML/JS/SVG, no external libraries)
dashboard/data.js        24 month-end snapshots generated by pipeline/build.py
dashboard/checks.js      check results generated by checks/run_checks.py
pipeline/                snapshot builder, the lab's SQL and model (MIT, see LICENSE-lab)
data/raw/                the public lab CSVs used (dataset 5.1)
checks/                  check scripts, reports, and the report's reference tables
outputs/snapshots/       one JSON file per month-end
pyproject.toml, uv.lock  pinned Python dependencies for rebuilding
```

## Notes

- Studio North and its data are a synthetic teaching case. Value − iCAC is a planning projection: it assumes additional customers are worth the benchmark cohort's value. It is not an experimentally measured lifetime return.
- Holdout tests are separate research samples. They are never added to operating cohort counts or used in the LTV model.
- Code and data under `pipeline/01_views.sql`, `pipeline/lab_model.py` and `data/raw/` come from customer-economics-lab © 2026 Longxiu Tian, MIT License.
