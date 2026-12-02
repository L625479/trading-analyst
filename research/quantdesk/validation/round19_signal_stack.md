# Round 19 result: the prior-weighted signal stack did not improve the model

Protocol (written before any result): `round19_signal_stack_protocol.md`. Code: `tools/optimize/stack19.py`.
Numbers: `research/round19/` (`results.json`, `weights.json`, `signal_ic.parquet`, `per_date_*.parquet`).
Signal dates 2012-01 to 2026-08 on round 7's 5-session lattice, outcomes before 2026-10-09; production unchanged.

## Decision: FAIL. Nothing is installed.

| Rule | Required | Result | |
|---|---|---|---|
| 1 IC gain of composite over the ensemble | > 0, t >= 2.0 | -0.0030 (t -0.75) | **fail** |
| 2 gain positive in each era | 2012-16 / 2017-21 / 2022-26 | +0.0051 / -0.0112 / -0.0029 | **fail** |
| 3 non-S&P replication of the four extra signals | t >= 2.0, both halves > 0 | +0.0069 (t 1.04) | **fail** |

## Each signal on its own (S&P 1500 members, 2012-2026, 25-session rank IC, Newey-West t)

| Signal | IC | t | 2012-16 | 2017-21 | 2022-26 | Weight 2012 -> 2026 |
|---|---|---|---|---|---|---|
| ENS price ensemble | +0.0242 | 2.84 | +0.0002 | +0.0338 | +0.0397 | 0.015 -> 0.021 |
| CAL earnings due in the next 25 sessions | +0.0034 | 0.90 | +0.0050 | +0.0020 | +0.0033 | 0.015 -> 0.014 |
| INS insider purchases, last 90 days | +0.0009 | 0.25 | +0.0029 | -0.0003 | -0.0002 | 0.004 -> 0.003 |
| SHORT short-sale volume ratio (low is good) | **+0.0151** | **3.19** | +0.0099 | +0.0177 | +0.0178 | 0.008 -> 0.014 |
| EAR earnings-reaction drift | +0.0033 | 0.73 | +0.0098 | -0.0018 | +0.0020 | 0.002 -> 0.004 |

Correlations between the z-scores are all small (|r| <= 0.11), so the signals are close to independent, as hoped.

## Composite vs the ensemble

| | All members | S&P 500 only |
|---|---|---|
| Ensemble IC | +0.0242 (t 2.84) | +0.0196 (t 2.10) |
| Composite IC | +0.0212 (t 3.26) | +0.0209 (t 2.80) |
| Four extra signals alone | +0.0117 (t 2.70) | +0.0171 (t 3.42) |
| Gain | -0.0030 (t -0.75) | +0.0013 (t 0.30) |
| Top-20 excess per 25 sessions, ensemble | +0.75% (t 2.03) | +0.49% (t 1.75) |
| Top-20 excess, composite | +0.58% (t 3.10) | +0.55% (t 3.22) |

## Why it failed

* **The prior was too generous to three of the four signals.** Published strength halved (IC 0.010) still
  overstated the calendar, insider and earnings-drift signals in S&P 1500 stocks after 2012 (IC 0.001-0.003). The
  calendar flag also measured well in 2006-2011, so it ended up weighted about as heavily as the price model and
  diluted it. Round 18's calendar premium (+2.6%/yr between groups) is real in averages, but a yes/no flag ranks
  stocks only weakly.
* **The prior was too stingy to short-sale volume**, the one strong extra signal (IC +0.015, t 3.19, positive in
  every era, correlation with the ensemble 0.07).

Not acted on, because it would be choosing after seeing the result: re-weighting toward SHORT, or a two-signal
ENS + SHORT composite. Short-sale volume was also seen in rounds 10-11 (as model inputs), so its t 3.19 is not a
clean first look either. The composite's top-20 was steadier (t 3.10, positive in every era) but earned less on
average, and it was not the pre-registered criterion.

## What it teaches

1. Literature priors need a **heavier, signal-specific decay** for liquid S&P 1500 stocks after 2012 than the
   generic "half survives" rule.
2. **Short-sale volume is the best free non-price lead found so far.** It goes on the forward watch list. Testing
   it properly needs data nobody has looked at yet: the non-S&P replication below, then the forward record.

## Replication (non-S&P US stocks, 2021-11 to 2026): not replicated

About 1,450 stocks a date, 243 lattice dates, S&P-derived weights (nothing fitted on these stocks).

| | IC | t | 2021-11..2023 | 2024-2026 |
|---|---|---|---|---|
| X = four extra signals, weighted | +0.0069 | 1.04 | +0.0135 | +0.0015 |
| CAL | -0.0130 | -2.14 | -0.0109 | -0.0148 |
| INS | +0.0015 | 0.25 | +0.0031 | +0.0000 |
| **SHORT** | **+0.0154** | **2.42** | +0.0231 | +0.0092 |
| EAR | +0.0044 | 0.55 | +0.0019 | +0.0064 |

Coverage: 65% eligible for CAL, 14% with insider purchases, 95% with FINRA short volume, 60% with a recent filing.

**The pre-registered replication fails (t 1.04 < 2.0), so round 19 fails on every rule.**

The signal-level table (reported, not decisive) holds the most useful result of round 19: **short-sale volume has
almost the same IC on unseen non-S&P stocks (+0.0154, t 2.42, both halves positive) as on S&P stocks (+0.0151,
t 3.19)**, and it is nearly uncorrelated with the price model. It is the first free non-price signal in this
project to hold up on stocks that were never used to choose it. The earnings calendar has the wrong sign there.

## Next step this supports (needs its own protocol)

A two-signal score, ensemble + short-sale volume, with weights fixed in advance (not re-estimated from rounds
18-19), judged first on the forward record from the day it is written. A further historical test on S&P data
would reuse data already seen twice; the clean evidence now has to come from the future.
