# Round 29 result: sector caps and risk-balanced weights do not improve the Time Machine

Protocol (written before any result): `round29_construction_protocol.md`. Code: `tools/optimize/construct29.py`;
numbers: `research/round29/` (`results.json` and one file per candidate and size). Production walk-forward ensemble
scores after the 2026-10-27 full refit, members only, prices before 2026-10-09, round 12's causal engine, 10 bps a side.

## Decision: nothing passed; the Time Machine defaults are unchanged

No candidate met the adoption rules, and none met the "calmer option" rules: the falls and swings shrank too little.

## One-year portfolios (geometric mean) and the paired gap vs the current rule B

| | B | P1 sector cap | P2 risk-balanced | P3 both |
|---|---|---|---|---|
| Top 20, development 2012-2025 | 18.7% | 17.6% (gap -0.88%, t -1.18) | 18.0% (-0.59%, t -0.96) | 17.3% (-1.16%, t -1.17) |
| Top 50, development | 17.4% | 16.7% (-0.60%, t -1.46) | 16.5% (-0.76%, t -1.56) | 15.8% (-1.31%, t -1.85) |
| Top 20, replication 1998-2011 | 12.0% | 14.5% (+2.22%, t 1.41) | 11.3% (-0.64%, t -1.18) | 13.7% (+1.53%, t 0.79) |
| Top 50, replication | 12.2% | 13.5% (+1.20%, t 1.89) | 11.8% (-0.35%, t -0.64) | 13.0% (+0.74%, t 0.73) |

Development gaps by era, top 20: P1 +0.29% / -1.28% / -1.44% (2012-15 / 2016-20 / 2021+); P2 -0.23% / -1.97% / +0.57%.

## Continuous portfolios

| Top 20 | B | P1 | P2 | P3 |
|---|---|---|---|---|
| Development: growth a year, volatility, worst fall | 16.6%, 29.8%, -44.3% | 18.1%, 29.0%, -42.5% | 14.7%, 29.0%, -42.9% | 17.2%, 28.1%, -44.5% |
| Replication | 11.6%, 33.4%, -74.8% | 13.4%, 30.8%, -71.1% | 10.5%, 32.2%, -74.0% | 13.7%, 29.7%, -67.9% |
| Beta to SPY (development) | 1.30 | 1.30 | 1.27 | 1.26 |
| Largest sector share | 28% | 20% | 28% | 20% |

## What this shows

1. **The sector cap works as intended but does not pay.** It cut the largest sector from 28% to 20% of the
   portfolio, yet volatility fell only from 29.8% to 29.0%. The portfolio's swings come from the picks themselves
   (volatile, beta 1.3 stocks), not from their bunching in one sector. Since 2016 the cap lost about 1.3-1.4% a year:
   when the model crowds into one sector, those names have done slightly better than the next-best names elsewhere.
   Before 2012 it gained (+2.2%, t 1.4). The two samples disagree, so the cap is not an improvement on this
   evidence.
2. **Risk-balanced weights lose a little everywhere.** Putting less money in the most volatile picks also puts less
   money where the measured edge is. The volatility saved (about 1 point) is too small to make up for it.
3. **One continuous path is fragile.** The 2026-10-27 retrain refitted every window once (fixed training-row order).
   That alone moved rule B's continuous 2012-2026 growth from 20.0% (round 16) to 16.6%. The average over 165
   one-year starts moved the other way, from 17.2% to 18.7%. A single long line in the Time Machine moves by several
   points a year from fitting noise, which is why the app shows the spread over many starts.

## Where this leaves Time Machine performance

Construction (rounds 12, 29), trading rules (holding rules 2026-10-03, round 16), and model, target, window and
feature changes (rounds 1-25) have all been tested. None beats the current rule reliably on price data. What can still
change the result is information prices do not contain. The forward records already test it: short volume, days to
cover, share issuance and 10-K changes. Those records need about two years before they can say anything.

## Changed in the app (independent of the result, protocol section 5)

The Time Machine's "Following a selling rule" card now shows:

* SPY over the same days;
* the rule's market risk (beta to SPY);
* the yearly lead left after allowing for that beta, with its t, so extra market risk is not read as skill.

The trading engine also gained an optional `sector_cap` setting, used only by this research and off by default.
