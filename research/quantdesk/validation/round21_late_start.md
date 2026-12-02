# Rounds 21 and 21b result: starting later does not remove the bias, and skipping the worst fifth is too small

Protocols (written before any result): `round21_late_start_protocol.md`, `round21_avoid_worst_protocol.md`.
Code: `tools/optimize/late21.py`, `tools/optimize/core21.py`. Numbers: `research/late21/`. Production unchanged.

## Survivorship in numbers (S&P 500 members with prices, at mid-year)

| 1997 | 2001 | 2005 | 2010 | 2016 | 2021 | 2024 | 2026 |
|---|---|---|---|---|---|---|---|
| 40% | 49% | 53% | 65% | 77% | 89% | 96% | 99% |

Each year back loses about 2% (takeovers, failures, and renamed tickers). The gap is not only an early-years
problem: it grows with the distance from today.

## Round 21: train only on later years (decision: FAIL, production stays on all history)

Judged on the least-biased samples: S&P members 2021-2026 (89-99% priced) and the round 20 non-S&P stocks.

| | All history (B) | From 2010 | From 2016 |
|---|---|---|---|
| S&P IC 2021-2026 | +0.034 (t 3.06) | +0.021 (gain -0.013, t -1.63) | +0.016 (gain -0.019, t -2.04) |
| Non-S&P IC | -0.004 | -0.021 (gain t -2.12) | -0.044 (gain t -3.41) |
| Lean on last month's losers | +0.27 | +0.20 | +0.26 |
| Lean on volatile stocks | +0.01 | +0.06 | +0.14 |
| S&P top-20 / top-50 excess per 25 sessions | +0.59% / +0.64% | +1.40% / +0.87% | +1.31% / +0.89% |

Shorter training did not lower the dip lean and raised the lean on volatile stocks. The years after 2010 or
2016 hold fewer, more similar episodes (2020 dominates), so the models fit those. Their top 20 happened to do
better in 2021-2026, but the ranking as a whole was worse and fell apart on non-S&P stocks. **Early data is
biased, but it still carries useful information; dropping it costs more than the bias it removes.** The bias is
best handled when reading results: trust 2016+ and especially 2021+ more, and treat the forward record from
2026-10-09 (which keeps every stock, including future failures) as the clean test.

## Round 21b: hold the index, skip the model's worst fifth (decision: FAIL)

| Equal weight, 10 bps a side | Net excess over all members per 25 sessions | t | Excess a year | Tracking error |
|---|---|---|---|---|
| Skip worst fifth, S&P 1997-2026 | +0.034% | 1.56 | +0.28% | 1.6% |
| Skip worst fifth, S&P 2021-2026 | +0.053% | 1.41 | +0.19% | 1.4% |
| Skip worst fifth, non-S&P 2021-2026 | +0.081% | 1.29 | +0.78% | 2.0% |
| Skip worst tenth, non-S&P (reported only) | +0.099% | 2.10 | +1.01% | 1.6% |

The worst fifth does lag (-0.27% per 25 sessions on S&P; -0.50% on non-S&P), but the score changes so often
that a third of the excluded set turns over each month, and costs take half of the gain. Positive in every era,
but far from t 3.0. On non-S&P stocks the model's only usable information is which stocks to avoid (the worst
tenth lagged by 1.1% per 25 sessions).
