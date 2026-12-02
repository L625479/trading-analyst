# Model optimisation, round 5 (2026-10-11): on point-in-time data. Result

Protocol, written before any result: `model_optimization_2026-10-11_protocol.md`. Code: `tools/optimize/run5.py`;
numbers: `tools/optimize/results5.json`. Research engine: production code paths on the members of each day,
refitted every 63 days (production: 21), 119 windows, 1997-03 to 2026-09. Prices before 2026-10-09 only.

## Outcome by the rule written beforehand: nothing passed. One candidate missed by a hair.

Ensemble rank IC (network + ridge unless stated):

| Candidate | All years | 1997-2015 | 2016-2026 | 2021-2026 | vs B0 (t) | Years positive |
|---|---|---|---|---|---|---|
| **B0 production** | +0.0181 | +0.0150 | +0.0235 | +0.0174 |  | 21 of 30 |
| ND no dollar-volume inputs | +0.0171 | +0.0130 | +0.0242 | +0.0196 | -0.0011 (-0.52) | 20 of 30 |
| W10 10-year window | +0.0255 | +0.0288 | +0.0197 | +0.0109 | +0.0074 (+1.76) | 24 of 30 |
| **WX all history (expanding)** | +0.0302 | +0.0307 | +0.0294 | +0.0283 | +0.0121 (+2.54) | 25 of 30 |
| VS volatility-scaled target | +0.0171 | +0.0166 | +0.0179 | +0.0190 | -0.0008 (-0.39) | 21 of 30 |
| NT style-neutral target | +0.0168 | +0.0204 | +0.0105 | +0.0034 | -0.0010 (-0.20) | 22 of 30 |
| RX ridge with market-state interactions | +0.0185 | +0.0174 | +0.0205 | +0.0143 | +0.0006 (+0.26) | 21 of 30 |
| ET + extremely randomised trees | +0.0182 | +0.0172 | +0.0201 | +0.0156 | +0.0001 (+0.05) | 22 of 30 |

By year:

| | 1997 | 1998 | 1999 | 2000 | 2001 | 2002 | 2003 | 2004 | 2005 | 2006 | 2007 | 2008 | 2009 | 2010 | 2011 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 | .045 | .027 | .087 | .004 | .045 | .076 | .015 | .028 | .092 | .024 | -.088 | -.016 | -.004 | -.009 | .043 |
| ND | .050 | .046 | .079 | .015 | .024 | .080 | -.002 | .006 | .100 | .006 | -.068 | -.022 | -.028 | -.011 | .051 |
| W10 | .045 | .027 | .075 | -.003 | .047 | .055 | .014 | .026 | .100 | .011 | -.067 | .020 | .111 | .015 | .047 |
| WX | .045 | .027 | .075 | -.003 | .047 | .055 | .014 | .026 | .111 | .024 | -.053 | .031 | .126 | .050 | .024 |
| VS | .042 | .028 | .100 | .003 | .059 | .070 | .011 | .045 | .108 | .025 | -.084 | -.008 | .011 | -.003 | .010 |
| NT | .024 | .035 | .105 | .021 | .021 | .022 | .023 | -.006 | .049 | .016 | .016 | .025 | .045 | .005 | .025 |
| RX | .021 | .024 | .083 | .032 | .074 | .081 | .005 | .027 | .094 | .031 | -.074 | -.009 | -.004 | -.010 | .041 |
| ET | .046 | .040 | .103 | .009 | .054 | .081 | .013 | .040 | .099 | .023 | -.089 | -.008 | -.036 | .001 | .035 |

| | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 | -.073 | -.017 | .018 | -.013 | -.026 | .021 | .054 | .046 | .058 | -.004 | .013 | .005 | .041 | .044 | .006 |
| ND | -.078 | -.015 | .025 | -.012 | -.046 | .024 | .057 | .053 | .060 | .015 | .016 | -.008 | .049 | .038 | .009 |
| W10 | -.025 | .008 | .030 | .011 | .037 | -.035 | .074 | .038 | .035 | -.022 | .013 | -.009 | .038 | .035 | .010 |
| WX | -.015 | .024 | -.029 | .006 | .049 | -.038 | .034 | .001 | .108 | .009 | .028 | .028 | .043 | .030 | .032 |
| VS | -.078 | -.018 | .003 | -.008 | -.049 | .011 | .044 | .044 | .033 | .011 | .030 | -.007 | .048 | .045 | -.012 |
| NT | -.005 | -.016 | .009 | -.026 | -.026 | .028 | .018 | .017 | .060 | -.009 | -.009 | .014 | .027 | .010 | -.013 |
| RX | -.045 | -.016 | .016 | -.040 | -.033 | .010 | .040 | .058 | .063 | -.021 | .015 | .021 | .035 | .032 | .005 |
| ET | -.075 | -.006 | .009 | -.013 | -.031 | .016 | .055 | .056 | .031 | -.011 | .000 | .004 | .047 | .044 | .009 |

* **WX, training on all history instead of the last five years, is the only real improvement:** +0.0302 against
  +0.0181, better in all three periods, positive in 25 of 30 years against 21, and it fills the dead stretch
  (2008 to 2010: +3.1, +12.6, +5.0 against -1.6, -0.4, -0.9). Its own t is 4.6 against 2.8 for production.
  Both of its models improve (ridge +0.012, t 2.5; network +0.009, t 1.9), and the 10-year window points the
  same way (+0.007, t 1.8).
* **Its paired t against production is 2.54. The bar written beforehand was 2.60, so by the rule it is not
  adopted.** The bar was stricter than the usual one: the standard 5% family-wise correction for 8 candidates
  is 2.50, which it clears. Whether to adopt a near miss is the user's decision; it is recorded here as a
  deviation if taken.
* Nested (each year's candidate chosen from earlier years only, from 2000): +0.0184 against +0.0142 for
  production. It picks WX in every year from 2010 except one.
* **The other ideas did nothing.** Volatility-scaled target, market-state interactions, the new tree model and
  wider ensembles (E3 +0.0008, t +0.5; E5 +0.0004, t +0.2, against the production ensemble) are all within noise. The style-neutral target is
  steadier before 2016 but loses most of the edge after it.
* **ND (correctness):** without the four dollar-volume inputs the IC is +0.0171 against +0.0181 (t -0.5), not
  clearly worse, so by the rule they are removed from the models' inputs (`model.NOT_INPUTS`). They were scaled
  by each stock's future dividends.

## Production result after adoption (monthly refits, all five models, 73 inputs)

| | Before (5-year window) | After (all history) |
|---|---|---|
| Ensemble rank IC, 1997-2026 | +0.0183 (t 2.0) | **+0.0231 (t 2.8)** |
| 1997-2015 | +0.012 | +0.025 |
| 2016-2026 | +0.026 | +0.026 |
| 2021-2026 | +0.021 | +0.024 |
| Years positive | 21 of 30 | 26 of 30 |
| Top-50 backtest, a year | 14.0% vs 12.3% | 14.2% vs 12.3% |
| Nested test (model chosen from earlier years) | +0.006, positive 15 of 29 | +0.025, positive 22 of 29 |

* **The gain is real but smaller than the research run suggested** (+0.005 against +0.012). The ridge model
  improved as expected (0.014 to 0.024); the neural network did not (0.017 to 0.017), where the research run
  had it at 0.027. The network's results move a lot between runs, which is why its part of the research gain
  was not significant on its own (t 1.9).
* The gradient-boosted trees gained most (+0.0288, t 3.8, positive in 25 of 30 years; 0.015 before) and now lead
  the table. They were not part of the research test, so the main model is unchanged; the nested test, which
  picks each year's model from earlier years only, is the honest way to use that.
* Retrain time: about 85 minutes of computing (was 50). This run took 144 minutes because the Mac slept for an
  hour in the middle (lid closed on battery).

## Every year a test year

See section 1 of the protocol: walk-forward with a 25-day gap; the leak check (inputs rebuilt with later prices
hidden at three dates) found all 77 inputs identical; a new listing now enters the history on the same day live
scoring starts (its 260th); the dividend look-ahead is removed by ND.

## Deviations

* **WX adopted below the bar.** The user was shown the result and the two bars (2.60 written beforehand, 2.50
  the standard correction) and chose to adopt WX (paired t 2.54). Production now trains on all earlier history
  (`pipeline.WINDOW = None`), for all five models; only the network and ridge were tested. The forward record
  from 2026-10-09 is the check on this decision.
* The two runs shared the machine and swapped heavily, so they took about 55 minutes instead of 35. No effect
  on results.
