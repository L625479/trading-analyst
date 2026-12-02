# Round 31 result: analyst revisions add nothing; earnings surprises are real but too weak to pass

Protocol (written before the download and before any outcome): `round31_analyst_earnings_protocol.md`. Code:
`tools/optimize/analyst31.py`; data and numbers: `research/round31/`.
* `raw/ud` holds the analyst records and `raw/ed` the earnings records, one file per stock.
* `coverage.json`, `frame_*.parquet`, `per_date_*.parquet` and `results.json` hold the numbers.

Production is unchanged.

## Download

* 3,530 stocks were fetched on 2026-10-29 in two batches (18:52-19:52 and 19:53-20:57 Taipei).
* About 7,000 requests, none refused.
* 389,561 analyst records for 3,173 stocks and 178,196 earnings results for 3,262 stocks.
* Coverage was checked before any outcome. In every year from 2013 to 2026, 90-97% of S&P members had an analyst
  record in the past year and about 91% had a usable surprise. Every year counts.

## Decision: neither signal meets the evidence bar; nothing proposed

| | S&P IC (t) | Eras 2013-15 / 2016-20 / 2021+ | After controls (t) | Other US IC (t) | Other US after controls (t) |
|---|---|---|---|---|---|
| REV analyst revisions | +0.0005 (0.09) | +0.020 / -0.008 / -0.002 | +0.0031 (1.01) | +0.0037 (0.53) | **-0.0176 (-2.86)** |
| SURP earnings surprise | +0.0101 (1.94) | +0.010 / +0.000 / +0.019 | +0.0056 (1.23) | +0.0123 (1.86) | +0.0045 (0.84) |

The bar was t >= 2.24 in both samples, positive in every era, and positive after controls in both.
* S&P: 688 weekly score days, 2013-2026, 546-1,442 members a day.
* Other US: 243 score days, 2021-11 to 2026-08, about 1,000 stocks a day.

**Analyst revisions (REV).** Rating and price-target changes over the past 20 sessions predicted the next 25 sessions
only in 2014-2015. Since 2016 they have been about zero or slightly negative in the S&P 1500. Among other US
stocks, once momentum, size and volatility are allowed for, they point the wrong way (t -2.86). Analysts there
upgrade stocks that have already risen, and the rise is already in the price.

**Earnings surprise (SURP).** Reported EPS minus the analysts' estimate, as a share of the price, for announcements
in the past 60 sessions. Its direction held in both samples:
* positive in every era;
* positive in 11 of 14 S&P years;
* in the other-US sample, positive in every year except 2025.

But the size, about 0.01 of rank IC, is half the main score's. Its t stops at 1.9 in both samples, below the
pre-set 2.24. After allowing for the ensemble, short volume, issuance, volatility, momentum, the past month's return
and size, about half of it is left (t 1.2 and 0.8): the price reaction already holds much of the news. Within the
model's top fifth it adds +0.007 (S&P, t 1.1) and +0.018 (other US, t 1.9).

## Reading

Post-earnings drift still exists, but in 2013-2026 it is small and mostly overlaps what the price already shows. Of
the free information sources tried so far, it is the closest to passing. Under the rules it is not adopted and not
put on a forward record. The data is kept, so it can be revisited with more years or combined with another
independent idea under a new protocol.

## Correction (2026-10-30)

The S&P residual test was meant to remove FINRA short volume too, but the exact-date join to
`research/finra_flow/features.parquet` matched no rows: that file's weekly dates sit one session off this test's.
The control was silently absent. The join now takes each stock's latest value on or before the score day, at most a
week old; coverage is 92%.

Re-run with it:
* REV after controls +0.0025 (t 0.84), was +0.0031 (t 1.01);
* SURP after controls +0.0051 (t 1.12), was +0.0056 (t 1.23).

The main ICs, the other-US numbers and the decision are unchanged. The pre-fix results are kept as
`research/round31/results_before_short_fix.json`.
