# Round 50 result: with leveraged ETFs up to 50% and a worst fall of at most -50%, the rules made 5-11% a year; 20% is out of reach under these limits

Protocol, results and diagnosis: `round50_protocol.md`, hashed before the numbers they govern
(`research/round50/protocol_hash.txt`, which also hashes the frozen candidate code `tools/optimize/cand50.py`).

| What | Where |
|---|---|
| Design | `research/round50/design_panel.json` (4 lenses and a judge; 41 design runs on 1999-2005) |
| Diagnosis | `research/round50/diagnosis_iter1.json` |
| Engine | `tools/optimize/port50.py` (simulated-leverage design data, runner, gates) on `port49.run_book` |
| Candidates | `tools/optimize/cand50.py` (frozen) |
| Tests | `tests/test_port50.py` |
| Outputs | `research/round50/summary_iter1.json`, `daily_iter1.csv`, `run_iter1.log` |

Prices before 2026-10-09 only. Nothing is adopted.

## How the test was kept clean

1. **Design on data nobody had tested.**
   * Rules were designed on 1999-2005, which includes the 2000-02 bear market.
   * Leveraged ETFs did not exist then, so they were simulated from their indexes (L x the daily return, minus
     financing and a 0.95% fee). Over 2010-2025 the simulation tracks the real funds within about 0.5 points a year.
   * The code refuses simulated data past 2005.
2. **Freeze, then test once.** Each rule was frozen and had to reproduce its design result before its single test on
   real ETFs over 2006-2025.
3. **Leak checks identical.** Daily returns match when all later data are removed.

## Results (2006-2025, net of costs and 30% withholding)

| Book | CAGR | Sharpe | Worst fall | Avg gross | -50% gate |
|---|---|---|---|---|---|
| RPIVC: 54% 1x stocks + 45% risk parity of 3x S&P / 3x Treasuries, correlation gate | 10.8% | **0.65** | -41% | 1.41x | pass |
| TSKB: 1x stock/Treasury core + 3x sleeve switched by a two-speed trend rule, Kelly-sized | **11.0%** | 0.58 | -35% | 1.43x | pass |
| VMLC: inverse-variance half-Kelly leverage + drawdown governor | 5.2% | 0.29 | -27% | 1.10x | pass |
| FLOOR50: do nothing, always about 1.9x | 14.8% | 0.52 | **-73%** | 1.78x | fail |
| SPY after withholding | 10.3% | 0.52 | -56% | 1x | fail |

The 20% target failed for all three candidates. They held the worst fall well above -50%, but by holding less stock
market exposure, not by adding skill. The best alpha was +2.4% a year (t 1.0).

## Why

* **The math.** With a -50% floor, growth above bills is at most about half of Sharpe²/2 (Grossman-Zhou 1993). 20%
  needs a Sharpe ratio of about 0.86. The best here is 0.65, so the ceiling is about 12-13%; the rules already earned
  10.8-11.0%.
* **Timing cost return.**
  * Volatility timing was cut to near zero in late 2008-May 2009 and March-June 2020, missing both rebounds: -4.3
    points a year.
  * Trend rules whipsawed 46-49 times in 2008 and 2022: -1.2 points a year.
  * Leveraged Treasuries added about 1.6 points a year until 2022, then lost 13.7 points. The correlation switch reacted
    only after the loss.
* **The leverage cap binds on its own.** With no margin and at most 50% in leveraged funds, gross exposure is at most
  2x, so even pure S&P exposure tops out near 16%, whatever the drawdown limit.

## What would make 20% plausible

Not this toolkit under these limits. In an idealised simulation, only relaxing both of these together gives roughly an
even chance of 15-18%:
* leveraged funds up to about 100% of the book;
* a worst fall of up to about -80%.

That matches round 48's do-nothing 3x result (16.5%, -82%). The alternative is a return source with a Sharpe ratio
near 0.9, which rounds 29-50 never found.

## Defects (confirmed; none changes the verdict)

* VMLC lacked a per-slot capital limit, so when only 2x funds existed it re-sent an unreachable target daily.
* VMLC's re-trade condition was looser than specified.
* TSKB re-traded unchanged sleeve lines.

Corrected versions are frozen in the diagnosis but not run; they would add only 0.4-1.2 points.

## Trial ledger

| Looks | Count |
|---|---|
| Iteration 1 tests | 3 |
| Blend statistic from iteration 1 moments | 1 |
| **Total** | **4, so N = 515** |

The 56 design runs on 1999-2005 are logged separately.

## Limits

* The design period is 7 years with one bear market. The simulated leveraged funds before 2006 ignore real fund
  frictions beyond fees and financing.
* 2006-2025 is widely known history, so the test is a further look at known data, not a blind one.
* Unverified: Firstrade access to 2x/3x ETFs from Taipei.
