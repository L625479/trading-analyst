# Forward test protocol: ensemble + short-sale volume ("stack" score)

Written 2026-10-16, before any outcome of this score exists. The user approved it after rounds 18-19
(`round19_signal_stack.md`). This is a **forward-only** test: no historical backtest of this exact score was run,
and none will be used to judge it.

## Why

FINRA short-sale volume (20-session mean of short volume / total volume, lagged 6 sessions; low is good) had a
25-session rank IC of +0.0151 (t 3.19) on S&P 1500 members 2012-2026 and +0.0154 (t 2.42) on non-S&P US stocks
2021-2026, a sample never used to choose it. Its correlation with the price ensemble is about 0.07. The ensemble's
own IC is about 0.02-0.03. Adding a close-to-independent signal of similar size should raise the ranking's IC;
the expected gain is small (about +0.003 to +0.005).

## The score (fixed; any change means a new protocol and a new record start)

For each published score day t, among that day's S&P 1500 members:

* `z_ens` = normal score of the rank of the **published** ensemble score (`data/published/<t>.parquet`, column
  `ensemble`; never recomputed).
* `short_flow_20` = mean over the 20 sessions ending 6 sessions before t of FINRA's daily short-volume ratio
  (Nasdaq TRF Carteret file `FNSQshvol`, the source of rounds 10-11 and 19); at least 16 of the 20 sessions present,
  and the 60-session version must have at least 48 (the rounds 10-11 validity rule). Ticker = FINRA symbol with "."
  replaced by "-".
* `z_short` = normal score of the rank of `-short_flow_20` among members where it is valid; 0 where not valid.
* **stack = z_ens + z_short** (equal weights, chosen because they are parameter-free; not estimated from data).
  Shown as a 0-100 percentile among members.

## Record

* Score days from **2026-10-09** (the project's hold-out start; no data on or after that day was used to choose
  the signal or the weights) onward. Each day is written once to `data/published_stack/<t>.parquet` and never
  overwritten. A day whose FINRA inputs are missing or invalid is written with `z_short` = 0 and the count shown,
  never filled with stale numbers.
* Outcome: the forward record's own rule: buy at the next open, sell at the open 25 sessions later, relative to
  the average member; missing endpoints stay unknown.
* Reported on every update: daily rank IC of stack, ensemble and short volume alone; the paired gain
  (stack - ensemble); top-decile excess of stack and ensemble; standard errors from 25-session blocks;
  independent periods so far; FINRA coverage.

## Decisions (fixed now)

* **Stop** at any check from 12 independent periods (about 1 year) on, if the paired gain is below -2 standard
  errors or short volume's own IC is below -2 standard errors. The ensemble stays the main score.
* **Promotion review** at 24 independent periods (about 2 years): if the paired gain and short volume's IC are both
  positive and no stop has fired, propose making the stack the main score. The user decides.
* Honest power note: with IC differences this small, 2 years cannot make the gain "significant" (that would take
  decades; see `bottleneck_2026-10-16.md`). The stop rule can catch a clear failure. A promotion would rest on the
  two historical samples plus a forward record that does not contradict them, and on the low cost of a wrong
  switch (the two scores rank stocks similarly).
* Nothing else changes in production; the main ranking, models and published files are untouched.

Code: `trading/stack.py`, hooked into `pipeline.update()` after the daily publish.

## Amendment 1 (2026-10-16, before any outcome of this record exists)

The record's outcome rule inherits a correction to the forward record (`published.outcome`): a stock that stops
trading before its exit date (no bar from the exit day on, while the market trades at least 5 sessions past it:
a takeover, or a delisting after a collapse) now exits at its last close instead of dropping out. Dropping it
would quietly remove the failures, the survivorship bias the forward record exists to avoid. Any other missing
value stays unknown. No stack outcome had been computed when this was written (first outcome due about
2026-11-13).
