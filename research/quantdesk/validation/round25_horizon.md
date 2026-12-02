# Round 25 result: neither a shorter training horizon nor more network starts predicts better

Protocol (written before any result): `round25_horizon_protocol.md`. Strategy: `ic_strategy_2026-10-23.md`.
Code: `tools/optimize/horizon25.py`. Numbers: `research/round25/` (`results.json`, `per_date.parquet`, `folds/`).
Round 7's panel and folds, 1997-2026, members every fifth session, prices before 2026-10-09. Production unchanged.

## Decision: nothing passes

| 25-session tradable rank IC | Mean (t) | Red years | 1997-2015 | 2016-2020 | 2021+ | Gain vs B (t) |
|---|---|---|---|---|---|---|
| **B** current ensemble (25-session target) | +0.0303 (4.42) | 5 | +0.028 | +0.034 | +0.034 | |
| H25 control (tradable 25-session target) | +0.0298 (4.35) | 5 | +0.028 | +0.033 | +0.033 | |
| H5 (5-session target) | +0.0178 (3.31) | 8 | +0.015 | +0.023 | +0.022 | -0.0125 (-2.81) |
| H10 (10-session target) | +0.0301 (5.06) | 4 | +0.031 | +0.026 | +0.032 | -0.0002 (-0.06) |
| HM (5/10/25 average) | +0.0283 (4.59) | 5 | +0.027 | +0.028 | +0.033 | -0.0020 (-1.08) |
| S12 (12 network starts) | +0.0295 (4.16) | 5 | +0.028 | +0.030 | +0.034 | -0.0007 (-0.57) |

IC by year (percent):

| | 97 | 98 | 99 | 00 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B | 4.8 | 7.9 | 9.0 | 2.2 | 1.9 | 5.7 | 0.4 | 2.5 | 9.9 | -0.1 | -4.1 | 0.7 | 8.6 | 2.0 | 3.1 | -1.9 | 2.3 | -1.6 | 0.4 | 0.9 | -2.4 | 4.5 | 2.6 | 11.1 | 0.9 | 4.7 | 1.6 | 4.9 | 4.5 | 4.2 |
| H10 | 6.2 | 6.4 | 9.4 | 2.3 | 1.6 | 7.0 | 0.5 | 1.6 | 6.3 | 0.5 | -3.3 | 1.8 | 7.0 | 4.1 | 4.6 | -0.7 | 2.5 | -1.4 | 2.0 | 0.2 | -2.4 | 5.0 | 1.4 | 8.6 | 1.1 | 4.6 | 4.2 | 3.9 | 2.0 | 3.5 |
| H5 | 6.1 | 2.7 | 5.3 | 3.4 | 0.9 | 6.7 | -3.8 | -0.1 | 3.7 | 0.6 | -1.2 | 0.8 | 0.5 | 0.8 | 5.5 | -5.0 | 0.9 | -1.1 | 2.7 | -0.2 | -2.2 | 5.0 | -0.4 | 9.2 | 0.7 | 3.5 | 3.1 | 2.0 | 0.5 | 4.2 |
| S12 | 4.4 | 7.1 | 10.2 | 1.3 | 2.7 | 4.5 | -0.4 | 2.3 | 9.5 | 0.7 | -4.6 | 1.2 | 9.9 | 2.6 | 3.7 | -2.3 | 2.5 | -2.8 | 0.7 | 0.4 | -2.7 | 4.2 | 2.4 | 10.6 | 0.3 | 4.5 | 2.0 | 4.8 | 4.4 | 4.6 |

## What it shows

* **The horizon idea is wrong.** A model fitted to 5-session returns ranks the month much worse (IC 0.018 against
  0.030, red in 8 years). The 25-session target carries information that a week does not, although the realised
  IC is front-loaded: what the model learns from a month of returns (slower patterns, which stocks keep drifting)
  is not visible in a week's noise. 10 sessions is as good as 25 on average (0.0301 vs 0.0303), slightly steadier
  (t 5.1, 4 red years, smaller swings), but not better, and worse in 2016-2020.
* **Fitting noise is not the limit.** Averaging 12 network starts instead of 3 changes nothing (-0.0007).
* The red years (2007, 2012, 2014, 2017, and 2006 for B) stay red under every variant: they come from what the price
  data says in those years, not from how the models are fitted.

Combined with rounds 1-24: within price data, the target, the horizon, the window, the loss, the model families,
the averaging and the style exposure have all been tried. The remaining lever is information prices do not contain
(Track B, judged on the forward record).
