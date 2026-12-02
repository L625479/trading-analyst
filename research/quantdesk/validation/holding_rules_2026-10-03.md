# When to sell the model's picks: holding rules tested as traded (2026-10-03)

**Why this was redone.** You looked at Time machine charts where exiting at the "optimal holding period" (19, 41
or 150 days) gave up most of the later gain. Two things were wrong with how that number was presented:

1. **It was a switching period, not an exit.** It meant "sell what left the top N and buy the new top N every
   k days". Selling and keeping the cash was never the idea, and on average the picks keep beating the
   average stock for more than a year.
2. **It was chosen for risk-adjusted return, not for money.** Return per year was almost the same for any
   period from 2 weeks to a year, so the "optimal" point barely changed how much you'd make.

So this time each holding rule is simulated the way you would actually trade it, and judged by the money it ends with.

Code: `trading/holding.py` (`follow`, `compare_rules`, used by the app) and `tools/holding_practice.py`.
Numbers: `tools/holding_practice.json`.

## Method

From every 5th score day since 2015-10 (500 start days):

1. Put $1 into the model's top N at the next open.
2. Manage it with a rule for one year, trading at the open with 10 (or 25) bps per side on every trade.
3. Compare the money at the end with buy-and-hold of the average S&P 1500 stock from the same day.

Rules are ranked by **typical growth**: the geometric average of (final money ÷ average stock).

| Rule | What it does |
|---|---|
| Keep the first list | never trade (the Time machine's blue line) |
| Switch every k days (21, 41, 63) | sell what left the top N, buy the new names |
| Sell when the score falls below s, check every r days (s 50/60/70/80; r 5/10/21) | sell only the stocks the model has stopped liking; put the money into the best-ranked stocks you don't own |

## Results: ensemble, top 20, 10 bps, one year

| Rule | Typical growth vs average / yr | Mean 1-year gap | Median | Beat the first list | Median days a stock was held |
|---|---|---|---|---|---|
| Sell below 70, check every 5 days | +25.4% | +43.4% | +21.8% | 70% | 30 |
| Sell below 60, check every 5 days | +24.6% | +40.3% | +23.4% | 71% | 35 |
| **Sell below 60, check every 10 days** | **+23.9%** | **+38.1%** | **+19.7%** | **66%** | **42** |
| Sell below 50, check every 10 days | +23.1% | +36.0% | +19.8% | 66% | 52 |
| Sell below 60, check every 21 days | +21.4% | +31.0% | +20.5% | 68% | 63 |
| Switch every 21 days | +19.8% | +30.3% | +18.2% | 62% | 21 |
| Switch every 63 days | +19.1% | +27.4% | +17.5% | 62% | 63 |
| Switch every 41 days (the earlier "optimum") | +18.1% | +26.2% | +17.9% | 59% | 41 |
| **Keep the first list** | **+14.3%** | **+21.5%** | **+11.7%** | — | 252 |

* **Keeping the first list is the weakest rule**, and switching on a fixed calendar is in between.
* **Selling only what the model has stopped liking** comes out best: winners it still likes are kept, and losers it has
  given up on are dropped.
* **The same ordering holds** for top 10 and top 30, at 25 bps, over 2- and 3-year horizons (where the margin grows),
  and for every model (neural net, ridge, learning-to-rank, LightGBM).

**Out of sample.** For each year, the rule was chosen using only start days whose year had ended at least a
year earlier, then tested in that year. Average log growth vs the average stock per year:

| | Rule chosen from earlier years | Fixed: sell below 60, check every 10 days | Switch every 41 days | Keep the first list |
|---|---|---|---|---|
| ensemble top 10 | 0.273 | 0.256 | 0.217 | 0.181 |
| ensemble top 20 | 0.210 | **0.231** | 0.176 | 0.140 |
| ensemble top 30 | 0.179 | **0.190** | 0.146 | 0.114 |
| ensemble top 20, 25 bps | 0.200 | **0.218** | 0.159 | 0.137 |
| neural net top 20 | 0.207 | 0.201 | 0.160 | 0.134 |
| ridge top 20 | 0.188 | **0.201** | 0.152 | 0.146 |
| learning-to-rank top 20 | 0.169 | **0.179** | 0.150 | 0.152 |
| LightGBM top 20 | 0.195 | 0.190 | 0.184 | 0.148 |

Re-picking the "best" rule every year does no better than one fixed rule. The app therefore recommends a fixed rule:
**every 10 trading days, sell any stock whose score has fallen below 60 and buy the best-ranked stocks you don't own.**
It is near the top everywhere and needs a check only every two weeks.

**Where holding the first list won:** start days in 2017 and 2021, when the stocks bought kept rising long after
the model had moved on. Your three examples start on 2021-03-22 and end 2024-05-31, so they are in exactly that case.
For the ensemble's top 20 over that window: first list held +125%, the rule +54%. Run from the same date to
2026-10-01, the rule ends ahead (3.7× vs 2.2×).

**From every quarter, 2016–2025, to 2026-10-01** (ensemble top 20, 10 bps): the rule ended with more money than
the first list held from **36 of 40** start dates, with a median of 1.8× as much. The exceptions were 2021-07,
2022-04, 2025-01 and 2025-04.

## Caveats

* **The level is not believable; the comparison is.** From 2016 the simulated rule grows $1 to 20–40×. The
  universe is today's S&P 1500, so companies that collapsed and were dropped never appear. That flatters
  a strategy that keeps buying beaten-down, volatile stocks most of all.
* **The same rule run on a no-model score (60-day volatility) gets almost the same typical growth**: +22.8% vs +23.4%
  for the model; holding the first list +18.9% vs +14.6%. Refreshing the list is what helps, and in this data the
  money mostly follows the volatile-stock tilt. The model's own edge shows up in its ranking (style-neutral IC 0.020,
  t 4.1), not as extra money over that tilt.
* Costs are a flat 10 bps per side. The recommended rule sells and replaces about 60 stocks a year in a 20-stock list (2–3 per check). At
  25 bps the ordering is unchanged.

## How to use it

1. Buy the top N (say 20) from the Overview, equal amounts.
2. Every 2 weeks, after the morning update, look up each holding's score. Sell those below 60 at the open, and buy the
   best-ranked stocks you don't own with the money, so you hold N again.
3. Don't sell a stock just because a number of days has passed. A typical stock ends up held about 2 months; ones the
   model keeps liking stay longer.

The Time machine replays any rule on any date (the green line, a trade log, and what you would hold at the end). Its
"How long to hold, and when to sell" card shows the full comparison for the chosen model, list size and cost.
