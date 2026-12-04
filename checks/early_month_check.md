# Early-month check: March 2024

Result: **passed**

Snapshot rebuilt from records dated before 1 Apr 2024 only, then recomputed independently.

```
(a) Raw files truncated to records before 2024-04-01 (transactions 1246, subscription_periods 1082, campaign_spend 36, channel_holdouts 0, people 758, acquisition_attribution 567 rows) rebuild the same observed table: yes (24 cohort/segment/age cells).
(b) Independent pandas recomputation: 24 of 24 cells matched; max retained-count difference 0, max contribution difference $0.00, max historical-CAC difference $0.00.
(c) Latest observed calendar month in the snapshot: 2024-03; completed holdout tests: 0 (the first window closes 2025-08-01).
(d) Model refit on 12 renewal cells (independent count 12); max R-hat 1.001, divergences 0.
January 2024 cohort at the March 2024 cutoff (3 receipts observed, 9 forecast):
  partner  build_skill  n= 37  CAC $ 116.76  12-receipt LTV $ 208.07  (70% forecast)
  partner  save_time    n= 30  CAC $ 109.87  12-receipt LTV $ 118.97  (58% forecast)
  search   build_skill  n= 39  CAC $ 114.00  12-receipt LTV $ 235.24  (69% forecast)
  search   save_time    n= 73  CAC $ 107.40  12-receipt LTV $ 121.59  (60% forecast)
Realised value of the same cells once all 12 receipts were observed (report table):
  partner  build_skill  $ 206.24
  partner  save_time    $ 144.56
  search   build_skill  $ 215.08
  search   save_time    $ 130.69
```
