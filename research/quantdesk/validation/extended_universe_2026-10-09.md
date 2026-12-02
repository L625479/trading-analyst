# Other US-listed stocks: do the S&P 1500 models rank them? (2026-10-09)

The user asked to cover every US-listed company (example: CRWV had no score). Prices, charts, news, stats and
scores now cover ~5,350 US-listed common stocks and ADRs (Nasdaq screener: NYSE, Nasdaq, NYSE American, ...).
Warrants, units, rights, preferreds, notes, funds and SPACs are excluded. Scores are given to stocks trading at
$1+ with $1M+ a day (20-day median) and a year of prices: about 1,950 of the 3,860 non-S&P names.

## Test (tools/extended_check.py)

The live models (trained on S&P 1500 members only) scored the non-S&P stocks on 50 monthly dates,
2022-06 to 2026-08, each score placed among that day's S&P 1500 scores, as the app does. Outcome: the 25-day
return. The test favours the models: these dates overlap their training period (for the S&P 1500 itself the
same numbers are in-sample and heavily inflated).

| | mean rank IC | t | score >= 90: 25-day return vs all stocks |
|---|---|---|---|
| Non-S&P stocks | **-0.023** | -1.1 | +0.5% |
| S&P 1500 (in-sample, inflated) | 0.123 | | +3.4% |

* 47% of non-S&P stocks score >= 90 on a typical day (S&P 1500: 10% by construction). They are smaller and more
  volatile than anything the models learned from, and the models' taste for volatile, beaten-down stocks
  extrapolates.
* Their IC swings with the market (+0.37 in July 2022, -0.26 in February 2023): a volatility bet, not a ranking.
* Ranked among themselves, the top 10% beat the other non-S&P stocks by only +0.9% per 25 days, with IC still ~0.
* Survivorship: the price store only has stocks listed today, which flatters these results further.

## Decision

Cover them, but don't mix them into the ranking. They get a score with an "untested" warning, no rank, and no
forecast (the forecast bands are S&P 1500 history). The candidate list and universe table default to the
S&P 1500; "US other" or "All" shows them, and a typed search finds any stock. The published-score files keep
their scores (member = false), so their forward record can be checked later. Making the models work outside the
S&P 1500 would need training on those stocks with survivorship-free small-cap data (delisted names included),
which free sources don't provide.
