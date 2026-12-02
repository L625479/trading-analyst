# Forward paper record: RPTG5R (trend risk parity of SPY, long Treasuries and gold)

Written 2026-11-18, before any forward number of this record was computed. On 2026-11-18 the user chose "Paper-track
RPTG5R forward" on round 46's result (`round46.md`). This is a **paper record only**: no order is placed, and nothing
in the main ranking, the Time Machine or the other forward records changes.

The backtest (2006-2025: 20.0% CAGR, Sharpe 0.91, worst fall -33%) was chosen after seeing those years, and its gold
leg in hindsight. This record is the only clean test of it. **It is judged only on days from 2026-10-09 on.**

## The rules (frozen; any change means a new protocol and a new record start)

Exactly round 46's RPTG5R (`tools/optimize/swing46.py`), re-implemented in `trading/rptg5r.py`. A test checks the two
give the same weights.

Signals are computed at the close of t, from data up to t:
* **Regime.** UP = SPY close > its 200-session mean. STRESS = VIX >= the 67th percentile of all VIX closes since 1990
  (through t-1). The states are S1 (UP, not STRESS), S2 (UP and STRESS) and S3 (not UP). A new state counts after 3
  consecutive closes. The SPY leg is on in S1 and S2.
* **Bond leg (TLT)** is on while TLT's 126-session return beats T-bills compounded over the same 126 sessions.
* **Gold leg (GLD)** is on by the same rule on GLD.
* **Weights.** These are the average of five sub-books, one per rebalance phase (session index mod 5).
  * Each sub-book, on its rebalance session, gives the legs that are on inverse 63-session volatility weights, scaled
    so that their 63-session covariance gives 19.62% annual volatility. Caps: each leg 2.0, gross 3.0.
  * A leg that turns off drops to 0 at once. A leg turns back on only at the sub-book's next rebalance.
* **MR add-on.** While the SPY RSI(2) dip trade is on, +1.0 SPY, within the caps. The trade enters when SPY's close is
  above its 200-session mean and RSI(2) < 10. It exits after a close above the 5-session mean, or after 10 sessions.
* **Execution (paper).** The weights decided at the close of t are held from the close of t+1.
* **Paper costs.** 2 bps a side on each leg's weight change. Financing at ^IRX + 1.0% a year on gross above 1. Cash
  earns ^IRX.

## Record

* `data/published_rptg5r/<t>.json`: one file per session t from **2026-10-09**, written once and never overwritten.
  It holds:
  * the weights decided at the close of t;
  * the regime and leg flags;
  * the closes used;
  * the time it was written;
  * its source: "live" if written in the run for day t or the next session's run, "catch-up" if written later;
  * sessions 2026-10-09 to 2026-11-17 are written on 2026-11-18 as "backfill", from the same frozen rules.
* Prices:
  * SPY and ^VIX from the price store;
  * ^IRX from the T-bill feed;
  * TLT and GLD from Yahoo (adjusted closes) in `~/.cache/trading_system/etf_rptg.parquet`, seeded from round 46's
    files. New data is chained on the last stored close, so later dividend re-adjustment never rewrites the record's
    inputs.
* `data/published_rptg5r/record.json` is rebuilt each update **from the written weight files only**. It holds the daily
  paper return, the equity curve, SPY over the same days, drawdown, the current weights and the summary below.

## What is reported and decided (fixed now)

* Reported each update:
  * total return, annualised once at least 12 months exist, against SPY;
  * worst fall;
  * share of days in each regime;
  * average gross exposure;
  * alpha against SPY + TLT + GLD excess returns (Newey-West), once 250 sessions exist.
* **Stop flag**, at any time: the paper drawdown is deeper than -45%, against the backtest's worst of -33%.
* **Reviews** at 12 and 24 months from 2026-10-09:
  * paper CAGR against the backtest's 20% and its sampling band;
  * paper CAGR against SPY;
  * multi-asset alpha.

  Promotion to anything real is the user's decision, and only after the 24-month review. With one strategy and two
  years, even a good result is weak evidence (round 46's bootstrap: about a 45% chance that the true CAGR is under 20%).
