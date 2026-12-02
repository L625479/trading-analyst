# Round 20 result: the score does lean on "buy the dip", but removing it does not help

Protocol (written before any result of parts 1-3, with amendment 1): `round20_dip_protocol.md`.
Code: `tools/optimize/dip20.py` (`diagnose`, `train`, `evaluate_r`, `build_ext`, `predict_ext`, `part1`,
`part3_run`, `part3_report`). Numbers: `research/dip20/` (`diagnose.json`, `part1.json`, `part2.json`,
`part3.json`, per-date parquets, `tm/`). Prices before 2026-10-09 only. Production unchanged.

## Decision: nothing passes, nothing changes

| Part | Question | Result | |
|---|---|---|---|
| 0 | Does the score lean on dips and the market? | Yes (below) | descriptive |
| 1 | Does the model work on non-S&P stocks no round used? | Ensemble IC -0.0035 (t -0.33) | **not replicated** |
| 1 | Does the stock-specific part replicate there? | +0.0066 (t 1.28), 2021-23 half negative | **not replicated** |
| 2 | Train on normal times only (R) | normal-date IC -0.0025 vs B (t -0.51) | **fail** |
| 3 | Time Machine with the stock-specific (S) or market-neutral (M) score | one-year gap vs B -3.5% / -3.1% (top 20) | **fail** |

## 0. The user's pattern is real (production scores, S&P members, 1997-2026)

| | IC |
|---|---|
| All dates | +0.0253 (t 3.75) |
| After a crash (S&P 500 >= 20% below its 1-year high within the past year; 26% of dates) | +0.048 |
| Other dates | +0.017 |
| Market up > 5% over the 25 sessions | +0.103 |
| Market down > 5% | -0.057 |
| Without 1999, 2005, 2009, 2020 (those four years give 51% of the total) | +0.0145 (t 2.16) |

The score favours last week's, month's and quarter's losers (rank correlation +0.23 to +0.26) and high beta
(+0.12). Seven style exposures explain 40% of it. The rest, the "stock-specific part", has IC +0.0196 (t 6.3,
27 of 30 years positive). Outside crashes the whole score and the stock-specific part rank equally well (+0.017
each), but the stock-specific part is about twice as steady. **The dip bet does not crowd out skill in normal
years. It adds a rebound bonus and a lot of noise.** Since 2012 the stock-specific part is about half as strong
as the whole score (about 0.010 vs 0.019 a year on average), as round 5's style-neutral target found.

## 1. Non-S&P US stocks, 2021-11 to 2026-08 (2,938 stocks, about 1,360 a date, 243 dates)

Same fold models as S&P history (the refit reproduced round 7's S&P predictions, rank correlation 1.0).

| Score | IC | t | 2021-11..2023 | 2024-2026 | After crash (2022-23) | Normal |
|---|---|---|---|---|---|---|
| Ensemble (B) | -0.0035 | -0.33 | -0.0248 | +0.0138 | -0.030 | +0.007 |
| Stock-specific (S) | +0.0066 | 1.28 | -0.0019 | +0.0135 | -0.009 | +0.013 (t 2.30) |
| Market-neutral (M) | +0.0018 | 0.28 | -0.0010 | +0.0041 | -0.004 | +0.004 |
| Network alone | +0.0150 | 1.36 | -0.0041 | +0.0305 | -0.012 | +0.026 |
| Ridge alone | -0.0240 | -2.15 | -0.0415 | -0.0099 | -0.041 | -0.017 |

The app already labels these stocks untested; an earlier 2022-2026 check found IC -0.02, and this walk-forward
replication agrees. Exploratory, not decided by the protocol: among these stocks the most volatile did far worse
(IC of 60-day volatility -0.13; -0.52 in late 2021) and last month's losers did not bounce (-0.009). The ridge
leans to volatile stocks (+0.21) and lost; the network barely does (+0.01). The dip bet failed in the 2022-23
fall, when beaten-down speculative stocks kept falling, unlike the V-shaped rebounds of 2009 and 2020.

## 2. Learning from normal times only

The production network and ridge, same settings and folds, trained without rows dated in the after-crash state
(by 2026, 99,079 of 407,067 rows). Folds with nothing dropped (1997-2001) reproduced round 7 exactly.

| | B | Trained on normal times |
|---|---|---|
| IC on normal dates | +0.0236 | +0.0211 (gain -0.0025, t -0.51; eras -0.000 / -0.006 / -0.007) |
| IC after crashes | +0.049 | +0.032 |
| Top-20 / top-50 25-session excess | | -0.09 / -0.06 points |

Crash-and-rebound periods teach the models patterns that also help in normal times; removing them hurt both
(2009: +0.086 against -0.023).

## 3. Time Machine (rule B, 2012-2025 starts, round 16's harness; B reproduces round 16 exactly)

| Top 20, 10 bps | B | S | M |
|---|---|---|---|
| Continuous CAGR (SPY 15.0%) | 20.0% | 12.6% | 13.6% |
| Beta | 1.29 | 1.13 | 1.27 |
| Alpha (t) | +2.7% (0.52) | -2.4% (-0.54) | -2.9% (-0.59) |
| Sharpe (SPY 0.93) | 0.77 | 0.60 | 0.60 |
| Max drawdown | -40.8% | -55.5% | -55.3% |
| One-year gap vs B (t) | | -3.5% (-1.27) | -3.1% (-1.30) |

Top 50 looks the same (S -3.5%, t -1.37; M -3.4%, t -1.39; drawdowns -50% / -55% vs -42%). Most of the loss is
2016-2020 (-12% and -9% a year), the 2020 rebound. Removing the linear tilt did not lower the top 20's beta
much: the extreme picks are still volatile stocks. Neither version is worth offering as an option: drawdowns are
worse and Sharpe ratios lower.

## What it means

1. **The observation is right.** About half of the model's measured accuracy comes from betting that beaten-down,
   high-beta stocks rebound, and that pays in a few post-crash years.
2. **It is not a fixable flaw in the usual sense.** Removing the bet leaves normal-year accuracy where it was and
   loses the rebound years. Training without crash periods makes the models worse. On S&P history the bet is a
   large part of what the Time Machine earned.
3. **It is a risk, and probably overstated.** It failed on non-S&P stocks in 2022-23. The S&P history it shines
   in lacks prices for most companies that left the index (only 197 of 497 members of 1997 are priced, 336 of 516
   in 2010), and the bankruptcies among them are exactly the dips that never came back.
4. **Only a different kind of information can raise normal-year accuracy.** That supports the short-sale-volume
   forward test already running and the paid-data options in `bottleneck_2026-10-16.md`.

Limits: reused S&P history except part 1. Part 1 covers five years with one bear market, and it is a sample of
today's listed survivors. The forward record from 2026-10-09 is untouched.
