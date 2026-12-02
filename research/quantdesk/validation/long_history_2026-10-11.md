# Longer test history: 1997 instead of 2015 (2026-10-11)

The user asked for the models' predictions to cover as many years as possible. Until now the price store held 15
years, so the first walk-forward score was 2015-10-27.

## What limits it

* Yahoo has daily prices for today's S&P 1500 members back to 1986 or earlier (726 of them by 1997).
* The features need the market benchmark SPY, which starts **1993-01-29**, and the VIX (1990). That is the limit.
* A stock needs a year of prices before it has features (panel starts 1994-01-27), and the first model needs
  three years of training plus the 25-day gap. **First score: 1997-03-03.**

So the tested period is now 1997-03-03 to 2026-09-03: 29.5 years instead of 10.9. `history_years` is 40 (config),
the store keeps everything Yahoo has from 1986, and the weekly retrain re-tests the whole period.

## Result (walk-forward, every score from a model trained on earlier data only)

Rank IC by year, S&P 1500 members:

| | 1997 | 1998 | 1999 | 2000 | 2001 | 2002 | 2003 | 2004 | 2005 | 2006 | 2007 | 2008 | 2009 | 2010 | 2011 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Stocks scored a day | 348 | 366 | 393 | 411 | 428 | 440 | 458 | 468 | 481 | 495 | 511 | 530 | 550 | 564 | 578 |
| Ensemble (neural network + ridge) | .047 | .054 | .094 | .053 | .086 | .114 | .042 | .070 | .045 | .029 | -.047 | .004 | .017 | .004 | .014 |
| Neural network | .037 | .046 | .092 | .044 | .085 | .109 | .032 | .063 | .033 | .033 | -.014 | .022 | .035 | .016 | .009 |
| Ridge regression | .048 | .054 | .083 | .054 | .068 | .097 | .043 | .064 | .049 | .024 | -.065 | -.014 | -.005 | -.008 | .018 |
| Gradient-boosted trees (LightGBM) | .046 | .065 | .100 | .060 | .078 | .103 | .043 | .065 | .038 | .026 | -.022 | .038 | -.002 | .032 | .012 |
| Learning to rank (LightGBM) | .035 | .080 | .122 | .037 | .028 | .029 | .079 | .027 | .037 | .009 | -.042 | -.003 | .053 | .051 | -.001 |
| Logistic classifier | .038 | .073 | .089 | .052 | .023 | .063 | .033 | .081 | .051 | .024 | -.068 | -.005 | .010 | -.005 | .018 |
| Momentum 12-1 (classic) | -.007 | .089 | .060 | -.050 | .019 | .084 | -.042 | .004 | .035 | -.042 | .046 | -.004 | -.145 | .007 | .013 |
| Factor composite (classic) | .005 | .045 | .004 | .003 | .003 | .054 | -.084 | .002 | -.015 | -.024 | .089 | .005 | -.113 | -.059 | .043 |

| | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Stocks scored a day | 592 | 616 | 646 | 681 | 730 | 782 | 826 | 865 | 927 | 991 | 1056 | 1149 | 1254 | 1349 | 1449 |
| Ensemble (neural network + ridge) | -.019 | -.008 | .019 | .010 | .030 | .033 | .054 | .060 | .100 | .049 | .035 | .006 | .025 | .038 | -.009 |
| Neural network | .000 | .005 | .002 | -.008 | .024 | .023 | .036 | .058 | .104 | .048 | .030 | -.004 | .025 | .035 | -.007 |
| Ridge regression | -.030 | -.014 | .027 | .024 | .029 | .027 | .060 | .045 | .071 | .035 | .035 | .017 | .017 | .028 | -.004 |
| Gradient-boosted trees (LightGBM) | -.005 | .021 | -.007 | .013 | .014 | .042 | .055 | .053 | .060 | .020 | -.003 | -.004 | .032 | .026 | .002 |
| Learning to rank (LightGBM) | .034 | .021 | -.004 | -.032 | .037 | .015 | -.036 | -.004 | .046 | .011 | .012 | .004 | -.002 | .030 | .010 |
| Logistic classifier | -.023 | -.023 | .018 | .022 | -.011 | .033 | .026 | .037 | .065 | .039 | .031 | -.005 | .028 | .005 | -.016 |
| Momentum 12-1 (classic) | .034 | .019 | .004 | .060 | -.093 | -.010 | -.049 | -.011 | -.039 | -.064 | -.023 | .008 | .065 | -.011 | .022 |
| Factor composite (classic) | -.028 | -.019 | .038 | .064 | -.079 | .000 | .012 | -.012 | -.060 | -.041 | -.011 | -.015 | .042 | -.025 | -.008 |

Ensemble by period:

| Period | Average rank IC | Years positive | Note |
|---|---|---|---|
| 1997-2006 | +0.064 | 10 of 10 | 350-500 stocks a day, all of them survivors to 2026 |
| 2007-2015 | -0.001 | 6 of 9 | nine years with no edge |
| 2016-2022 | +0.052 | 7 of 7 | the years the models were tuned on |
| 2023-2026 | +0.015 | 3 of 4 | |
| **1997-2026** | **+0.033** (t 4.2) | 26 of 30 | |

## How to read it

* **The years before 2016 were never used to choose anything** (every experiment was judged on 2016-2026), so
  they are a fresh check of the design. The average there (+0.033) is close to 2016-2026 (+0.039), so the
  design was not simply fitted to its tuning years.
* **The edge is not steady.** 2007-2015 averaged zero for the ensemble. The weakness since 2023 is not new: a
  nine-year flat stretch has happened before. Nobody can say whether the present one is a pause or permanent.
* **The early years are flattered by survivorship.** Only stocks still in the index today are scored: about 350
  a day in 1997 against ~1,500 real members. Companies that fell and were dropped are missing, which helps a
  model that buys beaten-down, volatile stocks. The average surviving stock gained 15.4% a year over
  the period against 9.9% for SPY: that gap is survivorship, not skill. Top-50 portfolio returns
  (30.3% a year for the ensemble) carry the same inflation and should only be compared with
  that 15.4%, never read as attainable.
* The gradient-boosted trees now tie the ensemble over the full period (0.0334 vs
  0.0331); the difference is noise. The main model is unchanged: choosing on the newly added years
  would spend them as a test.

## Cost

* Price store 111 MB -> 222 MB; score history 68 MB -> 123 MB.
* Weekly retrain about 60 minutes instead of about 34 (355 walk-forward windows instead of 132). The update
  now keeps the Mac awake while it runs. Daily updates are unchanged (about 5 minutes).
* Four tickers kept their 15-year history because Yahoo returned nothing longer (BLFS, QRVO, PSKY, WBD).
