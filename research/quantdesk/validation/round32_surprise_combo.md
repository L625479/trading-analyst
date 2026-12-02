# Round 32 result: adding the earnings surprise makes the scores no better (S&P) or worse (other US)

Protocol (written before any combined score was computed): `round32_surprise_combo_protocol.md`. Code:
`tools/optimize/combo32.py`; numbers: `research/round32/results.json` and the per-date files. Production unchanged.

## Decision: nothing passed; no new forward record

| | Score alone, IC (t) | With surprise, IC (t) | Gain (t) |
|---|---|---|---|
| S&P members 2013-2026: COMBO (ensemble + short volume + issuance) | +0.0311 (5.08) | +0.0310 (5.10) | -0.0001 (-0.06) |
| Other US 2021-11..2026-08: NONSP (issuance + 10-K similarity) | +0.0653 (5.23) | +0.0560 (4.73) | **-0.0093 (-2.62)** |

S&P gain by era: +0.0017 (2013-2015), -0.0043 (2016-2020), +0.0026 (2021+). Other US: worse in every year after 2021.

The surprise's IC on its own is about 0.01, against 0.031 and 0.065 for the scores it joins. With an equal weight,
what it adds is outweighed by the noise it brings. A smaller weight might do better, but choosing one on this data is
exactly the tuning the protocol rules out. Round 19's evidence-weighted stack also failed.

## The Time Machine (in-sample, descriptive)

Rule B, top 20, 161 one-year portfolios started every 4th weekly score day, 2013-01 to 2025-09, plus one continuous
portfolio.

| Ranking | One-year growth (geometric) | Continuous growth | Worst fall | Beta | Volatility |
|---|---|---|---|---|---|
| Ensemble (today's main score) | 17.3% | 17.0% | -44.3% | 1.30 | 30.3% |
| COMBO (in forward test) | 17.9% | 17.9% | -39.8% | 1.10 | 21.9% |
| COMBO + surprise | 17.6% | 15.8% | -46.9% | 1.16 | 23.6% |

COMBO vs the ensemble: +0.55% a year (t 0.20), ahead in 55% of starts. Its one-year gap was +7.2% in 2013-2015,
-3.7% in 2016-2020 and +1.0% in 2021+. Its continuous portfolio had less market risk (beta 1.10), about 8 points less
volatility and a shallower worst fall. That is a hint, not evidence: COMBO's parts were chosen on this history, and
its forward record (from 2026-10-09) is what will decide.

## A data problem found and fixed on the way

Round 31's S&P frame had no short-volume values: the flow file's weekly dates sit one session off. The first run of
this round therefore tested a COMBO without short volume (gain -0.0001, t -0.02; kept in
`research/round32/before_short_fix/`). After the fix (latest value on or before the score day, coverage 92%), the
numbers above were re-run. Round 31's correction note gives the effect on its controls; its decision is unchanged.
