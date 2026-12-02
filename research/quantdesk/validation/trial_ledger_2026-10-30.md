# Trial ledger: how many times the 1997-2026 history has been looked at (2026-10-30)

Why: every extra idea tried on the same history raises the chance that the next "pass" is luck. Bailey and Lopez de
Prado (2014) show that the best of N tries has an expected Sharpe ratio that grows with N even when nothing works;
Harvey, Liu and Zhu (2016) argue that a new factor should clear t of about 3 for that reason. This ledger counts the
looks so that any future result can be deflated by the right N. Counts are from the records in `data/validation/`
and the project notes; "about" means counted from prose, not from a results file.

| Round (date) | Question | Looks at the history | Outcome |
|---|---|---|---|
| v3 (09-25) | features, target, window, retrain rhythm, model line-up | about 150 experiments, 2016-2023 dev; 2024-26 exam once | new zoo adopted; exam kept 40% of dev IC |
| 2 (10-02) | every year a test year; SEC fundamentals; industry-relative target | about 25 | industry-relative target adopted; fundamentals rejected |
| Holding studies (10-02/03) | when to sell | about 30 rules x every 10th start | rule B (sell below 60, every 10 sessions) adopted |
| 3, 4 (10-09/10) | residual momentum, volume shocks; IC loss, label overlap | about 12 | none |
| 5 (10-11) | on point-in-time data: window, target, neutralising, ExtraTrees, ensembles | 8 | expanding window adopted (paired t 2.54, below the pre-set 2.60; the user chose to adopt) |
| 6 (10-11) | which models in the ensemble | 31 combinations | none |
| 7-12 (10-12..14) | execution-aligned variants, recency weights, MLP epochs, FINRA long flow, dynamic policies | about 40, stricter HAC t >= 3.0-3.2 | none |
| 13 (10-14) | train only on bigger companies | 3 | none (a Size filter was built) |
| 14-15 (10-14/15) | SEC filings, guidance | not counted | none |
| 16 (10-15) | why the Time Machine cannot beat the market | 3 | none |
| 17 (10-16) | weekly residual reversal, long/short | 1 | failed |
| 18-19 (10-16) | earnings window; stack of 4 free signals | 5 | FINRA short volume became a forward test |
| 20 (10-16) | "buy the dip" fixes | 3 | failed |
| 21-22 (10-16) | later-start training; index minus worst fifth; short interest | 3 | failed; days-to-cover forward test |
| 23 (10-17) | Lazy Prices (10-K text) | 1 (+ controls) | non-S&P forward test |
| 24 (10-19) | FINRA flow added to the ensemble in the Time Machine | about 4 | not adopted |
| 25 (10-23) | target horizon, seeds | 4 | failed |
| 26 (10-23) | net share issuance | 1 | passed the bar; combo forward test |
| 27, 28 (10-23) | 13F breadth; 13F best ideas | 2 | failed |
| 29 (10-29) | sector cap, inverse-vol weights | 3 | failed |
| 30-33 (10-29/30) | dividend month; analyst revisions and surprise; surprise in the combo; price targets | 6 | failed |
| 34-37 (10-30) | 40 names, skip beta / vol fifth; more calm variants; timing rules; bonds | 13 | 40 names (opt-in), T-bill share (dial) |
| **38 (10-30)** | **audit; then E1 (skip the widest-spread fifth), approved by the user** | **1** (E1 only; the audits add none) | deflation, trading cost, risk lens; E1 passed the letter of its rule (dev +0.09%/yr, t 0.14) and was not adopted (`round38_e1_spread_filter.md`) |

Distinct strategy variants run on the 2012-2026 Time Machine in rounds 29-36: **19** (20 with E1) (counted from
`research/round29..36`). Their annual Sharpe ratios differ by only 0.06 (they are highly correlated), so the deflation
in `round38_audit.md` is generous; the model-level search before round 29 adds well over 200 further looks.

## Adopted under a bar below what the count now asks for

* Expanding window (round 5): t 2.54 against a pre-set 2.60.
* Rule B and its 60/10 settings (holding studies): chosen from a grid on the same history.
* Opt-in 40 names and T-bill share (rounds 34, 36): risk dials with a known price, not return claims.

## Rules from here (process)

1. The clean hold-out starts 2026-10-09. Nothing from that date on is used to choose anything.
2. No new return or construction test on the 1997-2026 history until the forward record has four completed
   25-session periods, unless the user asks; any such test is labelled a further look at spent data and added here.
3. A test that can only lower a headline (cost, deflation, stress) does not add to the ledger.
4. Changes to the main ranking or the Time Machine default are judged on the forward record. The stack, combo and
   nonsp protocols fix their own stop and review points.

## Additions after the ledger was written

| Round | What | Looks | Outcome |
|---|---|---|---|
| 39 (10-30) | keep the stocks, short SPY or the average member, instead of T-bills (h 0.1-0.4) | 2 indexes x 4 sizes | failed; T-bill dial stays (`round39_hedge.md`) |
| **40 (10-30, user request)** | **IC search-and-audit loop: model combiners, 7 LightGBM settings, outside-data blends** | **24** (+1 rerun after a target bug) | **nothing passed; stop rule met after iteration 2** (`round40_ic_loop.md`) |
| 41 (10-30 / 11-11) | Tiingo prices of former members (data, not a test) | 0 | source cross-check failed 7/10 (`round41_tiingo.md`); the user then accepted option (i); see 41b |
| **42 (11-11, user request)** | **diagnosis of the top decile (descriptive, D1-D7); budget of 6 candidates. Iteration 1: K1 top-decile classifier (vs L0), K2 VIX-gated style (vs E0), K3 min of mlp/ridge ranks (vs E0); iteration 2: K4 calibrated cell means (vs E0), K5 ensemble + issuance (vs E0)** | **5 candidates + the phase 2 diagnosis (D1-D7) that shaped them** (bar for N = 388: t 3.83; counts here are a lower bound) | **nothing passed; best t 1.56; stop rule met after iteration 2** (`round42.md`) |
| 43 (11-11, user request) | Time Machine rule chosen each year from earlier years at the Abdi-Ranaldo cost (T1, 19-rule menu inside) | 1 (N = 389) | failed gate 2: top 20 +1.36%/yr (t 1.54), deeper worst fall; B stays (`round43.md`) |
| 44 (11-11, user approved the SEC download) | tone of earnings press releases (8-K Item 2.02): TONE, DTONE; stage A evidence bar, then gate 1 | 2 signals (N = 391); no candidate reached gate 1 | failed stage A on the S&P set (2005-2026): DTONE IC +0.0016 (t 0.56), TONE +0.0060 (t 1.16, 2021+ negative); other-US set not downloaded (user-approved rule); stage B not run (`round44.md`) |
| 41b (11-12, user approved integration + retrain) | 244 Tiingo histories of former members added; production retrained (data, not a test) | 0 | IC 0.0236 -> 0.0264 (t 3.26); rule B top 20 net chain 11.51% -> 8.50%, alpha +0.58% (t 0.17): the new baseline (`round41_tiingo.md`) |
| **45 (11-13, user request)** | **long-only swing strategy, hold 3-15 sessions, price and volume only: 3 signals alone (trend pullback PB, breakout BO, volume-confirmed move VS), BO's sign flipped on design data, baseline B0, iterations M1 (HMM regime filter), E2 (hold 10 sessions), M2 (ridge), A2 (252-session-high signal)** | **9** (N = 400; Bonferroni t 3.84). Overlaps flagged: flipped BO is round 17's reversal family, M1 round 36, M2 round 25 | **no honest edge found: best variant E2 fails all 8 pre-registered gates out of sample (net win rate 50.2% vs 50.0% random, alpha -12.3% a year, t -3.66); gross pullback edge decayed to zero after 2016; stop rule met after iterations 3-4** (`round45.md`; results site `QuantDesk.command`) |
| **46 (11-18, user request; recursive by the user's later instruction)** | **several logics (SPY trend, RSI(2) dip, turn of month, trend-filtered Treasuries, stock momentum, stock oversold, model-picked stocks), regime maps (fixed and walk-forward), volatility targets, risk parity of SPY/long bonds/gold with trend filters, walk-forward meta-selectors; 6 iterations, each written as an amendment before it ran; audited by 4 reviewers** | **31 variants and 35 looks (N = 435; Bonferroni t 3.86), including 3 looks for the user's 2026-11-16 side study of SPY/TLT/GLD** | **target (20% CAGR 2006-2025) not met by the walk-forward headline MS4 (16.9%); the realistic recipe RPTG5R (trend risk parity SPY + TLT + gold, ~2x gross) made 20.0%: "met by exposure, not skill" (multi-asset alpha t 2.57, deflated Sharpe 0.00; gold chosen with hindsight; 2006-2023 17.2%); the loop stops on this history pending a forward record or out-of-window data** (`round46.md`) |
| **47 (11-18, user request: US-listed ETFs/stocks on Firstrade, 20% weight ceiling, leverage only via real leveraged ETFs, no margin)** | **rule-defined 27-slot ETF universe; S1 block risk parity, S2 cross-asset momentum, S3 US sector rotation, C47 blend, MS47 walk-forward selector; iteration 2 (post-hoc book-layer fixes); 2 hindsight references** | **13 (N = 448; Bonferroni t 3.86)** | **target not met: walk-forward headline 5.5% (iteration 2: 4.7%) vs static SPY/TLT/GLD 7.5% and SPY 10.3% after withholding; even the hindsight all-in leveraged US equity book makes 17.1% with an -81% fall; two engine defects found and fixed (phantom churn, sliver of margin); audit confirms** (`round47.md`) |
| **48 (11-19, user request: allow 3x leverage, no look-ahead into the test set; 20% ceiling, no margin)** | **sector and 2006 SPDR industry funds with their 2x/3x versions added by rule; L1 leveraged trend core, L2 leveraged industry momentum, L3 volatility brake, C48 blend, MS48 walk-forward selector, SPLIT48 train 2000-15 / test 2016-25; iteration 2 (post-hoc: leverage lock, 200-day filter alone, momentum buffer); 2 hindsight references** | **14 (N = 462; Bonferroni t 3.87)** | **target not met: headline 6.1% (iteration 2: 8.9%), best rule book 12.1%, test-set split 13.2%; every rule book below doing nothing (always 3x broad indexes: 16.5%, -82%); 20% only in a hindsight tech-heavy 3x book (21.4%, Sharpe 0.62, -72%)** (`round48.md`) |
| **49 (11-19, user request: recursive research; stocks + ETFs, each holding <= 20%, all leveraged ETFs <= 15%, no margin; EDGAR Form 4 download approved)** | **design panel (28 overlay views logged); it. 1 C1 12-1 momentum, 12 S&P 500 names; it. 2 C1F after the adjusted-price look-ahead fix; it. 3 C2 insider-purchase clusters (+ no-ghost version); it. 4 C4 long-term reversal stopped by its survivorship pre-gate; 17 diagnosis views** | **49 (N = 511; Bonferroni t 3.90)** | **target not met: C1 6.4%, C1F 9.0%, C2 -0.5% (12.4% without ghosts; insider IC -0.016 in the S&P 500), C4 not run (implied survivorship charge -4.0 pts/yr); the zero-skill floor (5 index ETFs + 12% 3x S&P) 11.8% and the same-universe EW control 11.6% were never beaten; defects fixed: adjusted-price floors (look-ahead), membership matching, reused tickers, control tickets** (`round49.md`) |
| **50 (11-21, user request: relax a constraint; all leveraged ETFs <= 50%, worst fall <= -50% binding; recursive)** | **rules designed on 1999-2005 with simulated leveraged ETFs (41 design runs, no 2006+ return), frozen and tested once on 2006-2025: VMLC inverse-variance half-Kelly + drawdown governor, TSKB two-speed trend + Kelly sleeve on a 1x stock/TLT core, RPIVC risk parity of 3x S&P / 3x Treasuries with a correlation gate; diagnosis (+1 blend look); corrected VMLC-D/TSKB-D frozen but not run** | **4 (N = 515; Bonferroni t 3.90)** | **target not met, stopped as infeasible: VMLC 5.2% (-27%), TSKB 11.0% (-35%), RPIVC 10.8% (Sharpe 0.65, -41%); all pass the -50% gate by holding less beta, not by skill; FLOOR50 (always ~1.9x) 14.8% at -73%; with gross capped at 2.0x, 20% is out of reach at any drawdown limit** (`round50.md`) |
| **51 (11-28/29, user request: day trading, flat by the close, ETF-only shorts, Firstrade chart indicators; recursive)** | **Step 1 momentum test; 4 iterations: literature rules, 4 design-only family searches (stock gap fades, ETF, oversold, hourly ORB/VWAP), walk-forward selector, recent-regime searches, optimisation of the index oversold bounce (sizing, breadth, extra legs); Yahoo intraday bars fetched with approval** | **7,640 (N = 8,155; Bonferroni t about 4.5)** | **momentum fails (gaps reverse); no strategy met CAGR 20% / Sharpe 1.2 / win 70% / 300 trades out of sample; best R4B-U1 passes only on 2016-26 dev data (22.2%, 1.45, 85%) and makes 4.2% / Sharpe 0.26 on never-seen 2003-15** (`round51.md`) |

