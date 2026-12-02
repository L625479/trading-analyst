# Round 41 result: with 244 more former members, the ranking holds, but rule B's net top-20 return falls to 8.5% a year with no alpha after beta

Protocol and amendments 1-4b (each written before the computation it governs; amendment 1 knowingly after the first
failure): `round41_tiingo_protocol.md`. Code: `tools/optimize/tiingo41.py`, `tools/optimize/divscan41.py`,
`tools/optimize/rebase41.py`. Tests: `tests/test_tiingo41.py`, `tests/test_divscan41.py`, `tests/test_rebase41.py`.
Outputs: `research/tiingo41/` (no key anywhere); before/after in `research/tiingo41/baseline/`.

## 2026-11-12: first batch added, production retrained (approved by the user that day)

**What changed:** only the price history and the retrain. The code, costs and rule B are the same. The forward
record, `data/published*` and prices from 2026-10-09 were not used for selection. Production now runs on this model
(trained 2026-11-12 20:02; 1,775 stocks scored in the backtest, up from 1,536).

### Decision

* **The ranking holds, slightly better.** Rank IC 0.0236 → **0.0264** (t 2.84 → **3.26**). The top decile's excess
  return is +5.45% → +5.51% a year. IC rose in 19 of 30 years: 1997-2015 0.0237 → 0.0258, 2016-2020 0.0274 → 0.0332,
  2021+ 0.0275 → 0.0261.
* **The top 20/50 were flattered by the missing companies.** Rule B, net of Abdi-Ranaldo costs, 2000-2026 chain:

| | Top 20 before | Top 20 after | Top 50 before | Top 50 after |
|---|---|---|---|---|
| One-year starts, mean | 9.88% | **8.96%** | 10.76% | **9.63%** |
| Chain CAGR | 11.51% | **8.50%** | 10.60% | **9.33%** |
| Worst drawdown | -74.7% | -78.6% | -72.5% | -70.1% |
| Beta | 1.34 | 1.30 | 1.25 | 1.23 |
| Alpha after beta | +3.35% (t 0.94) | **+0.58% (t 0.17)** | +2.14% (t 0.77) | **+1.00% (t 0.37)** |
| Sharpe (SPY 0.41) | 0.44 | **0.36** | 0.43 | 0.39 |
| Deflated Sharpe of alpha (independent-trials variance) | 0.020 | 0.003 | 0.014 | 0.005 |

* **Why (diagnosis only):** these runs use the new scores but never buy some of the added companies, which takes
  hindsight, so they are not strategies.

| Never bought | Top 20 chain CAGR | Top 20 alpha | Top 50 chain CAGR |
|---|---|---|---|
| none (= after) | 8.50% | +0.58% | 9.33% |
| all 244 added | 11.17% | +2.91% | 10.47% |
| the 150 that no longer trade | 10.44% | +2.28% | 9.54% |
| the 94 that still trade | 9.48% | +1.47% | 9.99% |

  Retraining on the same companies changed little: 11.17% against 11.51% before. The drop comes from the added
  companies reaching the top 20/50 and then losing. Both the failed or acquired companies and the small caps that
  left the index while still trading contribute.
* **Not finished:** even with this batch, 45% of 1997's S&P 500 members are priced (41% before); 2010, 77%; 2020,
  86%. December's batch (about 190 tickers) adds more, and both these estimates and the rule B baseline may move again,
  more likely down than up.
* **For rounds 42-44:** the rule B baseline is now the "after" column. Every candidate is compared with it on the
  same data.
* **The app's own backtest panel** (top 50, its simpler gross construction) moved the other way: CAGR 13.4% → 14.3%,
  alpha -0.8% → +0.9%. It is not the governing measure; the net rule B chain above is.

### The batch

* **Tiingo:** 480 tickers used in November, the cap. 452 histories were downloaded; 244 were confirmed as the same
  company during the index stint; 208 were refused (`refused.json`).
* **Added:** 1,207,352 rows. 18 unknown-return days in 15 histories are masked in the labels. None was held out for a
  refused stint.
* **Who they are:** 150 no longer trade. 94 still trade, mostly small and mid caps that left an index in 2021-2025:
  they are 87 of the 136 added members of 2021. Before 2011 every added member is a company that no longer trades.
  (`baseline/added_split.json`)
* **Correction:** ARI's history was replaced by Yahoo's own history of the same company during the retrain's refresh.
  Every Tiingo history is now kept out of the refresh (protocol, "Correction to 4b").
* **Checks:** the store keeps all 244 after the refresh (11.54M rows). The "after" snapshot is the new model's report.
  The full suite passes (553 tests).

## 2026-11-11: the cross-checks (earlier result)

At that point: 32 requests on 2026-11-11 (free plan: 50 an hour, 1,000 a day). 21 tickers were used that month
(cap 480):
* 10 cross-check stocks;
* 11 for the store-scan verification.

No departed company had been downloaded, and nothing in the store, models or forward records had changed.

### Decision (2026-11-11)

* **Phase 1 stays stopped.** Amendment 1's repaired check failed under its own fixed rules (3 of 10 pass), so the
  downloads did not start. The user decides how to proceed (below).
* **The store has a real but rare dividend error.** Yahoo records some spin-offs as stock splits with odd ratios and
  then leaves the earlier dividends unscaled, which inflates the past returns of those stocks.
  * Confirmed: **AT&T** (2022 WarnerMedia, x 1.324) and **Matson** (2012 separation from Alexander & Baldwin, x 2.09).
  * Correct: 10 of the other 12 sampled suspects.
* **README updated** (forward-record power), as approved.

### Amendment 1: the repaired cross-check (in-house adjustment from Tiingo's raw close, dividends and splits)

| Stock | Daily corr | Price-day gap | Dividend-day gap | Settled by Yahoo's dividends | Pass |
|---|---|---|---|---|---|
| AAPL | 0.99988 | +0.01% | +0.01% | | yes |
| MSFT | 0.99997 | -0.03% | -0.18% | | yes |
| JPM | 0.99966 | -1.65% | +5.00% | agree on 98% of ex-dates: store error | yes |
| XOM | 0.99884 | -3.64% | +3.90% | 100%: store error | no (corr, price days) |
| KO | 0.99932 | -3.25% | +2.54% | 100%: store error | no (price days) |
| GE | 0.99991 | -2.19% | +1.84% | | no (price days) |
| F | 0.99871 | -2.41% | -2.25% | 95%, not enough for the store-error rule (flagged 2000-08-03) | no |
| T | 0.99684 | -1.48% | -24.78% | 13% | no |
| CAT | 0.99871 | -7.53% | +8.07% | 100%: store error | no |
| PFE | 0.99777 | -3.23% | +3.70% | 100%: store error | no |

**Why the price-day and dividend-day gaps cancel.** The two sources date dividends one day apart for most stocks.
The store takes the drop on the day before Tiingo's ex-date (`crosscheck2_diagnosis.json`: mean difference -0.03 to
-0.06% on day -1, +0.02 to +0.06% on day 0). So the split into "price days" and "dividend days" is an artefact of my
design, and the gaps offset when combined.

**What the models actually use agrees closely.** The absolute difference in 25-session returns between Tiingo
(in-house) and the store, 1997-2026:

| Stock | Median | 99th percentile | Share above 1% |
|---|---|---|---|
| AAPL, MSFT, XOM, GE | 0.00% | 0.03-0.08% | 0.0-0.1% |
| KO, F, CAT, PFE | 0.00% | 0.11-0.17% | 0.0-0.5% |
| T | 0.00% | 0.92% | 0.6% (the store's dividend error) |
| JPM | 0.00% | 1.43% | 1.2% (all in 1997-2001) |

The daily correlations below 0.999 come from a handful of isolated bad days and the one-day dividend shift.

### Amendment 2: the store scan (read-only)

* **Mechanism found on AT&T.** Yahoo lists the true cash dividends ($0.44-0.52) but divided all pre-2022 prices by
  1.324. Its listed yields, and the store's adjusted returns built on them, are therefore 1.324 times too high: about
  +1.9% a year of false return before 2022. Comparing the store with Yahoo's own dividend list cannot detect this, so the
  method was revised before the scan ran.
* **Suspects:** 1,314 of 2,487 Yahoo split events since 2011, in 872 stocks, have a ratio that is not a small
  whole-number ratio (`divscan.csv`). Their sizes are upper bounds, valid only if the dividends were left unscaled.
* **Sample of the 12 largest suspects + AT&T,** checked against Tiingo's raw data (`divscan_verify.json`):

| Reading | Stocks |
|---|---|
| Unscaled (error) | **T** (x 1.324), **MATX** (x 2.10, 3 ex-dates) |
| Correctly scaled (store/Tiingo yield ratio 1.005-1.02) | NI, MDU (2 events), SLM, ABT, OPLN, DD (3 events), STWD, CXT, GE (3 events), CBSH (7 of 9 events) |
| Unclear | BGC (Tiingo has no matching pre-2018 dividends); CBSH's last two 5% stock dividends (the rule cannot tell 1.05 from 1 within 10%) |

* **Size of the problem.**
  * Confirmed errors: 2 of 13 sampled stocks, so likely a minority of the 872 suspects.
  * For an affected stock, the false return is about yield x (1 - 1/ratio): roughly 1-2% a year for every year
    before the event.
  * With a handful of affected stocks among ~1,500, the effect on rank IC and the top lists is negligible. For those
    stocks' own histories (and any Time Machine path holding them), it is not.
* **A complete list would need Tiingo raw data for each suspect:** about 870 tickers, nearly two months of the free
  plan, competing with the departed-company downloads.

### Options for the user (2026-11-11; phase 1 then went ahead under amendments 3-4b)

**Tiingo, phase 1.**
* (i) **Accept a criterion on what the models use (proposed now, after seeing the data):** each cross-check stock's
  99th-percentile 25-session difference within 0.5%, with known store errors (T) and pre-2002 JPM history excused. On
  this rule 8 of 8 pass. Then download the 480 departed histories (about 11 hours) and adjust them in-house, flagging
  corporate-action days. Integration and the retrain would still wait for your OK.
* (ii) Stop Tiingo here.

**The store.**
* (a) Correct AT&T and Matson now: rebuild their pre-event adjusted closes from raw prices with correctly scaled
  dividends. That changes their history, and the next retrain refits the affected windows.
* (b) First verify more suspects (spends Tiingo tickers).
* (c) Leave it and keep the disclosure.

### Deviations and limitations

* Amendment 1 was written knowing why the first check failed, and its price-day/dividend-day split turned out to be
  unworkable. Option (i)'s criterion is post hoc and is labelled as such.
* Which source is right about 1996 (KO, PFE, CAT, T) is unknown. The scored period starts in 1997-03, but 1996 feeds
  the features.
* The verification sample was the largest suspects, not a random draw, so 2 of 13 is not an unbiased error rate.
