# Round 48 result: with 3x sector and industry ETFs allowed and no look-ahead, rule-chosen books made 6-12% a year, not 20%; only a hindsight tech-heavy book reached it

Protocol and amendment: `round48_protocol.md`, each hashed before the numbers it governs
(`research/round48/protocol_hash.txt`).

| What | Where |
|---|---|
| Data | `tools/optimize/etf48.py`: 66 more ETFs from Yahoo (sector, industry, 2x/3x, T-bill funds) in `research/round48/etf_prices.parquet`, plus round 47's 44 |
| Engine | `tools/optimize/port48.py` |
| Tests | `tests/test_port48.py` (6) |
| Outputs | `research/round48/` (`summary_iter1/2.json`, `daily_iter1/2.csv`, `holdings_iter1/2.json`, `leak_check*.json`, `upper_bound_hindsight.json`, run logs) |
| Site | the "Round 48: 3x ETFs" page of `QuantDesk.command` |

Prices before 2026-10-09 only. Nothing is adopted.

## What the user asked, as implemented

* **3x allowed.** Every Select Sector SPDR, real estate and the whole 2006 SPDR industry suite (banks, regional banks,
  insurance, biotech, homebuilders, metals, oil and gas, pharma, retail, semis, oil services) are in the universe.
  Each is held through its oldest 2x/3x fund from that fund's launch + 21 sessions, and at 1x before. The losers of
  the period are in on purpose.
* **Unchanged from round 47:** the 20% ceiling, no margin, costs and withholding.
* **No look-ahead into the test set.**
  * Every rule was frozen before any number.
  * MS48 picks a book each January from earlier years only.
  * SPLIT48 picks one book on 2000-2015 (train) and holds it through 2016-2025 (test).
  * Leak checks are identical with all later data removed (3 dates, both iterations).
* **Round 47's 19.62% volatility target was dropped**, because it capped every book near SPY's return. Books here run
  at full leverage while their trend rule is on.

## Decision: target not met

| Book, 2006-2025, net | Iteration 1 (registered) | Iteration 2 (amended, post-hoc) | Worst fall (it. 2) |
|---|---|---|---|
| L1 leveraged trend core (5 broad indexes, 200-day filter) | 10.3% | **12.1%** | -58% |
| L2 leveraged industry momentum (top 5 of 27) | 5.3% | 7.3% | -66% |
| L3 = L2 with a volatility brake | 4.2% | 5.8% | -65% |
| C48 blend | 6.1% | 8.9% | -62% |
| MS48 walk-forward selector | 8.4% | 10.7% | -58% |
| **Headline (lower of MS48 and C48)** | **6.1%** | **8.9%** | |
| SPLIT48: picked on 2000-2015, its 2016-2025 test-set CAGR | 12.4% (L1) | 13.2% (L1) | |
| BL48 do nothing: always 18% in each of 5 broad indexes at the highest leverage | 16.5% | 16.5% | **-82%** |
| SPY after withholding | 10.3% | 10.3% | -56% |

Headline gates:
* **Pass:** G8 one-day delay; G9 ceiling (largest close 22.6% for one day before the trim, 16-19 closes above 20% of
  6,731); G10 no fund held before launch + 21 sessions; G11 leak check.
* **Fail:** G0, G1m (alpha -3.3%, t -0.64), G2b48 (below doing nothing), G3, G4, G5, G6, G7 (-65%), G12, G13, G14.

Iteration 2 failed too, so round 45's two-failure rule ends the round.

## Why it falls short

1. **Timing and rotation lose to doing nothing.** Every rule book trails BL48, the book that just holds leveraged
   broad indexes. Trend exits avoid most of 2008 and 2022 but miss the steep rebounds. In iteration 1, L1 made +5% in
   2009 against +70% for BL48, and +17% in 2019 against +78%.
2. **Industry momentum does not work at 3x.** The top-5 set changed 34 times a year in iteration 1. Leveraged
   industry funds are noisy, so the picks whipsaw. Gross of all costs, L2 makes only 9.2%.
3. **Costs.** Iteration 1 turned over 8-15 times a year, and costs took 2-4 points. Iteration 2 halved turnover and
   the books improved by about 2 points, still far from 20%.
4. **The arithmetic** (written in the protocol before running). At a Sharpe ratio S, a book can grow at most S^2/2
   above bills. 20% needs S >= 0.61.
   * SPY's Sharpe ratio was 0.52, and BL48's 0.53. The best rule book's was 0.47.
   * No rule raised the Sharpe ratio; most lowered it.
   * Leverage scales risk, not skill.

## What 20% would have taken (hindsight references; not strategies)

| Reference, same ceiling, costs and real ETFs | CAGR | Sharpe | Worst fall | 2006-15 / 2016-25 | Worst year |
|---|---|---|---|---|---|
| Always 18% in each of QQQ, XLK, XSD (semis), SPY, DIA at the highest leverage | **21.4%** | 0.62 | **-72%** | 13.5% / 29.9% | 2022 -63% |
| Always 18% in each of XSD, XLK, QQQ only (the rest in T-bills) | 16.4% | 0.60 | -56% | 9.5% / 23.7% | 2022 -51% |

A book reaches 20% only when it is told in advance that US technology and semiconductors would lead 2006-2025. Its
Sharpe ratio of 0.62 sits exactly where the arithmetic said 20% begins. Even that book fell 72%, lost 63% in 2022,
and made 13.5% in its first decade. No rule tested in rounds 46-48 picks that exposure from data available at the
time.

## Trial ledger

* Iteration 1: L1, L2, L3, C48, MS48, SPLIT48, 6 looks.
* Iteration 2: 6 looks.
* Hindsight references: 2.

N = 448 + 14 = **462**.

## Limits

* **Survivorship.** Yahoo has no closed funds. Leveraged sector and industry funds that closed after losses are
  missing, so the bias is mildly favourable to the books.
* **Index mismatches.** Some funds track a different index of the same industry: ProShares' 2x sector funds (Dow Jones
  indexes), SOXL and NAIL.
* **Unverified:**
  * whether a Taipei Firstrade account may buy 2x/3x ETFs;
  * Firstrade's $0-commission date;
  * whether T-bill and Treasury ETF interest is withheld.
* **Researcher look-ahead.** Rounds 45-47 had already seen 2006-2025. The universe-by-rule and fixed published signals
  limit, but cannot remove, that knowledge.

## Closed (2026-11-19)

The user stopped the 20% search after this round. Rounds 46-48 run no further iterations on 2006-2025. The RPTG5R paper
record (round 46, `forward_rptg5r_protocol_2026-11-18.md`) continues unchanged; it is a record, not an adoption.

**Reopened (2026-11-19, later the same day).** The user asked for the recursive research to continue under new limits:
single stocks plus ETFs, each holding at most 20%, all leveraged ETFs together at most 15%. That work is round 49
(`round49_protocol.md`).
