# Round 43 result: at realistic trading cost, rules that trade less earn a little more, not enough to replace B

Protocol (written before any number): `round43_protocol.md`. Code: `tools/optimize/rule43.py`; test
`tests/test_rule43.py`; outputs `research/round43/` (`menu_*.json`, `judge.json`, `chain.json`, `menu.log`).
* Ensemble scores; prices before 2026-10-09, with AT&T's and Matson's dividend scaling corrected (`round41_tiingo.md`).
* Every trade priced at its own Abdi-Ranaldo half-spread estimate (round 38).
* Nothing in production or the Time Machine changed.

## Decision: T1 fails gate 2; rule B stays the default

| Gate 2 check (net of the Abdi-Ranaldo estimate, one-year starts 2000-2025) | Top 20 | Top 50 |
|---|---|---|
| Paired gap T1 vs B (Newey-West t), needs t >= 3.2 | +1.36% a year (t 1.54) | +0.52% (t 1.07) |
| 2000-2015 / 2016-2020 / 2021+ | +1.25% / +0.22% / +2.91% | +0.88% / **-0.36%** / +0.28% |
| Worst fall of the 2000-2026 chain, T1 vs B | **-81.0% vs -74.7%** | -72.4% vs -72.5% |
| Flat 25 / 50 bps a side (choice made at the same cost) | +0.74% (t 0.75) / +2.46% (t 2.59) | +0.17% (0.46) / +1.18% (1.02) |

Reported, chained 2000-2026 and net of the estimate (beta, alpha with the T-bill rate, Sharpe vs SPY's 0.41, deflated
Sharpe of alpha at N = 389 with round 38's trial variance / with independent trials):

| | Beta | Alpha a year (t) | Sharpe | Deflated Sharpe of alpha |
|---|---|---|---|---|
| T1, top 20 | 1.34 | +4.3% (1.25) | 0.48 | 0.40 / 0.04 |
| B, top 20 | 1.34 | +3.4% (0.94) | 0.44 | 0.28 / 0.02 |
| T1, top 50 | 1.25 | +2.0% (0.75) | 0.43 | 0.22 / 0.01 |
| B, top 50 | 1.25 | +2.1% (0.77) | 0.43 | 0.23 / 0.01 |

These chains include 2000-2011, where missing failed companies flatter every rule. Since 2012 (round 38) B's alpha
after beta is about zero.

## What the menu shows (descriptive; choosing from it after the fact is selection)

Mean one-year growth (geometric) of portfolios started 2000-2025, net of the estimate, and turnover (times equity a
year):

| Top 20 | Net one-year | Turnover |
|---|---|---|
| **B: sell below 60, check every 10** | **9.9%** | 13.4 |
| Sell below 40, every 21 | 12.5% | 7.3 |
| Sell below 30, every 21 | 12.0% | 6.3 |
| Sell below 50, every 21 | 12.0% | 8.5 |
| Keep the first list | 10.9% | 2.0 |
| Switch to the new list every 21 | 8.7% | 21.0 |

*Corrected 2026-11-12:* this table first showed the progress log's figures (B 11.0%, sell below 40 14.0%, ...), which
also include portfolios started in 1998-1999. The figures above are `judge.json`'s, for 2000-2025 starts, the same
starts the gate-2 test used. The decision and the gate-2 numbers are unchanged.

* At a realistic cost, the year-by-year choice moved almost entirely to low-turnover rules: sell below 30-40, often
  checked every 21 sessions.
* About half of B's turnover buys little. The gross edge it pays for is small, so cutting turnover helps by about 1%
  a year at the top-20 size.
* The gain is not statistically distinguishable from zero (t 1.5). For top 20 it comes with a deeper worst fall,
  because holding beaten-down names longer rode 2008 further down. Top 50 gains almost nothing.

## Why this cannot reach the goal on its own

The rule's beta-adjusted edge is small (about 1.5% a year gross since 2012). Trading less can only recover part of the
cost, which is about 4% a year at B's turnover; it cannot create edge. A paired t of 3.2 would need a gain of about
3% a year against B with this noise, which no trading rule in the menu delivers.

## Ledger

1 candidate (T1; the 19-rule menu inside it). N = 389.
