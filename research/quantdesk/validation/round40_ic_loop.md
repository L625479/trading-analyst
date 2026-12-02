# Round 40 result: three search-and-audit iterations; nothing passes; the price data is used up

Protocol (written before any candidate was scored): `round40_ic_loop_protocol.md`. Code: `tools/optimize/icloop40.py`;
numbers: `research/round40/` (`iter1_route2.json`, `iter1_trees.json`, `iter2_alt.json`, `iter3_alt.json`, logs).
Candidates were chosen on the even years only; the odd years were the check. Production is unchanged.

**Count:** 24 candidates, so the Bonferroni bar (two-sided 5%) is t 3.08:
* route 2: AVG5, AVG3, SR5, SG5, SG5S, SG5SM, SR5S;
* trees: L1-L7;
* iteration 2: XC, XA, XA2, XA5, XR, XG;
* iteration 3: XAq, XAh, XN, XNh.

SR5 was first scored with a wrong target (the 1-day return, IC -0.024) and rerun. L0, the plain yearly-refit tree, is
the route-1 reference and is listed against the ensemble too. No even-year t exceeded 1.25.

## The loop

| Iteration | Searched | Selected (best on even years) | Even gain (t) | Odd gain (t) | Verdict |
|---|---|---|---|---|---|
| 1, route 2 | learned and equal-weight combinations of the five stored walk-forward model scores, with style and market-state inputs | SG5SM, LightGBM stacker with market state | +0.0062 (0.95) | +0.0001 (0.01), 6/15 up | fails A2, A3, A4 |
| 1, route 1 | LightGBM retrained yearly: more/fewer leaves, slower learning, rank target, no market inputs, 2x training days, stronger regularisation | L4, rank target | +0.0046 (0.75) | -0.0070 (-1.43) | fails A2, A3, A4 |
| 2 | ensemble + outside data (FINRA short flow, issuance, days to cover, earnings surprise, revisions, 10-K similarity), 2013-2026 grid | XC, ensemble + short flow + issuance | -0.0109 (-1.16) | +0.0189 (3.16) | fails A3, A4 (one year = 43% of gain) |
| 3 | iteration 2 at quarter/half weight, or style-cleaned | XAq, ensemble + 0.25 x five outside scores | +0.0002 (0.00) | +0.0150 (5.40*) | fails A3 |

\* Block t on 6 audit years is optimistic: the t from the six yearly means is 3.4.

The stop rule (two iterations in a row without a pass) was met after iteration 2. Iteration 3 was an extra one, run
before the iteration-1 trees finished, and it is counted. Not run because nothing passed: A1's rebuild-with-later-prices
test (the outside-data lags were checked instead), A6 seeds, and the non-S&P final exam.

## Independent check (three reviewers: code, statistics, completeness)

* **Verified correct:**
  * the purges: 0 of 39.8M training rows end inside their test year;
  * the 25-session target;
  * the score alignment;
  * the IC maths: the ensemble's yearly IC reproduces scores_h25 exactly;
  * the style cleaning;
  * the outside-data lags.
* **Two small look-aheads, both immaterial, disclosed:**
  * 22,018 rows (15 days in September 2026) had outcomes ending after the 2026-10-09 hold-out start. They are now
    removed (`frame()` and the stored frame); even-year means moved by at most 0.0003, and the tables above are after
    the fix.
  * Earnings surprises announced after the close counted on the same day, and round 40 measures returns from that
    close. About 1% of grid rows were affected; removing them moves XAq's odd gain from +0.0150 to +0.0146. A live
    version must lag the surprise one session.

## What the audit learned

* **No price-only lever beats the current ensemble since 2016.**
  * Every challenger, learned or equal-weight, beat it before 2016 and lost after. Plain LightGBM, for example, gained
    +0.016 a year before 2016 and lost 0.006 after.
  * Before 2016 the index was the S&P 500 alone, with many failed companies missing. The ensemble was tuned on
    2016-2023.
  * LightGBM setting changes are worth no more than about ±0.003-0.004 IC.
  * Learned combiners lost more after 2016 than equal weights.
* **The outside-data blend is weaker than it first looked:**
  * Pooled 2013-2026 gain: +0.008 a year (t about 2.5).
  * **Almost all of it is 2021-2026:**
    * 2021-2026: +0.015 (t 4.8, 6/6 up), style-cleaned +0.019;
    * 2013-2020: +0.003 (t 0.7), style-cleaned about +0.001.
  * 2021-2026 is when days to cover exists and when rounds 19-33 found and replicated these signals, so it is
    in-sample.
  * Scored over all 924 ways of splitting 2015-2026 into 6 search and 6 audit years, the blend passes A2 and A3 in
    none, even with an unadjusted bar; the actual odd-year t sits at the 99.7th percentile of those splits.
  * **It does not lift the top of the list.** Top-decile 25-session return above the day average, 2016-2026:
    ensemble 0.74%, XAh 0.74%, XAq 0.78% (XAh minus ensemble +0.01%, t 0.18). The IC gain sits in the middle and
    bottom ranks, which a long-only buyer of the top 20-40 does not hold.
  * Production cannot compute it today: there is no live earnings-surprise feed, and 10-K similarity is refreshed only
    for non-S&P stocks. Its core is already on the forward record: combo (ensemble + short flow + issuance = XC) and
    stack3 (ensemble + short flow + days to cover), both from 2026-10-09.
* **A forward record cannot confirm a gain this small quickly.** With the noise seen here, a +0.008 IC gain has a 17%
  chance of reaching t 2 after 24 periods (about 2.4 years); an expected t of 2 needs about 85 periods (about 8.5 years).
  Within a few years the records can reject a large loss, not prove a small gain.

## Conclusion

The search found nothing that survives its own audit. The free price data and the outside data collected so far are
used up as sources of a valid, material IC gain for the stocks the user buys. A real step up needs information the
models have never had, such as estimate revisions with dates, options data, or the prices of failed companies. The
records already running (combo, stack3, nonsp) remain the honest test of what has been found.
