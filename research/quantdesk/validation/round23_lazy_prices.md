# Round 23 result: annual-report rewrites predict non-S&P stocks, not S&P stocks

Protocol (written before any download or similarity): `round23_lazy_prices_protocol.md`. Code:
`tools/optimize/lazy23.py`. Numbers: `research/lazy23/` (`docs.parquet`: one row per 10-K with word counts and
similarities, no text; `results.json`; per-date parquets). Download: 44,304 original 10-Ks from 3,593 companies,
about 10 GB transferred from SEC EDGAR (the first pass stopped at a network reset and was completed by a second
pass; 330 old documents could not be fetched). 40,158 reports have a valid prior-year pair. Production unchanged.

## Decision: the pre-set evidence bar is not met, so nothing is proposed

| Similarity to last year's 10-K (high = good), 25-session rank IC | S&P members 2002-2026 | Non-S&P 2021-11..2026-08 |
|---|---|---|
| IC (t) | +0.0065 (1.82) | **+0.0572 (5.24)** |
| Eras | 2002-15 +0.008, 2016-20 **-0.006**, 2021+ +0.014 | every year positive (2021 +0.155 ... 2026 +0.081) |
| Part not explained by the ensemble and short volume | +0.0062 (t 1.76) | +0.0561 (t 5.24) |
| Correlation with the ensemble | 0.00 | -0.04 |
| 63-session IC (reported only) | +0.0091 (t 1.85) | |
| Bottom fifth (biggest rewrites), excess per 25 sessions | -0.01% | **-1.12%** |
| Stocks with a score | 94% | 65% |

The rule needed t >= 2.0 with every era positive on S&P **and** t >= 2.0 on non-S&P. The S&P half fails (t 1.82,
negative 2016-2020): in heavily followed large companies the effect is weak and has faded since publication.

## Exploratory check (not in the protocol)

Big rewrites are more common among volatile stocks (correlation of similarity with 60-day volatility -0.22), and
volatile non-S&P stocks did very badly in 2021-2026 (IC of low volatility +0.13). Removing volatility, beta,
1- and 3-month returns, 12-1 momentum, distance from the 1-year high and size (60-day dollar volume) from the
similarity each day leaves **+0.0265 (t 3.34), positive in every year** (2021 +0.052, 2022 +0.056, 2023 +0.009,
2024 +0.013, 2025 +0.016, 2026 +0.039). About half of the raw result was volatility in disguise; the other half is
not explained by anything this project measures. Survivorship works against it here: the sample is today's
listed stocks, so the rewriters that later collapsed and delisted are missing.

## Reading

* For S&P stocks this is one more weak, decayed signal.
* For smaller non-S&P stocks it is the strongest result this project has found outside prices, and it holds after
  controlling for the obvious confounders. But that sample was one half of a two-part rule, the effect could be
  specific to 2021-2026 (many de-SPACs and reverse mergers rewrote their reports and then fell), and the price
  model itself does not work on these stocks. Using it would be a choice made after seeing the result, so only a
  forward record can judge it; that is the user's decision.
