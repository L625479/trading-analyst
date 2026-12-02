# Round 34 result: forty stocks instead of twenty keep the return with smaller falls

Protocol (written before any simulation): `round34_calmer_protocol.md`. Code: `tools/optimize/calm34.py`; numbers:
`research/round34/` (`results.json`, one file per candidate). Rule B as in rounds 16 and 29; production scores after
the 2026-10-27 refit; prices before 2026-10-09.

## Decision: C3 (forty names) passes the "calmer option" rule; C1 and C2 do not

| | One-year growth 2012-2025 | Gap vs B (t) | 1998-2011 gap | Continuous 2012-2026: growth / volatility / worst fall / beta | 1998-2011 worst fall | Growth per unit of volatility (dev / rep) |
|---|---|---|---|---|---|---|
| B (20 names) | 18.7% | | | 16.6% / 29.8% / -44.3% / 1.30 | -74.8% | 0.55 / 0.35 |
| **C3, 40 names** | 17.9% | -0.67% (-0.87) | +0.32% | 16.9% / 27.0% / **-38.2%** / 1.25 | **-69.6%** | **0.63 / 0.42** |
| C1, skip highest-beta fifth | 15.1% | -2.99% (-1.49) | +1.03% | 14.6% / 24.7% / -34.8% / 1.10 | -68.7% | 0.59 / 0.49 |
| C2, skip most volatile fifth | 13.6% | -4.25% (-1.85) | -0.67% | 10.2% / 22.8% / -35.8% / 1.08 | -69.0% | 0.45 / 0.39 |

The rule: development gap t > -1, replication gap above -1% a year, and in both samples a worst fall at least 5
points shallower with lower volatility. C3 meets all three. C1 and C2 are calmer, but give up too much return since
2016 (C1 -6.2% and -4.5% a year in 2016-2020 and 2021+).

## C3 in more detail

* **One-year gap by era:** +1.3% (2012-2015), -1.8% (2016-2020), -1.2% (2021+). At 25 and 50 bps: -0.76% and -0.89%.
* **Continuous 2012-2026.** The worst fall is 6 points shallower and volatility 3 points lower; beta is 1.25 vs 1.30.
* **Continuous 1998-2011.** The worst fall is 5 points shallower and volatility 3 points lower.
* **Growth per unit of volatility** is higher in both samples.
* **The cost.** About 0.7% a year less one-year growth since 2012, within noise. Twice the names means the extra
  stocks rank lower, so the edge per stock is thinner. In exchange, single-stock noise falls by about half.

## Reading

Most of the rule's risk is market risk (beta 1.25-1.30), which no selection tweak here removes without giving up
return. Forty names remove only the single-stock part. That is smaller, but it was not paid for.

Skipping high-beta stocks (C1) is the bigger risk cut: beta 1.10 and the best risk-adjusted growth in 1998-2011. It
lost return after 2016, when high-beta stocks led. As stated in the protocol, the missing failed companies flatter
high-beta stocks, so C1 is probably understated. It still does not meet the fixed rule.

## Change made

The Time Machine offers forty names as a tested "calmer" choice, opt-in; twenty stays the default.
