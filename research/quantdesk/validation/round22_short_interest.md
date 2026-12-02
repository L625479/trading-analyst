# Round 22 result: short interest predicts S&P stocks but did not replicate on non-S&P stocks

Protocol (written before computing any signal): `round22_short_interest_protocol.md`. Code:
`tools/optimize/si22.py`. Data: 128 FINRA files 2021-06-15..2026-09-30 in `research/si22/raw` (245 MB, downloaded
with the user's approval). Numbers: `research/si22/results.json` and per-date parquets. Production unchanged.

## Decision: evidence bar not met, so no forward record is proposed

| Days to cover (low is good), 25-session rank IC | S&P members 2021-07..2026-08 | Non-S&P 2021-11..2026-08 |
|---|---|---|
| IC (t) | **+0.0251 (2.91)** | +0.0096 (0.76) |
| To 2023 / 2024 on | +0.025 / +0.025 | +0.037 / **-0.013** |
| Part not explained by the ensemble and short volume | +0.020 (t 2.75) | +0.007 (t 0.60) |
| Correlation with the ensemble / with short volume | 0.03 / 0.40 | -0.05 / 0.30 |
| Coverage of the stocks | 99% | 95% |
| Ensemble IC, same dates | +0.031 (t 3.09) | -0.004 |
| Short volume IC | +0.018 (t 2.34) | +0.016 (t 2.50) |
| Three-signal score minus two-signal stack | +0.0034 (t 0.77) | +0.0016 (t 0.23) |

The rule needed t >= 2.0 and both halves positive in each sample. It holds on S&P members: the strongest single
free non-price signal this project has found there, as large as the price model, steady in both halves, and
nearly independent of it. It fails on non-S&P stocks, where heavily shorted small stocks did well from 2024
(squeezes are a known risk in small, heavily shorted names). The change in short interest predicts nothing.

## Reading

* Adding it to the two-signal stack raised S&P IC from 0.032 to 0.035 (t 0.77 for the difference): the expected
  size of a real gain, too small to prove in five years.
* By the rule written beforehand nothing is proposed. Using it on S&P stocks only would be a choice made after
  seeing the non-S&P result. The only honest way to do that is a new forward record judged from its start
  date, a decision for the user.
* Limits: five years with one bear market; FINRA's archive files may include later revisions; the 10-session
  publication lag is an assumption (FINRA publishes about 7 business days after settlement).
