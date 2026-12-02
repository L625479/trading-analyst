# Round 30 result: the dividend month premium is gone in 2012-2026

Protocol (written before any result): `round30_dividend_month_protocol.md`. Code: `tools/optimize/divmonth30.py`;
numbers: `research/round30/` (`events.json`, `ex_dividends.parquet`, `per_date.parquet`, `results.json`).
Production unchanged.

## Data check (before any outcome)

52,908 ex-dividend dates were found for 1,081 of 1,504 tickers, 2011-10 to 2026-10. The median dividend is 0.54% of
the price and the median payer pays four times a year. The detected 2023 dates for AAPL, KO, JNJ, MSFT and XOM are
their real ex-dividend dates. 31 larger steps (splits or data mismatches) were ignored.

## Decision: evidence bar not met; nothing proposed

| | Value | t | 2012-2015 | 2016-2020 | 2021+ |
|---|---|---|---|---|---|
| In-window minus other payers, per 25 sessions | +0.040% | 1.03 | +0.099% | +0.071% | -0.021% |
| Same, within the ensemble's top fifth | -0.022% | -0.26 | +0.160% | -0.010% | -0.137% |
| Rank IC of the in-window flag | -0.0004 | -0.10 | | | |
| IC after ensemble, payer status, volatility, momentum | +0.0001 | 0.03 | -0.006 | +0.013 | -0.008 |

700 weekly score days, 2012-10 to 2026-08. On average 77% of members were payers and 30% were in window. The flag's
correlation with the ensemble was 0.004.

By year, the spread was positive in every year 2012-2023 except 2017. It was negative in 2024 (-0.15%),
2025 (-0.31%) and 2026 so far. Even the positive years average about +0.1% per 25 sessions, a quarter of the
paper's +0.4% a month. The premium looks like it was mostly arbitraged away after publication, then reversed in the
last three years.

Descriptive: around actual ex-dividend dates, covered stocks trailed the average covered stock by about 0.19% in
the 10 sessions before and by about 0.19% in the 10 from the ex-date. There is no run-up before payments. In this
period dividend payers as a group lagged the non-payers.
