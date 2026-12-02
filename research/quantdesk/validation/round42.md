# Round 42 result: no improvement demonstrated; the Tiingo source check failed, and it exposed errors in both sources

Protocol with amendments 1 and 2: `round42_protocol.md`. Code: `tools/optimize/tiingo41.py`, `diag42.py`,
`cand42.py`, `extra42.py`. Tests: `tests/test_tiingo41.py`, `test_diag42.py`, `test_cand42.py`. Outputs:
`research/tiingo41/`, `research/round42/`.

Nothing in production, the Time Machine defaults or the forward records was changed. All 513 tests pass. Every number is
on survivor-biased history. Three independent reviewers (code and leakage, statistics, completeness) checked the work;
their findings are folded in below (see "Audit").

## Decision against each gate

| Gate | Result |
|---|---|
| 1, predictive (t >= 3.83 on rank IC, top-decile, top-20 and top-50 excess vs matched control; same sign in 1997-2015, 2016-2020, 2021+; no year > 40%; positive in odd years) | **No candidate passes.** The highest t on any metric is 1.56 (K1, top 20); the highest under any reasonable Newey-West choice is 1.75. No candidate gained on all four metrics. |
| 2, Time Machine | **Not run:** it applies only after a gate 1 pass. Rule B as it stands is reported below. |
| 3, approval | Nothing to adopt. |
| Phase 1, Tiingo | **Stopped at the source cross-check** (round 41's fixed criteria): 7 of 10 stocks failed. Downloads did not start, so the survivorship effect on the baseline is still unmeasured. |
| Stop rule | Met after iteration 2 (iterations 1 and 2 passed nothing). 5 of 6 candidates used. |

"Fail" means no improvement was shown at the bar, not that the effects are zero. For example, K1's top-20 gain is
+0.42 pt with a 95% interval of [-0.11, +0.94]. Detecting it with 80% power at the 3.83 bar would take a true effect of
about 1.24 pt.

## Phase 1: Tiingo cross-check (failed) and what it found

The key file was present and non-empty (mode 600) and was sent only in the Authorization header; there was no 401 or
403. 17 requests were made, all for the 10 cross-check stocks; no departed company was requested. Pass needs daily
return correlation >= 0.999 and total growth within 2% for every stock.

| Stock | Correlation | Growth gap, Tiingo vs store, 1995-2026 | Pass | What `trace` found (`research/tiingo41/trace.json`) |
|---|---|---|---|---|
| AAPL | 0.99989 | -0.01% | yes | |
| MSFT | 0.99997 | -0.21% | yes | |
| GE | 0.99991 | -0.42% | yes | |
| XOM | 0.99888 | +0.10% | no | 2 days in 2003 (Tiingo shows a stale price) |
| JPM | 0.99963 | +7.34% | no | gaps in 1995-2001 only (pre-merger history) |
| KO | 0.98176 | -0.58% | no | 44 disagreeing days, all in **1996** |
| PFE | 0.97847 | +0.33% | no | 62 in **1996** |
| CAT | 0.98452 | -0.13% | no | 57 in **1996** |
| F | 0.98655 | -34.48% | no | **2000-08-03**, Ford's recapitalisation: Tiingo -25.6% (booked as a $5.40 dividend), store +9.8% |
| T | 0.98474 | -27.45% | no | 35 days in 1996; **2005-2021: the store gains about 0.32 x the dividend yield a year more than Tiingo** |

Readings:
* **1996:** one source has bad 1996 data for at least four large stocks. A third source would be needed to tell which.
  1996 is before the first score day, but it feeds features such as 12-month momentum.
* **Ford 2000:** Tiingo's adjustment is wrong on that day.
* **AT&T:** the store's error, not Tiingo's (the completeness reviewer's finding, confirmed by `trace`).
  * Tiingo's adjusted close equals a total return rebuilt from its own raw close and cash dividends.
  * The store's excess return equals the dividend yield x 0.324 every year. 1.324 is the split factor Yahoo applied
    for the 2022 WarnerMedia spin-off.
  * So the store credits each pre-2022 AT&T dividend at 1.324 times its size: about +1.5-2.3% a year of false return.
  * **Any stock with a spin-off treated this way is affected the same way in every backtest.** The store has not been
    scanned for this yet.

**Options for the user** (the check's thresholds were fixed beforehand, so this is your decision):
* **(a)** Amend round 41 so that adjusted prices are built in-house from Tiingo's raw close, cash dividends and split
  factors. Any day where an event coincides with a one-day move above 20% would be flagged for review, and the check
  would be judged on 1997 onward. This would be a new, written amendment.
* **(b)** Use a third source to settle disagreements.
* **(c)** Buy point-in-time data with delisted prices (Norgate, Sharadar, CRSP).

Separately, the store's spin-off dividend scaling deserves a read-only scan.

## Phase 2: why rank IC of about 0.023 gives only +0.5% at the top (the mechanism)

S&P members, every 5th session from 1997-03 to 2026-08. Each outcome runs from the next open to the open 25 sessions
later, measured as excess over the day's member mean (`diag.json`, `extras.json`).

| | All | 1997-2015 | 2016-2020 | 2021+ |
|---|---|---|---|---|
| Rank IC (t) | 0.0229 (3.35) | 0.0204 | 0.0298 | 0.0251 |
| Top decile excess per 25 sessions (t) | +0.53% (2.78) | +0.44% | +1.14% | +0.27% (1.16) |
| Gaussian arithmetic, mean of IC x cross-sectional sd x 1.755 | +0.48% | +0.39% | +0.79% | +0.47% |
| Top 20 / top 50 | +0.65% / +0.44% | +0.43% / +0.27% | +1.71% / +1.29% | +0.45% / +0.25% |
| Top decile: style part + residual part | +0.22 + 0.30 | +0.04 + 0.40 | +0.83 + 0.31 | +0.30 - 0.03 |
| Top decile median | +0.27% | +0.27% | +0.83% | -0.22% |

Mechanism, as far as the data can tell:

1. **The IC is small; the top is not wasting it.**
   * The top decile earns what the arithmetic of the IC predicts: +0.53% against +0.48%, a gap of +0.05 pt (t 0.55)
     that cannot rule out ±0.17 pt either way. Against a linear fit it earns slightly more (+0.15 pt, t 1.7).
   * Decile means rise monotonically (rho 0.99).
   * A +2% top decile would need an IC of about **0.09**, four times today's (from the observed top-to-IC ratio).
2. **The top is ordered as well as the rest of the list.**
   * IC inside the top quintile is 0.012 (t 2.1), against 0.013 inside the bottom quintile.
   * A uniform Gaussian link predicts about 0.01-0.02 there.
   * The low figure is what narrowing the range does. It is not evidence that the top is badly ordered. (A first
     draft said it was; the statistics reviewer corrected it.)
3. **Half of the top decile comes from the most volatile third of stocks (50%), and from the highest-beta third (50%).**
   * Volatility terciles (low/mid/high): IC 0.028 / 0.022 / 0.021. The gap is not significant (high minus low t
     -0.91).
   * Within-tercile top-decile excess is *highest* in the high-volatility tercile: +0.51 pt against +0.37 pt in the
     low tercile (larger dispersion).
   * Beta terciles: IC 0.026 / 0.030 / 0.014.
   * Dollar-volume terciles (the size and liquidity proxy; no market cap was used): IC 0.017 / 0.028 / 0.022.
4. **About 42% of the top decile's excess is style tilts** (volatility, beta, reversal; t 1.5). The rest is
   stock-specific (t 4.0).
   * The style share differs by era, but the per-era style parts are noisy (t 0.2 / 1.9 / 1.6).
   * The eras also coincide with universe changes: S&P 500 to 2010, about 900 names in 2011-2020, S&P 1500 from 2021.
     They should not be read as regimes.
5. **The top churns.** Of each day's top decile, 47% is still there after 5 sessions, 38% after 10 and 26% after 25.
6. **"A few names carry it" is ordinary stock-return skew.** Dropping each day's best outcome costs every decile about
   0.065-0.067 of its own standard deviation. The top decile loses more points (0.70 against 0.54-0.58) only because it
   is more volatile.

## Phase 3: candidates (paired gain vs matched control, Newey-West t with 10 lags; bar 3.83)

| Key | Mechanism | Control | Rank IC | Top decile | Top 20 | Top 50 |
|---|---|---|---|---|---|---|
| K1 top-decile classifier | train for the top directly | L0 regressor | -0.0153 (-1.50) | +0.25 pt (1.12) | +0.42 pt (1.56) | +0.27 pt (1.33) |
| K2 VIX-gated style | keep style only when VIX is high | E0 | +0.0001 (0.04) | -0.07 pt (-0.60) | -0.12 pt (-0.77) | -0.04 pt (-0.46) |
| K3 min(mlp, ridge) | both members must agree | E0 | -0.0004 (-0.33) | -0.06 pt (-2.59) | -0.04 pt (-1.27) | -0.04 pt (-1.88) |
| K4 calibrated cells | rank by the expected excess learned earlier | E0 | -0.0087 (-1.55) | -0.09 pt (-0.98) | -0.08 pt (-0.78) | -0.02 pt (-0.26) |
| K5 ensemble + net issuance (corrected) | slow, independent firm signal | E0 | +0.0037 (1.23) | +0.01 pt (0.09) | -0.01 pt (-0.12) | -0.03 pt (-0.37) |

* **K1** moved the top in every era, but its top decile sits at the 90th volatility percentile (its control L0's at the
  70th, the ensemble's at the 62nd). 72% of its top-decile gain is 2009; without 2009 the gain is +0.07 pt (t 0.39). It
  costs 0.015 of IC. It is a volatility bet that paid in one rebound.
* **K5** confirms round 40: outside data lifts IC in the middle and bottom of the list, not at the top.
* K3's t of -2.59 on the top decile is not significant after counting this round's 20 tests (Bonferroni p 0.19).
* Overlap with spent ideas: K1 is close to the zoo's LambdaRank model and round 40's rank target; K3 is a combiner
  variant (rounds 6 and 40); K5 is part of round 40's XC and the live combo record.

## The Time Machine rule as it stands (rule B; round 38's series; deflated at N = 388)

| | 20 names, 2012-26 | 40 names, 2012-26 | 20 names, 1998-2011 | 40 names, 1998-2011 |
|---|---|---|---|---|
| Beta to SPY | 1.30 | 1.25 | 1.34 | 1.26 |
| Sharpe over T-bills (SPY) | 0.61 (0.83) | 0.65 (0.83) | 0.42 (0.15) | 0.46 (0.15) |
| CAPM alpha a year, with the T-bill rate (t) | +0.3% (0.06) | +0.4% (0.10) | +9.5% (2.2) | +9.8% (3.0) |
| Deflated Sharpe of alpha: round 38 trial variance / independent trials | 0.14 / 0.00 | 0.15 / 0.00 | 0.87 / 0.23 | 0.97 / 0.50 |
| Deflated Sharpe of active return over SPY, same two | 0.37 / 0.01 | 0.39 / 0.02 | 0.88 / 0.23 | 0.97 / 0.48 |

* 1998-2011 has the most missing failed companies, so it is flattered.
* Round 38's cost table omits the T-bill rate in its alpha (about 0.5% a year too low). Even so, each extra 10 bps a
  side costs about 1.4% a year, so at 25 and 50 bps the 2012-2026 alpha is negative.
* The two deflation versions bracket the truth: the 388 looks are partly correlated, so they are not 388 independent
  trials, but they are not 19 near-copies either.

## How long the forward records need

Status: no outcome since the 2026-10-09 hold-out is complete yet; the first is due about 2026-11-16. Stack, stack3,
combo and nonsp have 22 days pending each. The 10 completed pre-hold-out days (2026-09-18 to 10-02) show rank IC -0.070,
which is 0.4 independent periods and means nothing.

Periods are 25 sessions, about 10 a year. The standard deviation per period comes from 1997-2026, using both the
independent-period estimate and the long-run estimate that allows for overlapping cohorts:

| Edge (backtest size) | Expected t 2 | 80% power at 5% | Expected t 3 |
|---|---|---|---|
| Rank IC +0.023 | 91-110 periods (9-11 yrs) | 179-215 (18-21 yrs) | 205-246 (20-25 yrs) |
| Top decile +0.53% | 128-177 (13-18 yrs) | 251-347 (25-35 yrs) | 288-398 |
| Top 20 +0.65% | 153-212 (15-21 yrs) | 300-416 (30-42 yrs) | 345-477 |

These are lower bounds: the backtest edges are flattered by survivorship and by selection. The README's "about four
years" is too optimistic. A proposed rewording waits for the user. Within a few years the records can expose a clear
failure; they cannot confirm an edge this small.

## What would change the conclusion

Information the models have never had, with long point-in-time history:
* dated estimate revisions;
* options-implied measures (skew, implied minus realised volatility);
* failed and acquired companies' prices with correct corporate-action adjustments.

The free sources tested either do not reach the top of the list (FINRA, issuance, 10-K text, analyst data) or, in
Tiingo's case, failed the adjustment check.

## Audit (three independent reviewers) and what was done

* **Code and leakage: no leak that changes a result.**
  * Outcome timing, the K1/L0 purge (0 of 4.3M training labels reach the scored year), K4's history, the VIX gate,
    issuance timing, the score alignment and the evaluator all reproduce exactly.
  * Fixed:
    * K5 normal scores were ranked across all days instead of within each day. Rerun as a disclosed correction; still
      fails.
    * The Tiingo key from the environment was not stripped, and a malformed key could appear in a traceback. Now the
      key is stripped and validated, network errors are caught without their text, the request spacing survives a
      restart, and days are counted in UTC. Four new tests (513 in all).
  * Disclosed:
    * K2's style cleaning and D4-D6 use dollar volume and Amihud illiquidity. Production excludes these as inputs
      because dividend-adjusted prices carry future dividends; K2 failed anyway.
    * K4's cutoff was the first grid day, not 1 January. A strict rerun gives the same result.
    * Ties are broken differently in deciles and in the top 20/50 (the same for both arms).
* **Statistics: verdicts reproduce to the digit, and no Newey-West choice changes them** (largest positive t 1.75).
  * Corrected in this report:
    * the top-quintile reading (range restriction);
    * the volatility-tercile IC gap (not significant);
    * the 5-session turnover;
    * the IC needed for +2% (0.09, not 0.125);
    * the power (correlated periods and 80% power);
    * the deflated Sharpe (both variances, and alpha with the T-bill rate);
    * the headline ("no improvement demonstrated", with intervals).
  * Advice for future gates: Bartlett weights with 10 lags understate the long-run variance by 10-18% against
    Hansen-Hodrick with 4 lags.
* **Completeness:**
  * AT&T's gap is the store's dividend scaling, not Tiingo's (now traced and reported).
  * 7 of 10 stocks failed, not 5.
  * The JPM/CAT/XOM gaps are now traced.
  * Beta and dollar-volume buckets, the size proxy, the D3 numbers, the forward-record status, the 1998-2011 rule B
    figures and the test count are now reported.
  * The ledger has been updated.
* **Not fixable now:**
  * Amendment 1's timing can only be shown to fall within the 2 minutes between the diagnosis and the first candidate
    run (files keep only their last modification time). From the next round, each amendment will be logged with a
    timestamp and hash before it runs.
  * The odd-year check is a split-half sign check, not an out-of-sample confirmation. Nothing was selected on even years
    this round, and the odd years were also used in the phase 2 diagnosis.

## Deviations

* K1's control is a harness LightGBM regressor (L0, yearly refits), not production. Both were trained in the same job
  with identical rows, inputs and seed.
* Issuance exists from 2010-04, not 2013 as amendment 2 says, so K5 differs from E0 from 2010.
* 7 extra Tiingo requests (all cross-check stocks, no new tickers) were used to trace the failure. The raw prices are in
  `research/tiingo41/crossraw/`.
* Size was measured by dollar volume, not market value.

## Limitations

* **Survivorship:** prices exist for 39-97% of members by year, and the Tiingo fix is blocked. Every number here is an
  upper bound.
* **The store itself mis-adjusts at least one spin-off stock (AT&T),** which inflates its past returns. The extent
  across the store is unknown.
* Phase 2 uses today's industry and style definitions applied to the past. The eras coincide with changes in the index
  universe.
