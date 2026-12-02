# Round 13 (2026-10-14): remove small companies before training? Result

Protocol, written before any result of this round: `model_optimization_2026-10-14e_protocol.md`. Code:
`tools/optimize/size13.py`; numbers: `research/round13/` (`caps.parquet`, `diagnose.json`, `results.json`).
Engine: round 7's frozen research panel, its stored walk-forward predictions (refitted once for 2023: identical
to the last digit) and its measurement code. Annual refits, every fifth trading day, next-open 25-session returns.

## Outcome: the premise holds, the fix does not help. Training stays as it is.

### 1. The bias does sit in small companies

Members with prices still on Yahoo, mid-year:

| Year | S&P 500 | S&P 400 | S&P 600 |
|---|---|---|---|
| 2012 | 359 of 515 (70%) | 191 of 400 (48%) | not in the record |
| 2016 | 423 of 538 (79%) | 219 of 400 (55%) | not in the record |
| 2021 | 473 of 527 (90%) | 312 of 400 (78%) | 330 of 601 (55%) |
| 2023 | 492 of 519 (95%) | 346 of 401 (86%) | 396 of 601 (66%) |
| 2026 | 504 of 507 (99%) | 393 of 400 (98%) | 581 of 603 (96%) |

At the same distance in time the smaller the index, the more members are missing (2021: 90%, 78%, 55%).
Renamed tickers count as missing here although the company is priced under its new symbol, so all shares are a
little low; the ordering by size is not affected.

Results by size, 2012-2026 (each day's members split into thirds by market value; production models trained on
all members; 25-session excess return of the top 20 over the third's average stock, net of costs):

| Third | Ensemble rank IC | Ensemble top 20 vs average | "Buy the most volatile" top 20 vs average |
|---|---|---|---|
| small (median $2.7B) | +0.0235 (t 2.9) | +0.69% | +1.33% |
| middle (median $8.9B) | +0.0240 (t 2.5) | +0.49% | +0.44% |
| large (median $37.7B) | +0.0180 (t 2.0) | +0.22% | +0.49% |
| all (median $9.0B) | +0.0244 (t 2.9) | +0.74% | +1.43% |

The ranking works about equally well in every third. The top-pick returns, and above all the naive
"buy the most volatile" yardstick, are biggest among small companies, the third with the most missing failures.

### 2. Training without small companies does not predict better

Same stocks and dates on both sides; only the training rows differ:

| Universe | Years compared | Ensemble IC, trained without small | Trained on all | Difference (t) | Top-20 excess change | Adopted |
|---|---|---|---|---|---|---|
| 1,000 largest members | 2021-2026 | +0.0328 | +0.0337 | -0.0009 (-0.31) | -0.04% | no |
| members worth $2B+ | 2021-2026 | +0.0326 | +0.0317 | +0.0009 (+0.27) | -0.01% | no |
| members worth $10B+ | 2012-2026 | +0.0210 | +0.0226 | -0.0016 (-0.57) | -0.09% | no |

All three are noise (|t| under 0.6) and none improves the top picks. Small-company rows are not spoiling what the
models learn about bigger companies. By the rule written beforehand nothing is adopted; the production models
keep training on all members of each day.

### 3. Ranking only bigger companies (descriptive, not a decision)

Production models trained on all members; the ranking limited to the bigger companies against ranking everyone,
over the same years:

| Ranking | Ensemble IC | Top 20 vs average stock | Top 20 vs SPY | Top-20 CAGR | Endpoint drawdown |
|---|---|---|---|---|---|
| 1,000 largest members (2021-2026) | +0.0337 vs +0.0342 | +0.16% vs +0.59% | -0.19% vs +0.38% | +5.55% vs +9.52% | -37.70% vs -25.85% |
| members worth $2B+ (2021-2026) | +0.0317 vs +0.0342 | -0.01% vs +0.59% | -0.36% vs +0.38% | +4.50% vs +9.52% | -40.36% vs -25.85% |
| members worth $10B+ (2012-2026) | +0.0226 vs +0.0242 | +0.47% vs +0.75% | +0.35% vs +0.72% | +15.16% vs +15.78% | -21.54% vs -25.85% |

The ranking itself is as good among bigger companies, but the top picks earn less: since 2021 the top 20 of the
1,000 largest, or of companies worth $2B+, matched the average stock and lagged SPY, with deeper drawdowns. Over
2012-2026 large caps only gave a similar return with a smaller drawdown. Part of the extra return small
companies add is probably the survivorship bias of step 1, but the data cannot say how much.

## The idea "the largest 1,000 companies, in an index or not"

Not testable without bringing the bias back: the only non-index companies the system has are those listed
today, so "the largest 1,000 of each year" would be built from survivors. It was tested within the index members
of each day instead (top1000 above).

## Deviations

None.
