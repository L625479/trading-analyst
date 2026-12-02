# Round 33 result: analysts' price targets do not rank S&P stocks

Protocol (written before either signal was computed): `round33_price_targets_protocol.md`. Code:
`tools/optimize/targets33.py`; numbers: `research/round33/`. Production unchanged.

## Data (logged before outcomes)

* 354,761 price targets for 3,142 stocks from 370 firms, put in today's units with the production split feed.
* S&P coverage on an average score day, every year 2013-2026:
  * disagreement (3+ firms): 63-87% of members;
  * upside (1+ firm): 85-97%.

  All years are usable.
* Other US: 31-56% and 61-82%.
* Every control was present: short volume 92% on S&P (after round 32's fix), issuance 90% / 64%.

## Decision: neither passes; nothing proposed

| | S&P IC (t) | Eras 2013-15 / 2016-20 / 2021+ | S&P after controls (t) | Other US IC (t) | Other US after controls (t) |
|---|---|---|---|---|---|
| Low disagreement | -0.0035 (-0.33) | +0.017 / -0.014 / -0.005 | -0.0017 (-0.33) | **+0.0534 (3.16)** | +0.0126 (2.21) |
| Upside vs sector | -0.0053 (-0.64) | -0.017 / -0.007 / +0.002 | **-0.0135 (-2.56)** | -0.0165 (-1.60) | +0.0039 (0.53) |

* **Disagreement.** Among S&P stocks, years alternate in sign (from -0.086 in 2020 to +0.056 in 2019); there is
  nothing on average. Among other US stocks, low disagreement did well every year 2021-2026, and part of it survives
  the size and volatility controls.
  * This is the same pattern as rounds 23, 26 and 28: in that one period, quality-like signals look strong among
    small stocks.
  * With nothing among S&P stocks, the bar is not met.
* **Upside.** Stocks whose targets promise more than their sector's do not do better. Once their recent fall and
  volatility are allowed for, they do worse among S&P stocks (t -2.56). Targets lag prices: a high implied upside
  mostly marks a stock analysts have not yet marked down.

## Where the search stands

Rounds 29-33 tested nine fixed ideas in five pre-registered rounds:
* two portfolio constructions (sector cap, risk-balanced weights) and their combination;
* the dividend month;
* analyst revisions;
* earnings surprises, alone and added to two scores;
* disagreement;
* target upside.

None met its bar. The closest were the earnings surprise and, among small stocks only, low disagreement. Each new
test on this history also raises the chance that a later "pass" is luck: at about nine to ten tests, one false pass at
t of about 2.2-2.5 would not be surprising.
