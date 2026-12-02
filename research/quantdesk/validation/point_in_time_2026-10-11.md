# Point-in-time index membership and a liquidity floor (2026-10-11)

Two things the user asked for:

1. Exclude stock-days with under about $1M traded a day (the bad prices behind the Time machine spikes), and retrain.
2. "All stocks we evaluate are in today's S&P 1500, and they are in the index because they did well. Can we get the
   historical S&P 1500 and judge each year on that year's 1,500 stocks?"

## What is possible with free data

**Who was in the index: mostly yes.**

| Index | Source | Reliable from |
|---|---|---|
| S&P 500 | `data/membership/sp500_ticker_start_end.csv` (github.com/fja05680/sp500, MIT; first and last day of every ticker) | 1996 |
| S&P 400 | Old versions of Wikipedia's list page, one per quarter (`data/membership/snapshots`) | 2011-03 (the page was only updated in bulk in 2013, 2015 and 2016; quarterly from 2017) |
| S&P 600 | The same | 2021-03 (until then the page listed about 1,000 names: additions were never taken off) |

Wikipedia's change logs were tested and rejected: rebuilding the S&P 400 of 2013 from the log matched the real
list of that date on 245 of 399 names. iShares no longer publishes dated fund holdings.

**Their prices: mostly no.** Of 1,212 tickers that were in an index and are not today, Yahoo returned prices for
167, and only 48 of those cover the stock's time in the index (119 are another company that re-used the ticker;
13 of those were caught by the company name: Gen-Probe / GoPro, Dynegy / Dyne Therapeutics). Companies that
were taken over or went bankrupt are gone. So "each year's 1,500 stocks" cannot be built for free; what can be
built is "each year's real members, as far as their prices survive".

## What changed

* `trading/membership.py`: the membership periods of every ticker. A stock-day is trained on, judged and
  pickable only if the stock was in an index that day. Before an index's record begins it is not counted at
  all, so 1997-2010 is S&P 500 only, 2011-2020 adds the S&P 400, and the S&P 600 comes in from 2021.
* The 48 former members with usable prices are in the price store and are tested in their years.
* Liquidity floor: a member's day also needs $1M traded a day (20-day median). On real S&P 500 members that
  removes 2.9% of days in 1997, under 1% from 2002 and nothing after 2015.
* Returns of a stock for about six weeks after it leaves the index are kept, so a backtest that held it gets
  them. From now on, today's lists are saved whenever they change, so the record continues.

## Result (walk-forward, 1997-03 to 2026-09)

| | 1997 | 1998 | 1999 | 2000 | 2001 | 2002 | 2003 | 2004 | 2005 | 2006 | 2007 | 2008 | 2009 | 2010 | 2011 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Index members that year | 497 | 500 | 500 | 501 | 504 | 506 | 508 | 509 | 512 | 511 | 511 | 513 | 516 | 516 | 912 |
| of them scored (prices exist) | 197 | 211 | 224 | 232 | 243 | 252 | 263 | 268 | 272 | 284 | 295 | 309 | 325 | 336 | 484 |
| Ensemble (neural network + ridge) | .043 | -.005 | .103 | .011 | .044 | .071 | .005 | .037 | .102 | .025 | -.087 | -.034 | -.003 | -.026 | .037 |
| Neural network | .022 | -.025 | .102 | .021 | .067 | .076 | -.008 | .025 | .088 | .014 | -.064 | -.027 | .017 | .003 | .032 |
| Gradient-boosted trees (LightGBM) | .052 | .039 | .098 | -.003 | .062 | .055 | .027 | .011 | .094 | .022 | -.053 | .001 | -.075 | -.016 | .022 |
| Ridge regression | .047 | .016 | .085 | -.001 | .011 | .051 | .018 | .038 | .087 | .030 | -.090 | -.035 | -.025 | -.047 | .039 |
| Learning to rank (LightGBM) | .035 | .102 | .139 | .003 | .028 | -.007 | .079 | .020 | .104 | -.032 | -.062 | -.032 | .052 | .055 | -.053 |
| Logistic classifier | .026 | .006 | .089 | -.018 | .033 | .042 | .025 | .056 | .094 | .039 | -.095 | -.028 | .025 | -.021 | .000 |

| | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Index members that year | 907 | 902 | 916 | 919 | 909 | 925 | 926 | 918 | 908 | 1518 | 1515 | 1512 | 1519 | 1511 | 1510 |
| of them scored (prices exist) | 534 | 546 | 577 | 593 | 610 | 666 | 691 | 714 | 738 | 1023 | 1144 | 1210 | 1292 | 1367 | 1447 |
| Ensemble (neural network + ridge) | -.062 | -.021 | .020 | -.022 | -.010 | .019 | .057 | .047 | .050 | .029 | .024 | -.012 | .042 | .049 | -.006 |
| Neural network | -.028 | -.004 | .017 | -.046 | .006 | .014 | .045 | .046 | .041 | .027 | .013 | -.023 | .032 | .045 | -.005 |
| Gradient-boosted trees (LightGBM) | -.038 | .013 | -.002 | -.010 | -.002 | .024 | .041 | .068 | .025 | -.023 | -.023 | -.004 | .039 | .021 | .012 |
| Ridge regression | -.080 | -.032 | .012 | .007 | -.018 | .017 | .057 | .036 | .046 | .025 | .033 | .003 | .039 | .037 | -.000 |
| Learning to rank (LightGBM) | -.020 | .008 | -.042 | -.051 | .039 | -.025 | -.020 | -.019 | .047 | .005 | -.004 | .015 | .007 | .019 | -.001 |
| Logistic classifier | -.092 | -.033 | -.013 | .024 | -.036 | .015 | .052 | .031 | .031 | .040 | .018 | -.005 | .040 | .010 | -.020 |

| Ensemble | Before (today's members, all years) | Now (members of each day) |
|---|---|---|
| Rank IC, all years | +0.033 (t 4.2) | **+0.018 (t 2.0)** |
| 1997-2006 | +0.064 | +0.044 |
| 2007-2015 | -0.001 | -0.022 |
| 2016-2022 | +0.052 | +0.031 |
| 2023-2026 | +0.015 | +0.018 |
| Top-50 backtest, a year | 30.3% vs 15.4% for the average stock | **14.0% vs 12.3%** |
| Nested test (model chosen from earlier years) | 0.032, positive 24 of 29 years | 0.006, positive 15 of 29 |
| Time machine, recommended rule from 1997 | 37,505x | 105x (17.0% a year; average stock 34.9x, SPY 16.2x) |
| Time machine, recommended rule from 2005 | 365x | 12.5x (average stock 14.9x, SPY 9.7x) |

## How to read it

* **The user's suspicion was right.** Most of the old edge before 2021 came from testing on stocks that were
  only known to be worth testing with hindsight, above all today's small caps placed in years when they were
  not in any index. Where the universe is nearly unchanged (2021-2026) the old and new numbers agree
  (average IC 0.021 against 0.024), which says the drop comes from the universe and not from a fault in the
  new code.
* **Part of the drop is a narrower universe, not bias.** Small caps cannot be counted before 2021, and the
  models are better there: since 2021-04 the ensemble's IC is +0.036 inside the S&P 600, +0.015 inside the
  S&P 500 and +0.008 inside the S&P 400. The two effects cannot be separated for the earlier years.
* **What is left is weak.** IC +0.018 with t 2.0 over 29.5 years, negative on average in 2007-2015, and a
  top-50 portfolio that beat the average member by under 2 points a year before real-world frictions.
* **Still flattered.** Only 197 of 497 members of 1997 have prices (336 of 516 in 2010,
  738 of 908 in 2020). The missing ones are the takeovers and the bankruptcies.

## Cost

Retrain 50 minutes (was 65). 95 Wikipedia page versions fetched once; one more per index per quarter.
A complete fix needs a paid point-in-time source with delisted prices (Norgate, Sharadar).
