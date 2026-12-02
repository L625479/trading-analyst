# QuantDesk: what it is and what its own research found

Digest for the analyst, written 2026-12-02 from the user's QuantDesk folder (`~/QuantDesk` on the Mac):
its README, `data/model_report.json` (models trained 2026-11-26) and the validation records in
`data/validation/`. Key records are copied to `validation/` next to this file (local paths shortened to `~/`).
Numbers are QuantDesk's own; nothing was re-run here.

## 1. What QuantDesk does

* A local app (Flask + web UI at 127.0.0.1:8765) that updates **Tue–Sat 06:30 Taipei** (retry 09:00) after the US close.
* **Universe:** S&P 500 + 400 + 600 (~1,500 stocks), point-in-time membership. It also scores ~3,900 other US
  stocks, but its own check shows the models **do not work there** (rank IC −0.02, t −1.1); those are not exported.
* **Question asked:** each stock's return over the next **25 trading days relative to its own industry**, judged
  against the average S&P 1500 member. Market direction is **not** predicted.
* **Inputs:** 73 price/volume features (momentum and reversal 1 day–12 months, volatility, beta, skew, lottery,
  liquidity, trend vs moving averages, RSI/MACD/Bollinger, 52-week distance, overnight vs intraday, seasonality,
  VIX/market regime, and each feature's daily cross-sectional percentile). No fundamentals: SEC fundamentals were
  tested and did not help at a one-month horizon.
* **Models:** neural net (1×32, 3 seeds), ridge, LightGBM regression, LightGBM LambdaRank, logistic. **Main = ensemble**
  (average of the neural net's and ridge's daily ranks). Walk-forward, monthly refit on all earlier history with a
  25-day gap; weekly retrain on the Mac (25–55 min, 5–6 GB RAM, models cached in `~/.cache/trading_system`).
* **Output per stock:** score 0–100 (percentile among members that day), rank, each model's score, how many of the
  5 models put it in their top 10% (`agree`), and the score band's historical 25-session result vs the average member.

## 2. Validation, current numbers (1997-03 to 2026-10, walk-forward, point-in-time members)

| Model | Rank IC | t | Last 3 years | Top-decile excess / yr |
|---|---|---|---|---|
| Ensemble (main) | 0.028 | 3.5 | 0.041 | +6.0% |
| LightGBM | 0.032 | 4.1 | 0.027 | +5.1% |
| Ridge | 0.027 | 3.5 | 0.036 | +4.7% |
| Logistic | 0.025 | 3.3 | 0.035 | +4.7% |
| Neural net | 0.022 | 2.7 | 0.034 | +5.4% |
| LambdaRank | 0.020 | 2.2 | 0.006 | +6.5% |

* Ensemble IC by era: positive in most years, but **negative or near zero in 2007, 2012, 2014, 2017**; 2007–2015 was weak
  overall. Nested (model picked each January from earlier years only): mean IC 0.030, positive in 24 of 29 years.
* **Top-50 backtest** (ensemble, equal weight): CAGR 14.6% vs 11.6% for the average member, but **Sharpe 0.65 = the
  benchmark's 0.65**, beta 1.21, max drawdown −67%. The extra return is mostly extra market risk.

## 3. Why the honest edge is smaller than those numbers

1. **Survivorship.** Yahoo has almost no prices for companies that were acquired or failed. Share of real index
   members with prices: 44% in 1997, 76% in 2010, 85% in 2020, 96% in 2026. Older years are flattered. Adding 244
   former members from Tiingo (round 41) cut the selling rule's net top-20 return from 11.5% to 8.5% a year, with
   alpha after beta +0.6% (t 0.17). (`validation/round41_tiingo.md`, `point_in_time_2026-10-11.md`)
2. **After beta and realistic costs there is no lead over SPY since 2012** (round 38): alpha after beta about 0% a year
   at 10 bps a side and negative at any higher cost; the stocks the rule trades cost ~1.4–1.6× the average member to
   trade. SPY's Sharpe (0.83) beat the rule's (0.61–0.65). (`validation/round38_audit.md`)
3. **Multiple testing.** More than 500 looks at the same 1997–2026 history (8,000+ counting round 51's day-trading
   grid). The bar QuantDesk now applies is t ≈ 3.8–3.9; nothing since round 26 has cleared it.
   (`validation/trial_ledger_2026-10-30.md`)
4. **Small per-stock effect.** In the last five years, the top score band (95–100) beat the average member by only
   **+0.1% per 25 sessions** and did so 49.5% of the time; the bottom band (0–5) lagged by −0.7% (45.5%). Bands 60–95
   sit at +0.15% to +0.26%. **The low end carries more information than the top.** (`data/quantdesk/snapshot.json`
   → `score_bands`)
5. **Price-data errors.** Round 42 found the price store over-credits dividends for stocks with Yahoo-scaled spin-offs
   (e.g. AT&T +1.5–2.3%/yr false return pre-2022) and bad 1996 data in some large caps. (`validation/round42.md`)

## 4. The clean forward record

* No model choice may use data from **2026-10-09** on; every day's scores are saved once and judged 25 sessions later.
* As of the 2026-11-30 export: **1.0 independent 25-session period**, ensemble forward IC −0.12. One period is mostly
  luck. QuantDesk's own power estimate (round 42): with a true IC near 0.023, the forward record needs **about
  9–11 years** to reach t = 2. Read it as a tripwire for a clear failure, not as proof.
* Side forward tests (all "collecting", 0.4 periods): stack (ensemble + FINRA short-volume ratio), stack3 (+ days to
  cover), combo (+ net share issuance), nonsp (issuance + 10-K text for non-S&P stocks).

## 5. What QuantDesk tested and rejected (use as negative knowledge)

| Idea | Result | Record |
|---|---|---|
| SEC fundamentals (profitability, value, earnings surprise) in the model | No help at 1 month | README round 2 |
| Bigger nets, more epochs, recency weights, other targets/horizons, model blends | No candidate passed | rounds 5–13, 25, 40 |
| Earnings-window premium; model better around earnings | Suggestive (t ≈ 3.0) / fail | round 18 |
| "Buy the dip" fixes; residual reversal | Fail | rounds 17, 20 |
| Short interest (days to cover) | IC +0.025 (t 2.9) on S&P, did not replicate elsewhere | round 22 |
| Net share issuance (buybacks good) | Passed its bar (S&P t 2.6, non-S&P t 4.4) → forward test only | round 26 |
| 13F breadth, managers' best ideas | Fail | rounds 27, 28 |
| Analyst revisions, price targets, earnings surprise in the combo | Fail / too weak | rounds 31–33 |
| Earnings press-release tone (8-K) | Fail (IC +0.002) | round 44 |
| Sector caps, inverse-vol weights, timing rules, bonds or index shorts as cushions | Fail; T-bills as the risk dial | rounds 29, 36, 37, 39 |
| Swing trading 3–15 sessions on price/volume | No edge (alpha −12%/yr out of sample) | round 45 |
| 20%/yr target with ETFs, 2–3× funds, stock+ETF books | Not met by rules; only by leverage/hindsight | rounds 46–50 |
| Day trading (gaps, ORB/VWAP, oversold bounces) | Gaps **reverse** intraday; no strategy passed out of sample | round 51 |

## 6. Paper records that run beside the screen (context only, unvalidated)

* **RPTG5R** (trend risk parity SPY/TLT/GLD at ~2× gross; round 46): 20% CAGR 2006–2025 "met by exposure, not skill"
  (gold chosen with hindsight, deflated Sharpe 0). Forward paper record since 2026-10-13: −14.0% vs SPY −5.8%.
* **R5P1-A** (3× index-fund oversold gap-down bounce, day trade; round 51): passes only on the data used to build it;
  4.2% CAGR on never-seen 2003–15. Paper record collecting.

## 7. What the analyst can rely on

* **Reliable:** the score is a reproducible cross-sectional ranking built with strict walk-forward timing and
  point-in-time members. Useful to show *where a stock sits* among its peers on momentum/reversal/risk features.
* **Weak but real (backtest):** a rank IC of ~0.02–0.03, positive in most years, strongest in small caps
  (S&P 600 ~0.036 vs S&P 500 ~0.015 since 2021, per the 2026-10-11 README snapshot).
* **Not shown:** that following the top scores beats SPY after risk and costs; that a single stock's score predicts
  that stock; anything about market direction, sectors or ETFs.
