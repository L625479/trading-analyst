# Round 27 result: changes in institutional ownership breadth do not predict the month

Protocol (written before any download or result): `round27_institutions_protocol.md`. Code:
`tools/optimize/inst27.py`. Data: all 54 SEC Form 13F data sets (2013-Q2 to the 2026 June-August posting, 3.05 GB)
and 328 SEC fails-to-deliver files 2013-2026 (0.42 GB) for the CUSIP -> ticker map, in `research/round27/raw_*`.
Built: 62,109 CUSIP-symbol spans; holder pairs from about 4,000-8,400 on-time original holdings reports a quarter;
52 quarterly breadth changes 2013-09 to 2026-06 (2,700-8,300 continuing filers each). Numbers:
`research/round27/results.json`, per-date parquets. Production unchanged.

## Decision: evidence bar not met; nothing proposed

| Change in breadth (higher = good), 25-session IC | S&P members 2014-2026 | Non-S&P 2021-11..2026-08 |
|---|---|---|
| IC (t) | +0.0045 (0.47) | +0.0033 (0.39) |
| Eras / years | 2014-15 +0.030, 2016-20 -0.002, 2021+ +0.001 | 2021 -0.055 ... 2025 +0.027, 2026 -0.021 |
| Part not explained by ensemble, short volume and issuance | +0.0047 (t 0.54) | +0.0083 (t 0.99) |
| 63-session IC | +0.0074 (t 0.50) | |
| Coverage | 98% | 97% |
| Correlation with ensemble / short volume / issuance / volatility | 0.09 / 0.08 / -0.07 / -0.09 | -0.01 / 0.03 / -0.09 / -0.02 |

The mapping covered almost every stock, so this is a real null, not a data gap. Breadth helped in 2014-2015 and
then stopped: consistent with an effect published in 2002 that the market has since absorbed, and with quarterly
data that is 1.5 to 4.5 months old when used for a one-month horizon.

Notes: when the 45-day deadline falls on a weekend or holiday, filers may legally file a day or two later; those
reports are excluded by the protocol's strict rule, which only shrinks the set of continuing filers in some
December quarters (no look-ahead). The raw files (2.8 GB) are kept for possible future 13F questions (ownership
level, concentration); they can be deleted to free disk space.
