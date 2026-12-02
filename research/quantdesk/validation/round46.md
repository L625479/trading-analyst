# Round 46 result: 20% a year over 2006-2025 is reachable only with ~2x leverage on stocks, bonds and gold, not by prediction

Protocol: `round46_protocol.md`. It holds the main protocol plus amendments 1-5, and each was written before its
iteration was run. The sha256 of every version and the times are in `research/round46/protocol_hash.txt`.

| What | Where |
|---|---|
| Code | `tools/optimize/swing46.py` (`run`, `check`, `diagnose`, `sensitivity`) |
| Tests | `tests/test_swing46.py` (24) |
| Outputs | `research/round46/` (`summary.json`, `daily.csv`, `diagnose_iter5.json`, `sensitivity_iter5.json`, `leak_check.json`, `audit_raw.json`, `design_panel.json`) |
| Site | the "Round 46: 20% search" page of `QuantDesk.command` |

Prices before 2026-10-09 only. Nothing in production changed.

## Decision

| | CAGR 2006-2025 | Verdict |
|---|---|---|
| **MS4, the walk-forward headline**: each January it picks, among all 31 variants, the one with the best CAGR from 1998 to the previous December | **16.9%** | **Target not met** (SPY 10.9%) |
| **RPTG5R**, the best realistic recipe (chosen after seeing 2006-2025) | **20.0%** | **Target met by exposure, not skill** |

The user's target is met only by a recipe whose ingredients (gold, about 2x leverage) were chosen with knowledge of
these 20 years. It passes every robustness gate. It fails the skill test that counts all 435 looks at this history.

## The trading logics and their rules (all fixed in advance)

The timing contract applies to every logic: the signal is computed at the close of t; SPY and stocks trade at the
open of t+1; funds and ETFs trade at the close of t+1. Idle cash earns ^IRX. Borrowing costs ^IRX + 0.5% (+1.0% in the
realistic variants).

The market regime is set at the close:
* S1, calm uptrend: SPY above its 200-session mean, and VIX below the 67th percentile of all VIX closes since 1990.
* S2, stressed uptrend: SPY above its 200-session mean, and VIX at or above that percentile.
* S3, downtrend: SPY below its 200-session mean.
* A new state counts only after 3 consecutive closes.

| Id | Logic | Rule |
|---|---|---|
| TR | Trend | SPY in S1/S2, T-bills in S3 |
| MR | Index dip (high win rate) | Buy SPY when it is above its 200-session mean and RSI(2) < 10. Sell after a close above the 5-session mean, or after 10 sessions. |
| TOM | Turn of month | Hold SPY from the last session of the month to the 3rd session of the next |
| DEF | Trend-filtered Treasuries | Hold long Treasuries while their 126-session return beats T-bills |
| MOM | Stock relative strength | Top of 500 liquid members by risk-adjusted 126-session return (to t-5), above the 50-session mean. 20 slots, hold 15. |
| CR | Stock oversold | 5-session loss / ATR, liquid members, 20 slots, hold 5 |
| ENS | Model-picked stocks | The production ensemble's walk-forward top picks. 40 slots, hold 25. |
| L2X | Regime leverage | SPY 2x in S1, 1x in S2, 0 in S3 |
| VTP / VT | Volatility target | SPY exposure = 19.62% / 21-session vol, capped at 2. VT is gated by the regime. |
| RP / RPC | Risk parity | SPY + long Treasuries in inverse-volatility weights, scaled to 19.62% vol (legs <= 2x, gross <= 3x). RPC drops bonds while their correlation with SPY is positive. |
| RPT / RPTM | Trend risk parity | RP, but each leg only while its own trend is up (SPY: S1/S2; bonds: DEF's rule). RPTM adds MR's dip trade as +1x SPY. |
| RPTG | + gold | RPTM plus a GLD leg on DEF's trend rule |
| RPTG5R | Realistic RPTG | Five overlapping weekly tranches; TLT; every leg trades at the next close at 2 bps a side; financing ^IRX + 1% |
| CF, C1U/C1L, MS-MS4 | Combinations | CF is a fixed regime map. C1 is a walk-forward learned map (a challenger needs paired t >= 2). MS is a walk-forward meta-selector. |

## Every variant (2006-2025, net)

Alpha is against SPY + long bonds + gold, Newey-West t in brackets. Gates are the 9 of amendment 5.

| Iter. | Variant | CAGR | Sharpe | Worst fall | 2006-15 / 2016-25 | Alpha (t) | Gates | Verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | TR | 9.1% | 0.65 | -20% | 6.2% / 12.0% | +3.6% (1.82) | 2/9 | not met |
| 1 | MR | 4.5% | 0.47 | -15% | 3.7% / 5.2% | +1.9% (1.57) | 2/9 | not met |
| 1 | TOM | 2.5% | 0.15 | -22% | 0.9% / 4.2% | -0.7% (-0.47) | 2/9 | not met |
| 1 | DEF | 2.9% | 0.17 | -23% | 4.3% / 1.4% | +1.1% (0.81) | 1/9 | not met |
| 1 | MOM | 3.2% | 0.18 | -62% | -2.5% / 9.2% | -5.7% (-2.02) | 1/9 | not met |
| 1 | CR | -11.4% | -0.47 | -93% | -14.9% / -7.9% | -22.0% (-8.25) | 0/9 | not met |
| 1 | L2X | 13.1% | 0.62 | -31% | 8.9% / 17.5% | +5.9% (1.65) | 2/9 | not met |
| 1 | L2X+MR | 14.1% | 0.64 | -32% | 9.3% / 19.1% | +6.6% (1.77) | 2/9 | not met |
| 1 | L2X+MR+TOM | 14.2% | 0.62 | -39% | 7.4% / 21.5% | +5.7% (1.62) | 2/9 | not met |
| 1 | CF | 14.6% | 0.63 | -43% | 7.5% / 22.2% | +6.3% (1.73) | 2/9 | not met |
| 1 | C1U | 9.5% | 0.68 | -19% | 6.9% / 12.1% | +4.0% (2.00) | 2/9 | not met |
| 1 | C1L | 8.5% | 0.52 | -32% | 6.9% / 10.2% | +2.8% (1.01) | 2/9 | not met |
| 2 | VTP | 14.4% | 0.68 | -43% | 10.7% / 18.2% | +4.1% (1.90) | 2/9 | not met |
| 2 | VT | 12.3% | 0.65 | -23% | 8.2% / 16.7% | +5.6% (1.85) | 2/9 | not met |
| 2 | CFV | 14.4% | 0.65 | -41% | 8.0% / 21.1% | +6.3% (1.90) | 2/9 | not met |
| 3 | RP | 16.0% | 0.76 | -45% | 19.9% / 12.3% | +4.1% (2.26) | 4/9 | not met |
| 3 | RPC | 16.2% | 0.76 | -44% | 18.4% / 14.0% | +4.5% (1.94) | 3/9 | not met |
| 3 | ENS | 6.8% | 0.32 | -72% | 5.3% / 8.4% | -4.7% (-1.38) | 1/9 | not met |
| 3 | ENSV | 1.6% | 0.09 | -52% | 3.5% / -0.3% | -3.7% (-1.01) | 0/9 | not met |
| 3 | MS | 13.1% | 0.62 | -45% | 14.0% / 12.3% | +1.6% (0.64) | 2/9 | not met |
| 4 | RPT | 13.6% | 0.69 | -29% | 13.2% / 14.1% | +6.6% (2.08) | 3/9 | not met |
| 4 | RPTM | 15.6% | 0.76 | -29% | 15.0% / 16.2% | +8.1% (2.49) | 5/9 | not met |
| 4 | MS2 | 13.1% | 0.62 | -45% | 14.0% / 12.3% | +1.6% (0.64) | 2/9 | not met |
| 5 | RPTG | 21.4% | 0.97 | -29% | 20.8% / 22.0% | +9.9% (3.01) | 8/9 | met by exposure |
| 5 | RPTMK | 15.2% | 0.70 | -33% | 14.3% / 16.2% | +7.4% (2.15) | 3/9 | not met |
| 5 | RPTGK | 22.7% | 0.89 | -35% | 21.7% / 23.7% | +9.8% (2.53) | 8/9 | met by exposure |
| 5 | MS3 | 15.9% | 0.73 | -45% | 13.8% / 18.0% | +4.0% (1.32) | 3/9 | not met |
| 6 | RPTG5 | 20.3% | 0.93 | -31% | 19.4% / 21.3% | +9.1% (2.82) | 8/9 | met by exposure |
| 6 | **RPTG5R** | **20.0%** | 0.91 | -33% | 18.7% / 21.3% | +8.8% (2.57) | 8/9 | met by exposure |
| 6 | RPTG5R2 (2x cap) | 15.7% | 0.81 | -28% | 15.4% / 16.1% | +6.1% (2.04) | 5/9 | not met |
| 6 | RPTGE (model stocks) | 8.7% | 0.43 | -54% | 11.2% / 6.1% | -0.1% (-0.02) | 1/9 | not met |
| 6 | **MS4 (headline)** | **16.9%** | 0.78 | -43% | 15.8% / 18.0% | +5.8% (1.74) | 4/9 | **not met** |
| bench | SPY | 10.9% | 0.55 | -55% | 7.2% / 14.8% | | | |
| bench | 2x SPY | 16.1% | 0.54 | -84% | 8.6% / 24.1% | | | |

RPTG5R fails only G3, the deflated Sharpe: 0.000 at N = 435 for a multi-asset active Sharpe of 0.54. Its other numbers:
* without its best year (2025), 18.0%;
* with costs doubled and financing at ^IRX + 2%, 18.1%;
* with every trade one day later, 20.6%;
* 2006-2023, 17.2%;
* 1998-2005, 10.3%;
* 2026 to 10-08, +1.6%, against SPY's +14.4%.

## Predictability, as the user asked

1. **The regime predicts volatility, not return.**
   * Calm uptrends were followed by calmer months than downtrends in 13 of 16 years.
   * They were followed by better months in only 2 of 16 years.
   * The next-month return after a downtrend (10.5% a year) is about the same as after a calm uptrend (10.1%).

   This is why every working design in this round controls risk instead of timing returns.
2. **Swing trades.** MR is the high-win-rate swing trade the user wanted: 157 trades, 72% winners, profit factor 1.84,
   +0.39% a trade. It is in the market so rarely that on its own it earns 4.5% a year. As an add-on it lifts trend risk
   parity by about 2 points (RPT 13.6% to RPTM 15.6%). The stock logics barely beat random entries after costs:
   * MOM: 53.3% winners against 51.7% for random entries;
   * CR: 48.3% against 47.4%;
   * ENS: 53.3% against 53.4%.
3. **Combining strategies by condition (the user's point 3).** Only Treasuries move against stocks: their correlation
   with SPY is -0.43 in stressed uptrends. Every stock logic rises and falls with SPY (correlation 0.66-0.86). Running
   each logic in its own regime therefore had little to work with.
   * C1, the learned regime map, never left SPY / SPY / T-bills.
   * Its year-to-year rank persistence was rho 0.07 (t 0.71).
   * The combination that worked is the one the user described: assets that hedge each other (stocks, bonds, gold),
     each held only while its own trend is up.
4. **Model-picked stocks (the user's condition).** The production model's picks made 6.8% on their own and 8.7% as the
   equity leg of RPTG5R (7.6% after the survivorship drag). In this window they lost to SPY after costs, so the recipe
   that reaches 20% uses SPY, not model picks.

## Audit (after iteration 5) and what iteration 6 changed

Four independent reviewers (code, statistics, realism, completeness) and a judge:
* Three separate rebuilds reproduce RPTG to within 1e-7. No look-ahead or date misalignment was found.
* Confirmed problems:
  * the headline must be the walk-forward MS, not the best variant;
  * 21.4% used the luckiest of five rebalance days (the mean is 20.3%);
  * alpha was measured against SPY only;
  * a static levered SPY/bond/gold mix makes 17-22%;
  * the fund legs traded for free, and VUSTX (a mutual fund) can't be traded this way;
  * gold had already been looked at in the user's 2026-11-16 side study.

Iteration 6 applied every fix:
* five tranches;
* TLT and next-close trades with costs;
* multi-asset gates, including a static same-asset benchmark;
* the model-stock hybrid;
* +3 looks for the side study.

The audit's realism estimate for a Taipei-based investor:
* futures, about $1M account: about 20%;
* portfolio margin, $110k+: about 18%;
* Reg-T retail under $110k: about 14-15%;
* before any of these, the 30% US dividend withholding on SPY and bond ETFs comes off. Futures avoid it.

## What this means

* **The specific way to 20% in 2006-2025 is RPTG5R: trend-filtered risk parity of SPY, long Treasuries and gold at
  about 2x average gross exposure, plus the RSI(2) dip add-on.**
* The 20% comes from leverage on three assets that did well in these years. The trend filters and volatility target
  add real value over a static mix: +4 points of CAGR at the same volatility, and half the worst fall (-33% against
  -46%).
* It was not predicted:
  * gold was chosen knowing its run;
  * the walk-forward selection over all variants made 16.9%;
  * the strategy was below 20% through 2023;
  * in 2026 so far it trails SPY.
* The loop stops on this history (amendment 5). Every further iteration on the same 20 years can only fit them more
  closely. The next real test needs new information:
  * (a) the forward record from 2026-10-09, in which RPTG5R could be tracked as a paper book;
  * (b) a gold price series before 2004, for an out-of-window test from 1990 or 1998. This needs a download.

Both are the user's decision.

## Trial ledger

31 variants were tried in round 46: 27 in iterations 1-5 and 4 in iteration 6. The ledger counts 27 + 5 + 3 = 35
looks: the iteration 6 meta-selector MS4 is counted as a look although it is not a separate variant, and 3 looks are
added for the side study. N = 400 + 35 = **435** (Bonferroni t 3.86).

## Limits

* Long Treasuries before 2002-07 use VUSTX in place of TLT.
* GLD exists only from 2004-11, so the gold leg has no history before 2005.
* The 2x leverage is synthetic, with daily reset at the trade time.
* Stock sleeves are survivor-biased (prices exist for 76% of real members in 2010 and 85% in 2020). SPY, bonds and
  gold are not.
* The deflated Sharpe depends heavily on the trial variance. Here that is 0.20, from all 31 variants including the
  failed stock sleeves.
