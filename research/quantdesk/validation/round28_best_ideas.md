# Round 28 result: managers' "best ideas" add nothing

Protocol (written before any signal was computed): `round28_best_ideas_protocol.md`. Code: `tools/optimize/best28.py`.
Data: round 27's 13F files (no new download); positions with values per manager and period; 1,800-5,200 qualifying
managers (20-300 stocks) a quarter; 1,000-1,900 stocks are someone's top-3 overweight. Numbers:
`research/round28/results.json`, per-date parquets. Production unchanged.

## Decision: evidence bar not met; nothing proposed

| Share of managers with the stock among their 3 largest overweights | S&P members 2014-2026 | Non-S&P 2021-11..2026-08 |
|---|---|---|
| 25-session IC (t) | +0.0069 (0.69) | +0.0520 (6.30) |
| Eras / years | 2014-15 +0.023, 2016-20 -0.003, 2021+ +0.010 | every year positive |
| Part not explained by ensemble, short volume and issuance | +0.0041 (t 0.45) | +0.0200 (t 2.92) |
| Continuous conviction version | +0.0059 (t 0.58) | +0.0794 (t 7.25) |
| Share of stocks that are someone's best idea | 76% | 39% |
| Correlation with volatility | -0.24 | -0.26 |

## Exploratory check (not in the protocol)

On non-S&P stocks, removing volatility, beta, 1- and 3-month returns, 12-1 momentum, distance from the 1-year high and
size leaves **-0.0073 (t -1.34)**: the strong non-S&P number was entirely a size and calm-stock effect (managers'
best ideas there are bigger companies, correlation with size 0.42), which paid in 2021-2026 when speculative small
caps collapsed. Best ideas carry no independent information in either sample.

## A pattern across rounds 23-28

Several "quality" signals look strong on non-S&P stocks in 2021-2026 (10-K text similarity, share issuance, best
ideas) because that sample is one period in which small, volatile, diluting companies collapsed. After controls for
size and volatility, text similarity (+0.027, t 3.3) and issuance (+0.036, t 4.2) kept part of their strength;
best ideas kept none. Non-S&P results from this single regime need that control before they mean anything.
