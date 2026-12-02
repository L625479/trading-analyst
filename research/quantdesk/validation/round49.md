# Round 49 result: US stocks + ETFs, each holding <= 20%, all leveraged ETFs <= 15%: four recursive iterations, none passed; the zero-skill floor (11.8%) was never beaten

Protocol, amendments 1-3 and results: `round49_protocol.md`, each hashed before the numbers it governs
(`research/round49/protocol_hash.txt`).

| What | Where |
|---|---|
| Design | `research/round49/design_panel.json` (5 lenses and a judge); diagnoses `diagnosis_iter1.json`, `diagnosis_iter3.json` |
| Data | price store via `swing45.Data`; round 47/48 ETFs + RSP; SEC Form 4 data sets 2006q1-2026q1 (`tools/optimize/insider49.py`, approved by the user); alias table `ticker_alias49.csv` |
| Engine | `tools/optimize/port49.py` (mixed stock + ETF book, checked against hand calculations) |
| Tests | `tests/test_port49.py` (7) |
| Outputs | `research/round49/` (`summary_iter1-3.json`, `daily_iter1-3.csv`, `holdings_iter1-3.json`, `leak_check_iter1-3.json`, `pregate_iter4.json`, run logs) |

Prices before 2026-10-09 only. Nothing is adopted. The forward record from 2026-10-09 is untouched.

## The user's constraints, as implemented

* **Universe:** US single stocks (point-in-time S&P 500 members) and US-listed ETFs.
* **Each holding at most 20%:** an 18% target, trimmed at 19%.
* **All leveraged ETFs together at most 15%** ("don't rely on leverage too much"): a fixed 12% sleeve in the oldest
  S&P 500 2x/3x fund, banded at 10.5-13.5%.
* **No margin.**
* **No look-ahead:** walk-forward rules frozen and hashed before each run; leak checks identical with later data
  removed.
* **Costs:** spreads, $6.95 tickets through 2018 on a $100k account, 30% withholding.

## Results (2006-2025, net)

| Book | CAGR | Sharpe | Worst fall | 2006-15 / 2016-25 | Alpha vs EW universe + SPY (t) |
|---|---|---|---|---|---|
| FLOOR49: zero skill, 5 broad index ETFs + the 12% sleeve | **11.8%** | 0.52 | -61% | | |
| CTRL49: equal weight of the same stock universe + sleeve | 11.6% | 0.51 | -64% | | |
| SPY after withholding | 10.3% | 0.52 | -56% | | |
| It. 1 C1, 12-1 momentum, 12 names (defective universe) | 6.4% | 0.30 | -70% | -0.3% / 13.6% | -5.3% (-2.21) |
| It. 2 C1F, the same with the look-ahead defect fixed | 9.0% | 0.39 | -67% | 2.5% / 15.9% | -3.0% (-1.24) |
| It. 3 C2, insider-purchase clusters, governing (ghosts) | -0.5% | 0.04 | -78% | -6.7% / 6.1% | -11.5% (-4.99) |
| It. 3 C2 without ghosts (sensitivity) | 12.4% | | | | -0.8% (-0.42) |
| It. 4 C4, long-term reversal | not run: survivorship pre-gate failed (-4.0 points a year) | | | | |

Every candidate failed G0 (20%), G1 (2 points above the floor and the control) and G2 (alpha). The validity gates
(each holding <= 20%, leveraged ETFs <= 15%, no margin, no fund before launch, leak checks) passed every run.

## What each iteration taught (the recursion)

1. **C1, momentum.** It failed, and the diagnosis found a real look-ahead defect.
   * The $5 price floor and the $20M dollar-volume floor read closes the store had back-adjusted for later splits and
     dividends. That silently excluded the future winners momentum buys: NVDA until 2019, AAPL until 2009, AMZN, NFLX.
   * Both floors were removed (amendment 1).
2. **C1F, momentum on the fixed universe: 9.0%.**
   * It still lost to doing nothing. The 2009 rebound caught a low-beta book: +12.6% against +46%.
   * Concentration in 12 volatile names cost about 1 point of variance drag, and costs about 1.3 points.
   * The momentum family is closed.
3. **C2, insider clusters** (the one strong pre-2006 family never tested).
   * Among S&P 500 members the signal has no edge: IC -0.016 (t -0.8). Insider information sits in small firms.
   * In 2007-09 insiders bought falling banks, up to about 80% of the stock sleeve.
   * The governing -0.5% is inflated by a ghost rule that applied -30% every six months to unpriced members, a
     specification error against its own source. Even the most favourable reading (12.4%) fails.
4. **C4, long-term reversal.** It is the only remaining family whose pre-sample beat the control, but it buys exactly
   the losers whose later failures are missing from the price store (265 unpriced S&P 500 exits). Its own weights imply
   a survivorship charge of about -4 points a year, so by the registered pre-gate it was not run.

Defects found and fixed along the way, all re-checked:
* the adjusted-price floors (look-ahead);
* control re-runs charged tickets;
* S&P 500 membership matched by exact ticker string, which dropped BRK.B, BF.B and 15-30 renamed members a year;
* reused tickers priced with another company's history (BB&T, AmSouth, Realogy, Motorola Mobility and others);
* the CIK map using preferred-share tickers;
* ghosts not sold at index exit;
* alphabetical tie-breaks.

## Why 20% is out of reach under these constraints

* **The floor is 11.8%.** The 15% cap on leveraged ETFs buys only about 1.5-2 points over SPY.
* **20% needs about +8.5% a year of net stock-selection alpha** over the equal-weight S&P 500, an information ratio of
  about 0.7-0.9. Every signal this desk can build with pre-2006 support delivers 0-2%. The ML ensemble's top 20 has
  +0.6% alpha; momentum, insider buying and reversal have none here.
* **Survivorship.** Before 2014 the price store sees almost none of the S&P 500 companies that failed (44% of
  2006-2025 exits are priced). A stock rule that looks strong on these data is more likely flattered than skilled,
  which is why the ghost and pre-gate tests exist.
* **Only hindsight reaches 20%.** Across rounds 46-49, the only books that did were round 48's tech-heavy 3x book
  (21.4%, -72%) and round 46's leverage-plus-gold book. Both broke the leverage limit or were chosen knowing 2006-2025.

## Trial ledger

| Looks | Count |
|---|---|
| Design-panel overlay views | 28 |
| C1 | 1 |
| Diagnosis views (iteration 1) | 14 |
| C1F | 1 |
| C2 and its no-ghost version | 2 |
| Diagnosis views (iteration 3) | 3 |
| C4 | 0 |
| **Total** | **49, so N = 462 + 49 = 511** |

Pre-sample design runs (1999-2005, data cut at 2006-01-31) are logged separately.

## Limits

* **Survivorship.** 462 S&P 500 stints have no prices. Exits are priced 44% of the time; 2006-2013 almost never.
  * The G8 ghost stress and C2's ghosts bound the effect but cannot remove it.
  * A complete fix needs a paid point-in-time source with delisted prices (Norgate, Sharadar).
* **Defects not fixed (minor):**
  * D10: a few CSV members priced in the store but outside the tick list;
  * D11: insider joint filings and 4/A duplicates;
  * successor-name tickers (JEF, IR, WEN, TT).
* **Withholding on stocks** is approximated from SPY's dividend yield, because the store folds dividends into
  adjusted closes.
* **Unverified:** Firstrade access to 2x/3x ETFs from Taipei; the $0-commission date.
