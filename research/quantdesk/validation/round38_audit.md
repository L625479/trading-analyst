# Round 38 result: the Time Machine rule has no lead over SPY after market risk once costs are realistic

Protocol (written before any number): `round38_audit_protocol.md`. Code: `tools/optimize/audit38.py`,
`trading/risk_lens.py`; numbers: `research/round38/`. Rule B (sell below 60, check every 10 sessions), ensemble scores,
prices before 2026-10-09, round 12's causal engine with T-bill interest. No new return test; no model changed.

## A. Is the headline distinguishable from luck? Only the part that is just owning stocks

2012-2026 continuous run, daily returns, deflated Sharpe ratio (Bailey-Lopez de Prado 2014) for N independent trials.
V comes from the 19 variants run on this history in rounds 29-36 (sd of the annual Sharpe 0.06, of the active IR 0.10).

| | Sharpe / IR | DSR N=1 | N=19 | N=150 |
|---|---|---|---|---|
| 20 names, excess over T-bills | 0.61 | 0.99 | 0.97 | 0.95 |
| 40 names, excess over T-bills | 0.65 | 0.99 | 0.98 | 0.97 |
| 20 names, active return over SPY | 0.21 | 0.79 | 0.53 | 0.42 |
| 40 names, active return over SPY | 0.22 | 0.80 | 0.55 | 0.43 |
| 20 names, return after removing beta x SPY | -0.01 | 0.49 | 0.23 | 0.15 |
| 40 names, return after removing beta x SPY | 0.00 | 0.50 | 0.24 | 0.16 |

* **SPY's own Sharpe over the same days was 0.83.** The rule's 0.61-0.65 is lower: it earned more than SPY only by
  carrying 1.25-1.30 times SPY's market risk (volatility 27-30% vs about 17%).
* After allowing for that beta, the lead was **-0.2% a year (20 names, t -0.04) and +0.0% (40 names, t 0.00)** at the
  10 bps a side the Time Machine assumes. Deflating cannot make a zero look better.
* 1998-2011 (the replication sample): lead after beta +8.6% (t 2.0) and +9.2% (t 2.8) a year, active IR 0.60 and 0.79,
  DSR 0.94 and 0.99 at N=19. That sample has the most missing failed companies (prices exist for 39-65% of the
  index members), so it is flattered; it is not an independent confirmation.
* The deflation is generous: the 19 variants are highly correlated, and the 250+ model-level looks before round 29 are
  not in V. See `trial_ledger_2026-10-30.md`.

## B. Realistic trading cost: 10 bps a side is optimistic for these stocks

Growth with the same trades at a dearer cost per side (continuous run, 2012-2026 | 1998-2011), SPY 14.98% | 3.55%:

| Cost per side | 20 names CAGR | lead after beta (t) | 40 names CAGR | lead after beta (t) |
|---|---|---|---|---|
| 10 bps (assumed) | 16.55% \| 11.55% | -0.2% (-0.04) \| +8.6% (2.0) | 16.87% \| 12.78% | +0.0% (0.00) \| +9.2% (2.8) |
| 20 bps | 15.23% \| 10.23% | -1.3% (-0.25) \| +7.4% (1.7) | 15.48% \| 11.29% | -1.2% (-0.26) \| +7.8% (2.4) |
| 30 bps | 13.92% \| 8.92% | -2.5% (-0.45) \| +6.2% (1.5) | 14.11% \| 9.82% | -2.4% (-0.52) \| +6.5% (2.0) |
| 50 bps | 11.36% \| 6.36% | -4.7% (-0.87) \| +3.8% (0.9) | 11.43% \| 6.95% | -4.7% (-1.04) \| +3.9% (1.2) |

* The rule turns over about 12 times its equity a year (two-way) and swaps about 230 stocks a year (40 names), so each
  extra 10 bps a side costs about 1.4% a year. Since 2012 the rule falls below SPY on plain growth at about **22-24 bps**.
* **Spreads estimated from daily bars** (Abdi-Ranaldo 2017, primary; Corwin-Schultz 2012, cross-check; trailing 20
  sessions, causal; dollar-weighted over the rule's trades), 2012-2026:

| Half-spread | Stocks the rule traded | Average member (same days) | Median member |
|---|---|---|---|
| Abdi-Ranaldo | 34-38 bps | 24 bps | 13.5 bps |
| Corwin-Schultz | 46-51 bps | 33.5 bps | 31 bps |

  The traded stocks cost **about 1.4-1.6 times the average member** and 2.4-2.8 times the median one. Before 2012 the
  ratio is about 1.0-1.2 (the index was only the S&P 500). Both estimators over-state for liquid stocks and in
  volatile markets, so the levels are upper-leaning and the ratio is the sturdier number. Real quotes were not
  available. Even half the estimate (17-19 bps) is above the 10 bps assumed.
* Decision under the protocol: the estimate exceeds 10 bps by more than 5 bps, so the Time Machine now shows a
  cost note and re-runs the chosen rule at 25 bps (`/api/picks/follow` returns `cost_check`; the card says "Is 10 bps
  a side realistic?"). The default cost was **not** changed.
* The estimated drag (about 3.5% a year at the Abdi-Ranaldo level: 25 bps above the 10 assumed, 1.4% per 10 bps) clears the 1% bar, so the protocol allows one later
  candidate, **E1: when buying, skip the highest-estimated-spread fifth** (Novy-Marx and Velikov 2016). It has not been
  run: it would be another look at spent data (ledger N+1) and waits for the user's go.

## C. Risk lens (built)

Portfolio page, "Risk lens" card; `GET /api/risk?pid=`; `trading/risk_lens.py`; 23 tests in `tests/test_risk_lens.py`.
Volatility with diversification (Ledoit-Wolf), each stock's share of risk (Euler), effective bets by weight / by
risk / principal component, beta and market share of variance, 95% expected shortfall for 1 day and 25 sessions,
five fixed stress replays plus the last 21 sessions, and a screen of top-fifth-scored stocks that would lower the list's
volatility most at a 5% weight. Settings fixed in the protocol; nothing is tuned on returns.

On the open list "My Portfolio" (12 stocks, equal weights, 2026-10-29): volatility 32% (the page's "weighted volatility"
of 42% ignores diversification), beta 1.97, 60% of the variance is the market, 12 stocks carry 8.3 stocks' worth of risk
and 1.3 independent bets; CRWV, MU and WDC are 25% of the money and 51% of the risk. Replaying today's weights, the list
lost 44% in the COVID fall (SPY -34%) and 38% in 2022 (SPY -24%).

## What changes and what does not

* Time Machine: one extra note and one extra simulation per run. Models, rankings, the default rule and cost are untouched.
* Portfolio page: one new card. 
* The forward records (published, stack, stack3, combo, nonsp) are untouched.
