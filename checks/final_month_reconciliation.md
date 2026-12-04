# Final-month reconciliation: December 2025 vs executive report

Result: **passed**

Every observed cell and holdout result matches the report; model values agree to within a dollar.

```
Observed cohort table: 1200 of 1200 cells identical to the report (retained members, net revenue, contribution): yes.
Segment 12-receipt LTV: max difference $0.55, mean $0.03 across 96 cells; payback month identical in 96 of 96 cells.
Whole-cohort LTV: max difference $0.35; payback month identical in 24 of 24 cohorts.
Decision table (value benchmark 2025-07 vs report 2025-07):
  segment                    iCAC   report      LTV   report  value-iCAC   report
  partner build_skill      239.13   239.13   299.62   299.60       60.49    60.47
  partner save_time        297.30   297.30   215.04   215.06      -82.26   -82.24
  search build_skill       150.68   150.68   284.06   284.04      133.38   133.36
  search save_time         255.81   255.81   186.66   186.67      -69.15   -69.14
Retained at age 5, 2024-01 cohort: dashboard 51.4%, report 51.4%.
Retained at age 5, 2025-07 cohort: dashboard 66.2%, report 66.2%.
Recommendation signal at December 2025: supported.
Why LTVs differ by cents: observed records and holdout costs match exactly. The forecast part comes from a re-run of the same NUTS sampler with the same seed and package versions, but on a Linux x86-64 CPU instead of the Mac (arm64) that produced the report; floating-point differences change individual posterior draws. No sign, ranking or recommendation changes.
```
