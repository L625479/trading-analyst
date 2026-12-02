# Round 17: QD-RR Gate 0 (feasibility). Result

Protocol, written before any result (with amendment 1, the N2 sign, also before results):
`round17_qdrr_gate0_protocol.md`. Strategy: `strategies/2026-10-16_residual_reversal/STRATEGY.md`. Code:
`tools/optimize/rr17_data.py`, `tools/optimize/rr17.py`; tests `tests/test_rr17.py`; outputs `research/round17/`
(frozen inputs with SHA256 in `frozen/manifest.json`, SEC responses with SHA256 in `sec/receipts.json`,
`results.json`, one parquet per book). Prices before 2026-10-09 only; nothing in production or `data/published/`
was touched.

## Decision: FAIL. Stop; do not build QD-RR.

Six of the seven rules fail; only the reporting rule is met.

| Rule | Required | Result | |
|---|---|---|---|
| 1 S1 5-session rank IC | >= 0.020, t >= 3.2 | +0.0058, t 2.66 | **fail** |
| 2 net IR, base / 2x costs | >= 0.80 / >= 0.50 | -0.47 / -1.37 | **fail** |
| 3 net return in each era | > 0 in all three | +0.50% / -1.43% / -2.57% a year | **fail** |
| 4 S&P 500-only net IR | >= 0.50 | -0.19 | **fail** |
| 5 legs | both > 0, neither > 75% | long -0.08%, short +1.18% (108% of profit) | **fail** |
| 6 net IR without 2008-09 and 2020 | >= 0.60 | -0.91 | **fail** |
| 7 deflated Sharpe reported | reported | 1.2e-12 with 403 trials | pass |

## Rank IC (next-open returns, weekly offset-0 dates, 2007 on; Newey-West t)

| Signal | 1 session | 5 sessions | 10 sessions | 5 sessions, 1998-2006 |
|---|---|---|---|---|
| S1 residual reversal (primary) | -0.0004 | **+0.0058** (t 2.66) | +0.0067 | +0.0286 |
| N2 (follow earnings moves) | +0.0001 | **+0.0065** (t 3.06) | +0.0070 | +0.0274 |
| S1, 1-session formation | +0.0031 | **+0.0044** (t 1.89) | +0.0034 | +0.0228 |
| S1, 10-session formation | +0.0005 | **+0.0062** (t 2.52) | +0.0093 | +0.0248 |
| S2 production ensemble | +0.0120 | **+0.0144** (t 3.52) | +0.0165 | +0.0337 |
| S3 = S1 + S2 blend | +0.0084 | **+0.0134** (t 4.12) | +0.0151 | +0.0389 |

The purpose-built residual-reversal score has a 5-session IC of +0.006, under a third of the +0.020 bar and below
the production ensemble's own +0.014 over the same week. Its IC was +0.029 in 1998-2006: the effect was real in the
S&P 500 of that era (the most survivor-flattered years), then decayed, as McLean-Pontiff would predict.

## Weekly long/short books (2007 on; IR = mean / sd x sqrt(50.4); returns per $1 of sleeve capital)

| Book | Net IR | Gross IR | Net a year | Costs a year | Turnover | Names long / short | Net IR 1998-2006 |
|---|---|---|---|---|---|---|---|
| S1 primary (lambda 0.5, 25% band) | -0.47 | +0.44 | -1.23% | +2.39% | 46x | 325 / 324 | +1.31 |
| S1 at 2x costs | -1.37 | +0.44 | -3.62% | +4.77% | 46x | 325 / 324 | +0.69 |
| S1, lambda 1, no band | -1.05 | +0.25 | -4.39% | +5.41% | 107x | 297 / 297 | +1.13 |
| S1, S&P 500 only | -0.19 | +0.52 | -0.38% | +1.42% | 39x | 182 / 182 | +1.31 |
| N2 | -0.54 | +0.48 | -1.29% | +2.43% | 47x | 337 / 334 | +1.28 |
| S1-1 | -0.72 | +0.33 | -1.65% | +2.41% | 46x | 334 / 333 | +0.99 |
| S1-10 | -0.31 | +0.45 | -0.88% | +2.14% | 39x | 325 / 323 | +1.01 |
| S2 | +0.02 | +0.50 | +0.06% | +1.90% | 30x | 346 / 353 | +1.21 |
| S3 | -0.17 | +0.52 | -0.56% | +2.26% | 41x | 330 / 332 | +1.39 |
| V-VIX | -0.15 | +0.49 | -0.63% | +2.59% | 50x | 326 / 324 | +1.21 |
| V-VT | -0.59 | +0.36 | -2.94% | +4.70% | 90x | 326 / 324 | +1.28 |
| S1, offset 1 | -0.29 | +0.55 | -0.82% | +2.39% | 46x | 327 / 324 | +0.84 |
| S1, offset 2 | -0.07 | +0.56 | -0.27% | +2.39% | 46x | 326 / 324 | +0.96 |
| S1, offset 3 | -0.36 | +0.47 | -1.04% | +2.39% | 46x | 326 / 323 | +1.15 |
| S1, offset 4 | -0.45 | +0.45 | -1.19% | +2.38% | 46x | 326 / 323 | +1.32 |

Costs (about +2.39% a year) are twice the gross return. Partial trading and the band did cut costs:
the full-rebalance book trades 107x a year and nets -4.39%, against 46x and -1.23%; but they
cannot create the missing gross edge. No staggered offset, regime scaling or signal variant has a positive net IR
above +0.02.

Exposures (S1): mean beta +0.003 (largest 0.12), mean largest sector net 0.006, vol 2.6% a year.
The partial-trading book holds on average $0.45 a side of the $1 target because weights move only half way
to a target that changes most weeks; the IR is scale-free, so this does not change the decision.

## Eras (net a year, IR in brackets)

| Era | S1 base | S1 at 2x costs | S1, S&P 500 only |
|---|---|---|---|
| 2007-2012 | +0.50% (+0.28) | -0.92% | +0.60% (+0.36) |
| 2013-2019 | -1.43% (-0.86) | -3.74% | -0.61% (-0.45) |
| 2020-2026 | -2.57% (-0.67) | -5.88% | -1.00% (-0.37) |
| 2015-2026 | -2.31% (-0.74) | -5.21% | -0.89% (-0.39) |

Only 2007-2012 is positive, and only before doubling costs.

## Legs (beta-hedged, gross, a year)

| Book | Long leg | Short leg | Share long / short |
|---|---|---|---|
| S1 primary (lambda 0.5, 25% band) | -0.08% | +1.18% | -8% / 108% |
| S1, S&P 500 only | +0.39% | +0.64% | 38% / 62% |
| S2 | +0.52% | +1.39% | 27% / 73% |

All of S1's gross profit comes from the short side; the long side (the liquidity-provision half the theory relies
on) loses slightly. The **no-short version** (long leg with SPY at 1 - beta_long) earns -1.66% a year over SPY,
IR -0.44.

## News flag coverage (known status / flagged share of known, by year)

1998: 89%/0% 2004: 93%/2% 2005: 93%/9% 2007: 94%/9% 2010: 95%/9% 2015: 97%/8% 2020: 99%/8% 2026: 100%/9%. Item 2.02 exists in EDGAR only from August 2004, so the flag is empty before then (the 1998-2006
figures are therefore not news-filtered). From 2007 at least 94% of universe stocks have a known status; about
8.5% of them are flagged in a given week.

## Deflated Sharpe

Weekly Sharpe of S1 net -0.066 over 993 weeks; trials 403 (15 books and
18 IC tests this round, plus about 370 reconstructed from rounds 1-16, a rough count); the expected
maximum Sharpe under no skill is +0.157 a week. Deflated Sharpe 1.2e-12: no evidence of skill.

## Integrity

* Leak check: S1, N2, S1-10 and S2 rebuilt on 1999, 2011, 2019 and 2024 signal days with every later price
  hidden were identical (`leak_check.json`).
* Entry is the first open after the signal close; exits the open five sessions later (`tests/test_rr17.py`).
* No outcome column enters a signal; news uses filings dated on or before the signal day; the earnings screen is
  the causal 84-98-day proxy, not future filing dates.
* All 421 tests pass.

## Deviations

* Amendment 1 (before results): N2 follows the move (+e/sigma), as STRATEGY.md intends.
* STRATEGY.md's "earnings in the next 2 sessions" screen would need future filing dates; the protocol fixed a
  causal proxy instead.

## Limitations

* **Survivorship:** only 48 of 1,212 former members have prices; missing failures flatter buy-the-loser rules
  most, so the true result is if anything worse.
* **Classification:** today's GICS sub-industry and sector are applied to the past.
* Adjusted prices make the $5 and $5M screens slightly stricter in early years; current SEC ticker map with a
  first-filing check (re-used tickers before the CIK's first filing count as unknown).
* Costs are half-spreads only; impact is assumed zero (small account).

## What this means

As STRATEGY.md section 7 says for a fail: hold SPY or a broad index, keep QuantDesk as a research screen, and keep
the forward record running. A one-week residual reversal in point-in-time S&P 1500 stocks after 2007 is too weak
(IC +0.006) to pay even 3-10 bps half-spreads at weekly turnover.
