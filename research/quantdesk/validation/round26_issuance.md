# Round 26 result: net share issuance passes the evidence bar

Protocol (written before any download or result, with amendment 1 on data errors before any return was read):
`round26_issuance_protocol.md`. Code: `tools/optimize/issue26.py`. Data: S&P share counts from the stored SEC facts;
non-S&P share counts from SEC's concept API (77,604 facts for 2,630 of 2,938 stocks) and Yahoo split histories
(`research/round26/`). Numbers: `research/round26/results.json`, per-date parquets. Production unchanged.

## Decision: evidence bar met, something new added; a forward record is proposed (the user decides)

| Score = minus the 1-year log change in shares (buybacks good) | S&P members 2013-2026 | Non-S&P 2021-11..2026-08 |
|---|---|---|
| 25-session IC (t) | **+0.0196 (2.57)** | **+0.0827 (4.42)** |
| Eras | 2013-15 +0.026, 2016-20 +0.007, 2021+ +0.027 | every year positive (2021 +0.42 ... 2026 +0.09) |
| Part not explained by the ensemble and short volume | +0.0190 (t 2.61) | +0.0818 (t 4.48) |
| 63-session IC | +0.0318 (t 2.77) | |
| Top fifth / bottom fifth vs average, per 25 sessions | +0.19% / -0.01% | +0.44% / -1.35% |
| Correlation with ensemble / short volume / volatility | -0.02 / -0.03 / -0.04 | -0.06 / 0.00 / -0.45 |
| Coverage; share buying back / issuing (>1% a year) | 90%; 42% / 19% | 62%; 16% / 56% |

## Exploratory checks (not in the protocol)

* **Controls.** Removing volatility, beta, 1- and 3-month returns, 12-1 momentum, distance from the 1-year high and size
  (60-day dollar volume) each day leaves S&P **+0.0165 (t 2.59)** and non-S&P **+0.0357 (t 4.17)**, positive in
  every non-S&P year. Most of the S&P signal is its own; about half of the non-S&P result was volatility in disguise
  (diluting small companies were the volatile ones that collapsed in 2021-2023).
* **Combined with what the app already has**, S&P members 2013-2026, equal-weight normal scores:

| Score | IC (t) | Red years | IC by year 2013 ... 2026 (percent) |
|---|---|---|---|
| Price ensemble | +0.0238 (2.71) | 2 | 2.5, -2.2, 0.7, 0.5, -2.9, 4.0, 1.3, 11.5, 1.7, 3.6, 1.2, 5.7, 3.5, 1.9 |
| + short-sale volume | +0.0253 (3.46) | 2 | 1.9, -0.0, 2.0, -0.1, 1.5, 1.8, 1.9, 8.3, 1.9, 3.2, 2.1, 6.4, 2.9, 0.8 |
| + share issuance | +0.0290 (4.20) | 3 | 6.1, -0.5, -0.4, 1.7, -0.8, 1.6, 1.1, 9.0, 5.2, 4.0, 3.8, 3.9, 3.1, 2.7 |
| + both | **+0.0316 (5.16)** | **0** | 5.2, 1.1, 1.0, 1.3, 2.3, 0.4, 2.0, 7.7, 5.1, 3.9, 4.0, 5.2, 2.7, 1.7 |

  Gain of "+ both" over the ensemble: +0.0077 (t 1.31). The three parts are nearly independent, so the combination
  is much steadier (no red year since 2013) although the gain in the average is not statistically proven. Both added
  signals were chosen after looking at this history (short volume in round 19, issuance here), so this table is
  promising, not proof.

## Next step (protocol: the user decides)

A forward record of ensemble + short-sale volume + share issuance (equal fixed weights), from the 2026-10-09 hold-out
start, paired with the running stack records. It needs a daily share-count and split feed (SEC filings, Yahoo
actions), so it is a new protocol and a small amount of code.

Limits: S&P coverage is today's index file (survivors); companies with two share classes often lack a total;
a few data errors remain (about 0.5% of rows change by more than 40% a year, mostly real mergers, some missing
splits); the 2021 non-S&P year dominates that sample.
