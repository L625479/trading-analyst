# Round 37 result: Treasury bonds do not cushion falls better than T-bills; T-bills stay

Protocol (written before the download and any simulation): `round37_bonds_protocol.md`. Code:
`tools/optimize/bonds37.py`; data and numbers: `research/round37/` (VFITX and VUSTX daily adjusted closes, 1996-2026;
`results.json`). Production unchanged.

## Decision: neither bond version passes

At 20% outside stocks (forty names, rebalanced every check):

| Safe share | Continuous growth 2012-26 / 1998-2011 | Worst fall 2012-26 / 1998-2011 | One-year gap vs T-bills, 2012-25 (t) / 1998-2011 (t) |
|---|---|---|---|
| T-bills | 14.62% / 12.03% | -31.0% / -59.8% | |
| H1 intermediate Treasuries | 14.57% / 12.92% | -30.8% / -58.5% | -0.02% (-0.08) / +0.80% (3.52) |
| H2 long Treasuries | 14.49% / 13.39% | -32.9% / -58.1% | -0.09% (-0.15) / +1.22% (3.33) |

The rule needed falls at least 2 points shallower in both periods. Neither bond fund managed that:
* in 2020 Treasuries helped only briefly (the March "dash for cash" hit bonds too);
* in 2022 stocks and bonds fell together, which made the long-bond version's worst fall deeper.

From 1998 to 2011, when rates were falling, bonds added 0.8-1.2% a year and softened falls by 1.3-1.7 points. Since
2012 they earned about the same as T-bills (intermediate funds 1.3% a year, long funds 0.2%).

At 10% and 30% the picture is the same (`results.json`).

## Reading

Bonds are a reasonable alternative to T-bills for the safe share. They were not worse since 2012 and better before.
But they are not a better crash cushion, which was the question, and they carry rate risk that T-bills do not. The
Time Machine keeps T-bills.
