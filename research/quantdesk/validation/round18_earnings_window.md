# Round 18 result: the earnings calendar is not a usable edge

Protocol (written before any result, with amendment 1 before the replication): `round18_earnings_window_protocol.md`.
Code: `tools/optimize/ew18.py`. Numbers: `research/round18/` (`results.json`, `replication.json`, per-date parquets;
SEC filings for the replication stocks in `research/round18/sec_ext`). Production unchanged.

## Decision: nothing passes; the announcement premium did not replicate

| Hypothesis | Rule | Result | |
|---|---|---|---|
| H1 stocks due to report beat the rest (S&P 1500, 2006-2026) | t >= 3.0 raw and vol-matched, all eras, S&P 500 | +0.26% per 25 sessions, t 2.95 / 3.05, all eras +, S&P 500 t 3.01 | suggestive only |
| H2 model IC higher in earnings windows | t >= 3.0, all eras | +0.0022, t 0.40 (2020-26: -0.011) | **fail** |
| H3 top 20 among stocks due to report | paired t >= 3.2 | -0.06%, t -0.36 | **fail** |
| Replication of H1 on non-S&P US stocks, 2021-11 to 2026 | t >= 2.0, both halves + | **-0.21%, t -0.79**, both halves negative | **not replicated** |

Replication sample: 2,941 non-S&P stocks passing the $1 / $1M / 260-session filters, 1,981 with SEC Item 2.02
filings, about 383 due to report and 558 not on an average date, 243 lattice dates.

## Reading

The S&P premium (+2.6% a year between groups, 2006-2026) is concentrated in 2006-2012 (+0.48% per period) and
small since (2013-2019 +0.07%). On stocks no earlier round used, it has the wrong sign. Treat it as a feature of
past S&P history, not a tradable edge. The model's ranking is not sharper in earnings windows either, so holding
stocks "through earnings" does not concentrate its edge.
