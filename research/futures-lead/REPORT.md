# Are index futures a leading indicator of US stock prices?

*Data to 2026-12-02. Code: `research/futures-lead/code/lead_lag.py` (re-runs from the cached data in `data/`; `--refresh` re-downloads). Every number below is in `output/results.json`. Figures in `figs/`.*

> **User decision (2026-12-03):** the VIX term structure (§7) is added to the platform; using futures as a leading indicator (§2–§6) is on hold, so the platform does not show it (`config/universe.yaml` `futures_lead: false`).

## 0. Verdict (read this first)

| Horizon | Do futures lead cash? | Evidence | Usable on the platform? |
|---|---|---|---|
| Seconds to 1 minute | Barely, and only against the computed index | ES 1-min return leads ^GSPC by one bar (corr 0.036, t 2.59); vs SPY t 2.02; at 5 min nothing (t 0.7–1.0). 7 and 60 days of bars only | No (too fast for a twice-daily report) |
| **Overnight → the open** | **Yes, strongly** | ES move from the 16:00 ET close to 09:00 ET explains **95% of the SPY opening gap** (slope 1.00, t 38.7, n = 582 days). Already at the 18:37 Taipei report time it explains **74%**; when that move is ≥ 0.5%, the gap has the same sign **95.5%** of the time (n = 134) | **Yes: as a forecast of the opening price, not of direction afterwards** |
| Open → close (same day) | No | ES overnight move vs SPY open→close: slope −0.12, t −1.14, out-of-sample R² 0.0003, sign hit 49.8%. 1993–2026 proxy (SPY gap): t 0.05 | No |
| Next 5 and 20 days | No | Overnight move: t −0.36 (5d), −0.18 (20d). Past 5/20-day futures return adds nothing over past cash return out of sample (OOS R² −0.5%, −1.2%) | No |
| Next 1 day, from the close | Small, real in the index, unstable in the ETF | The one-day change in the futures–cash gap at the close (futures settlement vs index close) predicts the next index day: t 3.59 (ES), 3.31 (NQ). Top vs bottom quintile: +18 vs −13 bp next day on the index, but only +13 vs −5 bp on SPY, and in SPY the pre-2013 coefficient is ~0 | Describe only |
| Basis vs fair value | Arbitrage, not information | Futures − fair value (rates minus dividends × time to expiry): sd 17 bp, 90% of days within ±26 bp; no predictive power beyond 1 day (t 0.7 at 5d and 20d) | Describe only (data-quality check) |
| VIX term structure (VIX/VIX3M) | Leads **volatility**, not direction | Direction: t between −0.04 and 0.56 at 1–60 days, OOS R² ≤ 0. Next-20-day realised vol: R² 0.37 alone, and adds to VIX out of sample (OOS R² 0.383 → 0.412) | **Yes: as a volatility/risk context** |

**Bottom line.** The claim "futures lead stock prices" is true in one specific sense: futures trade almost 24 hours, so they discover the price **while the cash market is closed**, and the cash market opens where futures already are. That is a lead of a few hours in *time*, not a forecast of *direction*. Once the cash market is open, futures and cash move together (same-day correlation 0.986), and nothing in futures prices (overnight move, past returns, basis) predicts where stocks go next over 1, 5 or 20 days out of sample. VIX futures-style term structure (proxied by spot VIX indices) predicts how volatile the next month will be, not whether it will be up or down.

Proposed use was (1) a pre-open estimate of where SPY/QQQ/IWM will open and (2) volatility context, never a buy/sell signal. Only (2) is live; (1) is on hold.

---

## 1. Data

| Series | Source (Yahoo) | Period | Used for |
|---|---|---|---|
| E-mini S&P 500, Nasdaq-100, Russell 2000 futures (continuous front month) | `ES=F`, `NQ=F`, `RTY=F` daily | 2000-09 (RTY 2017-07) – 2026-12 | T3, T4 |
| Same, hourly bars | `ES=F` … `1h` | 2024-07-16 – 2026-12-02 (Yahoo keeps ~730 days) | T1, T2 |
| ES, SPY, ^GSPC 5-minute / 1-minute bars | `5m` / `1m` | 60 / 7 days | T5 |
| Cash: S&P 500, Nasdaq-100, Russell 2000 indices; SPY, QQQ, IWM (dividend-adjusted) | `^GSPC`, `^NDX`, `^RUT`, `SPY`… | 1993 – 2026 | all |
| VIX, VIX9D, VIX3M, VIX6M; 13-week T-bill; SPY dividends | `^VIX`… `^IRX` | 1990/2011/2006 – 2026 | T4, T6 |

Checks done on the data:
- Yahoo's **daily** futures close is the CME settlement (≈ 16:00 ET), not the 17:00 ET last trade: on 2026-11-23…12-02 it matched the 15:00–16:00 ET hourly bar's close within 1–5 points, not the 16:00–17:00 bar. So daily futures and cash closes are nearly synchronous and the classic "futures close an hour later" artifact is small.
- The continuous contract switches to the next quarter on the first trading day after the expiry Friday (checked 2024-03-18, 2024-06-24, 2025-09-22, 2026-09-21; jumps of 0.8–1.6% in futures/cash). Those days and expiry days are dropped from futures returns.
- **Not available for free from this environment:** actual VIX futures prices (Yahoo has no `VX=F`; `cdn.cboe.com` is blocked from the cloud environment) and CME data (`cmegroup.com` blocked). Spot VIX indices at 9 days, 30 days, 3 and 6 months are used as the term-structure proxy; the front VIX futures contracts track VIX3M closely but are not identical. Single-stock futures no longer trade in the US (OneChicago closed in 2020), so "futures on a stock" means index futures here.
- CFTC positioning in ES/NQ futures is already covered by the institutional-flow research (`research/institutional-flow/`, PR #10) and is not repeated.

Methods: OLS with Newey-West (HAC) t-stats, lags = horizon. Out-of-sample (OOS): fit on the first part of the sample, forecast the rest; R²_OOS = 1 − SSE(model)/SSE(training mean). Splits: daily 2000–2012 / 2013–2026; hourly sample first half / second half (split 2025-09-26); 1993–2026 proxy 1993–2009 / 2010–2026; VIX 2007–2016 / 2017–2026.

## 2. T1 — overnight: futures set the opening price

For each SPY trading day: futures price at the prior 16:00 ET (the cash close), at the 18:37 Taipei report time (the 10:00 UTC hourly bar's open, i.e. no look-ahead; 05:00 ET in winter, 06:00 ET in summer), and at 09:00 ET.

| Pair | n | Gap ~ move to 09:00 ET: slope, t, R² | R² of move to report time | Same sign at 09:00 | Same sign when report-time move ≥ 0.5% |
|---|---|---|---|---|---|
| ES → SPY | 582 | 1.00, 38.7, **0.947** | **0.74** (slope 1.04) | 93.3% | 95.5% (n 134) |
| NQ → QQQ | 582 | 1.00, 50.2, **0.961** | 0.77 | 93.5% | 96.7% (n 215) |
| RTY → IWM | 586 | 0.95, 49.1, **0.933** | 0.68 | 92.8% | 95.7% (n 185) |

Reading: at the pre-open report, about three quarters of the coming gap is already visible; the rest comes from news between ~05:00–06:00 ET and the open (US economic releases at 08:30 ET land in that window). Implied open = prior cash close × (1 + futures move since 16:00 ET); the error is the 26% unexplained part: residual sd 0.35 percentage points at report time (90% of days within ±0.49 pp), versus 0.16 pp using the 09:00 ET price; the SPY gap itself has sd 0.69 pp.

## 3. T2 — after the open: no information left

Same hourly sample, overnight futures move (to 09:00 ET) as the predictor:

| Target (SPY unless stated) | slope | t | in-sample R² | OOS R² | OOS sign hit |
|---|---|---|---|---|---|
| Open → close, same day | −0.12 | −1.14 | 0.008 | 0.000 | 49.8% |
| Open → close 5 days later | −0.06 | −0.36 | 0.000 | 0.000 | 55.7% |
| Open → close 20 days later | −0.05 | −0.18 | 0.000 | −0.006 | 59.9% (≈ the up-day base rate) |
| QQQ open → close (NQ move) | −0.08 | −1.19 | 0.004 | −0.008 | 52.2% |
| IWM open → close (RTY move) | −0.16 | −2.14 | 0.017 | 0.011 | 50.5% |

The IWM same-day t of −2.1 (a mild fade of the overnight move) is the only |t| > 2 of 12 tests here and is about what chance produces; IWM 20-day t −2.0 has negative OOS R².

**Long-history check (1993–2026, 8,500 days).** T1 shows the SPY opening gap ≈ the futures overnight move, so the gap itself is a 33-year proxy:

| Target | slope | t (all) | t 1993–2009 | t 2010–2026 | OOS R² |
|---|---|---|---|---|---|
| Open → close | 0.00 | 0.05 | −0.49 | 0.83 | −0.002 |
| Open → +5 days | −0.06 | −0.94 | −1.56 | 0.44 | −0.004 |
| Open → +20 days | −0.05 | −0.54 | −0.94 | 0.20 | −0.001 |

What happens after gaps of different size (SPY, 1993–2026):

| Gap at the open | days | open→close mean | t | session moves against the gap | closes back through prior close ("full fill") | open→+20d mean |
|---|---|---|---|---|---|---|
| ≤ −2% | 82 | +0.51% | 1.71 | 52% | 15% | +1.28% |
| −2% to −1% | 296 | −0.02% | −0.22 | 52% | 17% | +1.23% |
| −1% to −0.5% | 655 | −0.04% | −0.87 | 51% | 21% | +0.79% |
| −0.5% to −0.2% | 1,179 | −0.01% | −0.32 | 54% | 33% | +0.55% |
| within ±0.2% | 3,268 | +0.01% | 0.37 | 52% | 44% | +0.79% |
| +0.2% to +0.5% | 1,758 | −0.03% | −1.64 | 49% | 29% | +0.67% |
| +0.5% to +1% | 924 | 0.00% | −0.01 | 45% | 20% | +0.60% |
| +1% to +2% | 289 | +0.17% | 2.22 | 39% | 12% | +1.67% |
| ≥ +2% | 67 | +0.12% | 0.34 | 42% | 10% | +1.27% |

All days: open→close mean +0.002%, open→+20d +0.77%. Two practical facts: (a) gaps of 1% or more **fully fill the same day only 10–17% of the time**, so "the gap will fill" is not a default expectation; (b) the session after a gap is a coin flip in direction. The +1–2% bucket's mild continuation (t 2.2) is one of nine buckets and is not used.

## 4. T3 — daily lead-lag (2000–2026)

Same-day correlation of futures and cash returns: ES/^GSPC 0.986, NQ/^NDX 0.981, RTY/^RUT 0.993. Cross-day: corr(futures t, index t+1) = −0.081 vs corr(index t, index t+1) = −0.102 (ES) — the futures lag carries the same (slightly negative) autocorrelation as the cash lag, nothing extra.

Predicting the next h days of the index with the past h-day cash return and the past h-day futures-minus-cash return:

| Pair | h | t(past cash) | t(futures − cash) | R² cash only → both | OOS R² cash only → both |
|---|---|---|---|---|---|
| ES | 1 | −3.19 | **3.59** | 0.011 → 0.018 | 0.014 → 0.024 |
| ES | 5 | −1.61 | 0.84 | 0.006 → 0.004 | −0.001 → −0.005 |
| ES | 20 | −0.20 | 2.02 | 0.003 → 0.005 | 0.000 → −0.012 |
| NQ | 1 | −2.26 | **3.31** | 0.006 → 0.011 | 0.009 → 0.014 |
| NQ | 5 | −1.86 | 2.16 | 0.004 → 0.006 | 0.002 → 0.003 |
| NQ | 20 | 1.46 | 2.33 | 0.001 → 0.021 | −0.005 → −0.001 |
| RTY | 1 | −1.89 | 1.94 | 0.011 → 0.019 | −0.012 → −0.009 |
| RTY | 5 | 0.16 | 0.24 | 0.000 → 0.000 | −0.006 → −0.025 |
| RTY | 20 | 0.74 | 0.39 | 0.004 → 0.003 | 0.007 → −0.040 |

At 5 and 20 days the futures term does not survive out of sample (OOS R² falls or stays ≤ 0). The 20-day "futures − cash" sum is mostly the predictable decay of the basis toward expiry (it tracks the interest rate), not information.

### 4.1 The one-day close dislocation (the only |t| ≥ 3 result)

`dislocation` = futures settlement return − index return on the same day (roll days dropped): sd 20 bp (14 bp since 2013).

| Next-day target (ES pair) | t all years | t 2013–2026 | OOS R² 2013–2026 |
|---|---|---|---|
| ^GSPC close → close | 3.59 | 4.02 | 0.024 |
| SPY close → close | 1.83 | 3.84 | 0.012 (training slope ≈ 0.05) |
| SPY overnight gap | 0.64 | 2.07 | −0.001 |
| SPY open → close | 1.65 | 1.99 | 0.006 |

| Quintile of dislocation | mean dislocation | next day ^GSPC | next day SPY |
|---|---|---|---|
| 1 (futures closed weak vs index) | −24.9 bp | −12.8 bp | −5.2 bp |
| 3 | −0.4 bp | −0.6 bp | −0.5 bp |
| 5 (futures closed strong vs index) | +24.6 bp | +18.4 bp | +12.6 bp |

Interpretation: when the index's closing print and the futures settlement disagree, the index tends to move toward the futures the next day — mostly the index close being noisy (closing auction imbalances, stale components), which is why the effect is about half as large in tradable SPY and absent in SPY before 2013. It is real but small (≈ 5–10 bp per 20 bp of dislocation), cannot be traded at the cash close by someone who sees it after 16:00, and by the pre-open report it is already folded into the overnight futures move. Shown as context only.

## 5. T4 — basis and fair value

Fair value: F/S = exp((r − q) × T), r = 13-week T-bill (^IRX), q = trailing 12-month SPY dividend yield, T = days to the quarterly expiry (third Friday of Mar/Jun/Sep/Dec). 2000–2026, 6,172 days.

- Corr(actual basis, fair basis) 0.88; residual (actual − fair) mean +6.6 bp, sd 16.8 bp, 90% of days within ±25.6 bp; day-to-day autocorrelation 0.28 → small and short-lived: **this is arbitrage holding the futures to the cash, with noise from the settlement/close timing, the T-bill vs. financing rate, and dividend timing.**
- Residual → next 1/5/20 days of ^GSPC: t 1.62 / −0.36 / −0.62 (de-meaned within contract: 1.91 / 0.70 / 0.68); OOS R² ≤ 0.006.
- Latest (2026-12-02): ES 13.5 points over the index, fair ≈ 9.6 points, residual +5 bp, 16 days to expiry.

Use: "futures are trading X points over cash, Y of which is carry" explains why ES is quoted above the S&P 500; a residual outside ±30 bp is unusual and more likely a stale quote or a data problem than a signal.

## 6. T5 — intraday (minutes)

Cross-correlation corr(ES return at t−k, cash return at t), regular hours only:

| Bars | Cash | k = −1 | k = 0 | k = +1 (futures lead) | t of ES lag in regression |
|---|---|---|---|---|---|
| 1-min, 7 days (1,751) | SPY | 0.002 | 0.997 | 0.009 | 2.02 |
| 1-min | ^GSPC | 0.009 | 0.976 | 0.036 | 2.59 |
| 5-min, 60 days (3,734) | SPY | −0.016 | 0.998 | −0.014 | 0.70 |
| 5-min | ^GSPC | −0.016 | 0.993 | −0.002 | 1.01 |

The textbook result (futures lead the index by minutes, e.g. Kawaller-Koch-Koch 1987, Stoll-Whaley 1990) shows up only as a sub-minute lead over the *computed* index (stale component prices) and vanishes against SPY, which arbitrageurs keep in line with ES within seconds. Irrelevant for a report written twice a day.

## 7. T6 — VIX term structure (volatility, not direction)

Ratio = VIX / VIX3M (2007–2026). Below 1 = contango (normal, calm); ≥ 1 = backwardation (near-term fear above 3-month). Backwardation on 11.2% of days; median ratio 0.896.

**Direction:** next 1/5/20/60-day S&P 500 return on the ratio: t 0.56 / 0.14 / −0.04 / 0.32; controlling for VIX level all |t| ≤ 1.04; OOS R² ≤ 0.

**Volatility:** next-20-day realised vol on the ratio: R² 0.37 (t 6.9). With VIX already in: ratio t 2.6, still t 2.6 after adding past 20-day realised vol; OOS R² 0.383 (VIX only) → 0.412 (VIX + ratio).

| VIX/VIX3M | share of days | separate spells | median VIX | next-20d realised vol (median) | next-20d return mean | next-20d up | next-20d 10th pct |
|---|---|---|---|---|---|---|---|
| < 0.85 | 24.8% | 41 | 14.0 | 10.2% | +0.46% | 62.9% | −3.2% |
| 0.85–0.90 | 27.3% | 42 | 16.3 | 11.6% | +0.63% | 66.2% | −4.6% |
| 0.90–0.95 | 22.0% | 56 | 18.4 | 14.3% | +0.59% | 66.7% | −5.9% |
| 0.95–1.00 | 14.8% | 61 | 22.5 | 19.0% | +0.83% | 63.3% | −5.9% |
| 1.00–1.10 | 8.5% | 51 | 26.3 | 22.4% | +2.12% | 67.5% | −4.1% |
| ≥ 1.10 | 2.7% | 19 | 38.6 | **46.9%** | −2.26% | 55.6% | **−21.3%** |
| all days | | | | 13.4% | +0.66% | 64.9% | |

Reading: the ratio sorts the coming month's **volatility** cleanly (10% → 47%), and the left tail (10th percentile) widens sharply above 1.10. The mean returns jump around (1.00–1.10 is the best bucket, ≥ 1.10 the worst) on overlapping windows and few independent spells, and the regression says the direction effect is zero. 50 flips into backwardation (first day ≥ 1 after 20 days below): next 20 days +0.92% mean, 68% up, realised vol 16% — not a sell signal.

Use: as risk context for position sizing and stop width (wider realised volatility → the ATR-based rules in `core-position-risk` already widen; the ratio says it is coming), never as a direction call.

## 8. What this does not cover

- No order-flow or tick data (lead at seconds is out of scope and out of free data).
- The hourly sample (2.4 years) is short; the 1993–2026 SPY-gap proxy backs up the "no information after the open" result over 33 years.
- VIX futures themselves were not tested (no free source reachable); the spot-index curve is a proxy.
- Multiple testing: about 60 regressions were run. Expect 3 at |t| > 2 by chance. Only the overnight-gap transmission (t 38–50) and the vol forecast (t 6.9) are far beyond that; the close dislocation (t 3.3–4.0) is borderline-robust and small.
