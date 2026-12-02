# Round 39 result: shorting an index is not a cheaper cushion than T-bills; nothing changes

Protocol (written before any hedge was simulated): `round39_hedge_protocol.md`. Code: `tools/optimize/hedge39.py`;
numbers: `research/round39_hedge/` (`runs.json`, `results.json`, `run.log`). Forty names, D1 rule, prices before
2026-10-09. K2's index had a daily return for 100% of the day's members in both periods (867 a day since 2012, 286 a
day in 1998-2011, when the universe was the S&P 500).

## Decision: neither index passes A; no setting meets the user's budget (B)

Worst fall compared with the T-bill dial at the same cost (positive = the hedge is shallower):

| | 2012-2026 cost / edge vs dial | 1998-2011 cost / edge vs dial |
|---|---|---|
| K1 SPY short, h 0.2 | 2.18%/yr (t -4.72) / **-1.3 pts** | -0.22% / +5.4 pts |
| K1 SPY short, h 0.3 | 3.28% / **-2.3 pts** | -0.28% / +8.4 pts |
| K2 average-member short, h 0.2 | 2.02% (t -3.69) / +0.3 pts | 1.00% / **-1.6 pts** |
| K2 average-member short, h 0.3 | 3.07% / **-1.3 pts** | 1.57% / **-2.5 pts** |

The typical one-year worst fall tells the same story: since 2012 every hedge was 0.4-2.3 points deeper than the
T-bill dial at the same cost. Shorts that earn no interest (a retail ETF short without a rebate) are worse still.

## Reading

* **Since 2012 a SPY short costs more than T-bills for the same protection.** The rule's lead after SPY beta is about
  zero (round 38), so removing market risk with SPY or with T-bills costs the same equity premium. But the stocks fall
  harder than SPY in crashes, and a T-bill share shrinks that extra fall too, while a SPY short does not.
* **In 1998-2011 the SPY short looked excellent** (it cost nothing, since SPY earned about the T-bill rate, and cut the
  2008 fall by 5-8 points). That is one period in which large stocks went nowhere, and the rule's returns then are
  flattered by missing failed companies. It is not a reason to adopt a hedge that lost since 2012.
* **The average-member short tracks the stocks better.** It matched the dial since 2012 and lost to it in 1998-2011,
  when the average member beat T-bills by a wide margin.
* The user's budget (8 points shallower for at most 2% a year) was not met by any hedge size. The T-bill dial stays.
  Stage 2 (the RSP/IJH/IJR download) was not triggered.
