# Round 51: day-trading strategy search (2026-11-28 to 29)

Protocol: `round51_protocol.md`. Approach log: `research/round51/log.md`. Results page:
`research/round51/report/index.html` (`python -m tools.optimize.day51_report`).

## Bottom line

* **Momentum does not hold intraday.** In US stocks the opening gap reverses over the session. The Fama-MacBeth
  slope of open-to-close on gap is -0.17 (t -26) in 2003-15 and -0.066 (t -8) in 2016-26. Index ETFs show no robust
  continuation. Hourly bars 2024-26: the first hour slightly reverses and the last half-hour reverses the day.
* **No strategy met all four gates out of sample.** The gates are CAGR >= 20%, Sharpe >= 1.2, win >= 70%, and
  >= 300 trades with t >= 2. Four iterations covered 8,155 configurations across 14 mechanism families.
* **The best candidate is R4B-U1**, an oversold index gap-down bounce in 3x funds with a breadth trigger. It
  passes every gate on 2016-2026 (CAGR 22.2%, Sharpe 1.45, win 85%, 347 trades, t 4.2), but that data was used to
  build it. On never-seen 2003-2015 (synthetic 3x funds, calibrated) it made CAGR 4.2%, Sharpe 0.26, max DD -43%;
  2010-15 was about zero. Whole 2003-26: CAGR 12.0%, Sharpe 0.68. Forward hold-out (35 sessions): 9 trades,
  8 wins, +45 bp mean. Status: **a hypothesis to paper-trade, not a validated strategy.**

## Step 1 (momentum test)
See the protocol verdict rule. Splits:
* The fade is strongest in low-ATR% names (slope -0.27 design / -0.13 test), low dollar volume, and low
  prior-day relative volume. It is weakest with prior-day RV >= 2 (t -1.9 in test).
* It is stronger on high-VIX days.
* It is symmetric for gap-ups and gap-downs.
* It shrank about 2/3 after 2015: era slopes are -0.21, -0.13, -0.05 and -0.08.

## Iterations (detail in research/round51/log.md)

| It. | Approach | Configs | Chosen on | Out-of-sample result |
|---|---|---|---|---|
| 1 | V1-V5: gap fade, ETF gap-and-go, in-play momentum, RSI(2) limit dip, half-fill target | 5 | literature | all fail (2016-26) |
| 2 | F1 low-vol 1-ATR gap fade + 0.5 ATR target | 85 | 2003-15 | design Sharpe 2.3-2.6, test -0.3 to -0.7 |
| 2 | F2 ETF-only / F3 oversold setups / F4 hourly ORB, VWAP, first hour | 718 | 2003-15 / 2024-25H1 | all fail |
| 3 | W3 walk-forward selector; R3S VIX-jump stock fades; R3E index bounce | 2,579 | causal / 2016-20 | only R3E-A positive in 2021-26 (win 82.6%, +23.9 bp, t 2.24, Sharpe 0.41) |
| 4 | A sizing/exits; B breadth + 3x funds; C extra legs | 4,253 | 2016-26 (seen) | R4B-U1 passes on dev, fails 2003-15 validation |

Ledger: N 515 -> 8,155 (Bonferroni t about 4.5). Review fixes during the round:
* a "$5 price" filter tested on split-adjusted closes (look-ahead), removed;
* trade counts inflated by fund ladders and split exits, now judged on independent bets;
* reliance on raw versus dividend-adjusted indicators, checked both ways.

## Why the gates conflict
On daily bars, a >= 70% win rate needs a small target and no stop. That pays only with about 20 bp or more of
open-to-close drift. After 2015 that drift appears only on oversold-index stress mornings, about 15-20 a year. The
idle days cap Sharpe, and 20% CAGR then needs 3x funds (6x underlying on single-index days). The 2003-15
stock-level fade (gross +36 bp) fell to +3 bp. The index bounce is regime dependent: positive in 2003-09 and 2016-26,
zero in 2010-15.

## Unverified
* Whether Firstrade lets a Taipei account trade 3x ETFs, and the leveraged-ETF margin.
* Exact VWAP / intraday interval availability on Firstrade charts.
* Real fills right after the open. The reviewers found that +10 bp of entry slippage cuts 2021-26 Sharpe to
  about 1.1.

## Amendment 2026-11-29: average net return per trade replaces CAGR (user request)

| R4B-U1 (3x funds), avg net return / trade | mean (1x cost) | mean (1.5x cost) | t | win | trades | Sharpe |
|---|---|---|---|---|---|---|
| 2016-26 development | +49.7 bp | +46.9 bp | 4.30 | 85.0% | 347 | 1.45 |
| 2016-20 | +50.1 bp | +47.2 bp | 2.62 | 84.6% | 130 | 1.46 |
| 2021-26 | +49.5 bp | +46.6 bp | 3.41 | 85.3% | 217 | 1.46 |
| 2003-15 validation | +25.3 bp | +20.9 bp | 1.46 | 82.9% | 409 | 0.26 |
| 2003-09 | +43.8 bp | +38.7 bp | 1.68 | 84.0% | 194 | 0.42 |
| 2010-15 | +8.6 bp | +4.8 bp | 0.38 | 81.9% | 215 | 0.05 |
| Hold-out 2026-10-09..11-27 | +45.3 bp | | | 8/9 | 9 | |

Under G1' (mean > 0 with t >= 2), R4B-U1 passes all gates on development data. On 2003-15 the mean stays positive
(+25 bp) but is not significant (t 1.46), and Sharpe 0.26 still fails G2.

## Iteration 5 (2026-11-29): Sharpe dropped, target >= +1% net per trade
Searches on 2016-26 (P1 3x stress basket, 2,780 configs; P2 stocks on stress mornings, 8,432 configs; ledger
N 19,367). Lead candidate **R5P1-A** (rules on the results page, section 7):
| R5P1-A | mean/trade | 1.5x costs | win | trades | t |
|---|---|---|---|---|---|
| 2016-26 real funds (built here) | +139 bp | +136 | 76.8% | 518 | 4.46 |
| 2003-15 synthetic (second look) | +122 bp | +117 | 76.4% | 518 | 2.77 |
| 2010-15 real funds | +98 bp | +93 | 72.1% | 172 | 1.82 |
| Hold-out 2026-10-09..11-27 | -283 bp | -287 | 41.2% | 17 | -1.42 |
Over all 1,053 trades: +124 bp mean, 76% wins. In 1x-index terms that is about +40 bp; the 3x funds make it 1%.
There are about 11 trading mornings a year, no stop, and the worst trade was -28.7%. The hold-out is one selloff
(5 mornings) and too small to judge, but it shows the tail risk. Status: closest so far to the user's gates; not
proven.

## Iteration 6 (2026-11-29): stop-loss test on R5P1-A
Nine stops were tested (multiples of the target distance, and 5/8/12/20%). None improves the strategy. Tight stops
cut the worst trade to -5..-8% but turn the mean to about 0 bp (daily bars) or at most +50..+67 bp (2024-26 hourly
re-check). Wide stops do nothing on 2016-26 and cost 50-80 bp in 2010-15. Recommendation: no stop. Hold notional at
1x or less; at 1x the worst morning was about -9% (2016-26) and about -14% (2010-15). Details in
research/round51/log.md and section 8 of the results page.

## Paper record (from 2026-11-29)
R5P1-A is paper-tracked at 1x size by `trading/r5p1a.py` in the daily update. Protocol:
`forward_r5p1a_protocol_2026-11-29.md`. Files: `data/published_r5p1a/`. The record is judged on live sessions after
2026-11-29. The backfilled hold-out on official daily bars is -359 bp per trade (17 trades, 5 mornings). `record.json`
also carries the next session's watch list: which indices are armed, their trigger prices, the fear filter, and the
funds to buy.

## Iteration 7 (2026-11-30): audit, fixes and maximin optimization (user request)
Final rule **R7**, written in Traditional Chinese on the results page, section 9:
* universe UPRO TQQQ TNA UDOW TECL FAS SOXL LABU (rule: $50M a day);
* R4B-U1 trigger, plus yesterday's VIX >= 1.03 x SMA30;
* buy each fund whose underlying has ATR(14)% >= 2.25%;
* target at fund open x (1 + 3 x 0.35 x ATR_u/open_u), otherwise the close; no stop;
* 25% of equity per fund (cap 2x);
* OTO by 09:32, CLO at 15:35.
Under strict per-fund costs, the worst sub-period mean is +141 bp (R5P1_A: +72); all 2003-2026: +179 bp, win 80%,
t 6.4, about 9 mornings a year. Book: CAGR 15.3%, max DD -12.7%. Hold-out: -325 bp on 16 trades. The overfit
review rates the gain not robust (it depends on 2020/2022), so plan on about +65..+130 bp.
