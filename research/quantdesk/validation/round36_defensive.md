# Round 36 result: no timing rule beats simply holding some T-bills; a T-bill share is added as a risk dial

Protocol (written before any simulation): `round36_defensive_protocol.md`. Code: `tools/optimize/calm36.py` (the
test) and `tools/optimize/cashmix36.py` (the descriptive price list); numbers: `research/round36/`. Forty names,
equal weights restored at every check (D1), cash earning the 13-week T-bill yield. The user's budget: "Up to ~2%/yr"
for falls at least 8 points shallower in both periods.

## Decision: no candidate passes

| | Cost vs D1, one-year, 2012-25 (t) / 1998-2011 | Worst fall 2012-26 / 1998-2011 | Continuous growth 2012-26: rule vs static mix at the same average exposure |
|---|---|---|---|
| D1 (fully invested) | | -37.8% / -69.5% | 17.4% |
| G1 trend exit (SPY below its 200-session average: no stocks) | -6.8% (-3.46) / -2.8% | -34.1% / -36.7% | 10.4% vs 15.5% |
| G2 half trend exit | -3.1% (-3.38) / -0.8% | -28.0% / -52.8% | 13.8% vs 16.4% |
| G3 half-strength turbulence rule (informed by round 35) | -2.3% (-2.28) / -0.6% | -29.9% / -57.1% | 15.0% vs 16.5% |
| G4 turbulence rule only in a downtrend | -3.6% (-2.62) / -1.5% | -29.5% / -49.7% | 13.4% vs 16.5% |

* **Cost.** Every rule cost more than 2% a year since 2012.
* **Smaller losses.** G2 and G4 cut the worst fall enough in both periods; G3 missed the 8-point mark by 0.1 point
  in 2012-2026.
* **Better than holding cash.** None. In 2012-2026 each grew 1.5-5 points a year less than simply holding its own
  average share in T-bills all the time. In 1998-2011, G2 did beat its static mix (12.6% vs 12.2%, with a fall of
  -53% vs -61%).

The timing rules help in slow bear markets (2000-2002, 2008). They hurt in fast crashes and rebounds (2018, 2020,
2022). In those they sell after most of the fall and buy back after much of the rebound.

## The price of a fixed T-bill share (descriptive)

Forty names, rebalanced at every check:

| Stocks / T-bills | One-year growth 2012-25 / 1998-2011 | Worst fall 2012-26 / 1998-2011 | Volatility 2012-26 |
|---|---|---|---|
| 100 / 0 | 18.2% / 12.7% | -37.8% / -69.5% | 27.3% |
| 90 / 10 | 16.8% / 12.0% | -34.5% / -64.9% | 24.5% |
| 80 / 20 | 15.3% / 11.2% | -31.0% / -59.8% | 21.8% |
| 70 / 30 | 13.8% / 10.4% | -27.5% / -54.1% | 19.0% |

The 2012-2026 worst fall is the four-week crash of 2020-02-20 to 2020-03-18. In 2012-2026 each 10% in T-bills cost
about 1.4% a year and took about 3.5 points off that fall. The user's target (8 points for at most 2%) is not
reachable by any rule tested: a fixed share needs about 23% in T-bills (cost about 3.3% a year since 2012, 1.6% in
1998-2011). The timing rules that come close cost as much or more and do worse than the fixed share.

## Change made: a "Keep in T-bills" setting in the Time Machine

* The "Follow the rule" settings offer None / 10% / 20% / 30% in T-bills, original rule only.
* The stocks are restored to their share at every check, and the T-bill part earns the yield.
* "vs original rule" shows what the share cost on the chosen dates; a note gives the price list above.
* Uninvested cash now earns the T-bill yield in every Time Machine run. This barely changes the default rule, which
  holds about 0.4% cash.
* The yield (`^IRX`) is refreshed by each update into `~/.cache/trading_system/tbill.parquet` (`trading/rates.py`),
  seeded from round 35's download.

This is a risk dial with a known price, not an improvement that beats the market.
