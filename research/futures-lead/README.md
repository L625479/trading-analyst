# futures-lead — for the agent

Question (user, 2026-12-03): are futures on stock-price underlyings a leading indicator of stock prices? If so, add futures to the platform with interpretation.

**Answer:** only from the cash close to the next open. Futures discover the price while the cash market is closed (ES overnight move → 95% of the SPY opening gap; 74% already at the 18:37 Taipei report). After the open, nothing in futures (overnight move, past returns, basis) predicts 1/5/20-day direction out of sample. VIX/VIX3M (proxy for the VIX futures curve) predicts next-month volatility, not direction. Full write-up: `REPORT.md`; every number: `output/results.json`.

## Where it is used

| Piece | File | What it does |
|---|---|---|
| Live data | `scripts/futures.py` (run by `scripts/run.sh` after `regime.py`) | `fut.*` metrics, `futures` section and `series.vix_term` in `data/latest.json`; cache `data/cache/futures/` |
| Page | `scripts/render_report.py` → `futures_section()`, chart `vixterm` | "Futures and the open" band: move since the 16:00 ET close + implied ETF open, VIX/VIX3M with the research band, ES basis vs fair value, reading notes |
| Rule (draft) | `knowledge/situational/futures-lead.md` (`sit-futures-lead`) | R1–R5: opening estimate only, no extrapolation, gaps rarely fill, VIX term = vol context, basis = data check. Not citable until the user sets `status: active` |
| Runbook | `prompts/RUNBOOK.md` hard rule 11 | How the report may use `fut.*` |

## Formulas

- `fut.<F>.move` = futures last / futures price at the last 16:00 ET cash close − 1 (close of the 15:00–16:00 ET hourly bar; half days: last bar before 16:00).
- `fut.<F>.implied_open` = ETF close × (1 + move). Pairs: ES→SPY, NQ→QQQ, RTY→IWM.
- `fut.ES.fair_pts` = S × (exp((r − q) × T) − 1); r = ^IRX %, q = trailing-12-month SPY dividends / SPY price, T = days to the third Friday of Mar/Jun/Sep/Dec ÷ 365. `basis_resid_bp` = 1e4 × (ln(F/S) − (r − q)T).
- `fut.ES.dislocation_bp` = 1e4 × (futures daily log return − ^GSPC daily log return) on the last complete day; omitted on roll/expiry days.
- `fut.vix_ratio` = VIX / VIX3M; bands < 0.85, 0.85–0.90, 0.90–0.95, 0.95–1.00, 1.00–1.10, ≥ 1.10 (research T6). `fut.vix_hist_*` are the research statistics for today's band, not live data.

## Data notes

- Yahoo only (already allowed in the `trading-analyst` environment). Hourly futures bars exist for ~730 days, so `data/` keeps the cached bars the study used.
- Yahoo's daily futures close is the CME settlement (~16:00 ET). The continuous contract rolls on the first trading day after the quarterly expiry.
- Not reachable from the cloud environment: real VIX futures (`cdn.cboe.com`), CME (`www.cmegroup.com`). Adding `cdn.cboe.com` to the environment's Allowed domains would allow a VIX futures curve (VX1/VX2) later; not needed for anything shipped now.
- CFTC positioning in ES/NQ futures lives in `research/institutional-flow/` (flow.* metrics) — not duplicated here.

## Re-run

```bash
python research/futures-lead/code/lead_lag.py            # from cached data
python research/futures-lead/code/lead_lag.py --refresh  # re-download and append new hourly/minute bars
```
