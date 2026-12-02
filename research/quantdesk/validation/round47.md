# Round 47 result: under real ETFs, a 20% weight ceiling and no margin, rule-chosen portfolios made 4-7% a year, not 20%

Protocol, amendment and defect fixes: `round47_protocol.md`, each hashed before the numbers it governs
(`research/round47/protocol_hash.txt`).

| What | Where |
|---|---|
| Design | `research/round47/design_panel.json` (four lenses and a synthesizer) |
| Data | `tools/optimize/etf47.py`: 44 US-listed ETFs from Yahoo, with dividends (`research/round47/etf_prices.parquet`) |
| Engine | `tools/optimize/port47.py` |
| Tests | `tests/test_port47.py` (7) |
| Outputs | `research/round47/` (`summary_iter1/2.json`, `daily_iter1/2.csv`, `holdings_iter1/2.json`, `upper_bound_hindsight.json`, `leak_check.json`, `audit_raw.json`) |
| Site | the "Round 47: ETF portfolio" page of `QuantDesk.command` |

Prices before 2026-10-09 only. Nothing is adopted.

## The user's constraints, as implemented

* **Instruments.** US-listed ETFs only (single stocks allowed by the user but left out: every stock strategy in rounds
  38-46 lost to SPY after costs, and their histories are survivor-biased).
* **Universe.** Fixed by a rule a 2005 researcher could write: the oldest fund per standard asset class, 27 slots.
  Losers that looked investable in 2006 (EEM, EFA, XLF, DBC, SLV, IYR) are in on purpose. No single industry or theme
  (no semis), no ETNs, no K-1 partnerships after 2022.
* **Ceiling.** Each holding at most 20%: an 18% target, trimmed at 19%, one instrument per index group.
* **Leverage** only through real 2x/3x ETFs of 8 broad indexes, from their launch dates plus 21 sessions. No margin;
  weights sum to at most 100%.
* **Costs.**
  * Spreads estimated from daily bars (with floors).
  * Firstrade's $6.95 commission through 2018 on a $100k account.
  * 30% US withholding on every distribution.
  * Trades at the close after the signal; idle cash earns 0%.

## Decision: target not met

| Book, 2006-2025, net | Iteration 1 (as registered) | Iteration 2 (amended, post-hoc) |
|---|---|---|
| S1 block risk parity | 5.2% | 4.0% |
| S2 cross-asset momentum, top 5 | 6.2% | 6.6% |
| S3 US sector rotation with defensive switch | 5.9% | 7.3% |
| C47 blend of S1-S3 | 6.5% | 5.9% |
| **MS47, walk-forward selector (headline)** | **5.5%** | **4.7%** |
| Static SPY/TLT/GLD, same book layer | 7.5% | 7.6% |
| SPY after withholding | 10.3% | 10.3% |

Headline gates (iteration 1):
* **Pass:** G7 worst fall -27.4%; G8 one-day delay keeps 107%; G9 ceiling held (largest closing weight 19.6%, no close
  above 20%); G13 tranche luck small; G11 leak check identical on 3 dates.
* **Fail:** G0 5.5%; G1m alpha -1.7% (t -0.94); G2b47 below the static mix; G3; G4 4.3% / 6.6%; G5; G6 4.1% with
  costs doubled; G12 leave-outs at 5.0-5.2%.

Iteration 2 (fewer and larger positions, water-filling, floor costs for funds trading at least $1B a day) helped S2
and S3 a little and hurt S1, C47 and MS47. Its headline is 4.7%. Amendment 1's stop rule (a headline under 15%) ends
the round.

## Why it falls short

1. **Leverage did not exist when it was needed.**
   * No leveraged ETF before 2006-06.
   * Only 2x equity funds until 2008-11, and no leveraged gold or Treasuries before 2009.
   * The 20% ceiling with no margin then limits gross exposure to about 2.7x.
2. **The constraints, not the covariance, keep risk low.** Risk-based weighting asks for large positions in calm
   1x-only funds (TIP, LQD, HYG, IYR). The ceiling clips them, and the sum-of-weights limit scales everything else
   down. Books ran at 11-18% realised volatility against the 19.62% target, at about 1.1-1.3x exposure.
3. **The signals don't earn enough.** Before costs, no rule-chosen book reaches 9% (gross 5.3-8.7%). The selection
   rules beat neither a static SPY/TLT/GLD mix nor SPY itself.
4. **Costs.**
   * Spreads estimated from daily bars overstate the most liquid funds (SPY about 10 bps against about 0.3 quoted).
   * $6.95 tickets on a $100k account cost about 0.4 points a year.
   * Withholding on bond interest costs 0.1-0.4 points.

   The audit puts the realistic total at about 1-2 points a year above what is reported, which still leaves 5-9%.

## What it would take (hindsight references; not strategies)

| Reference, under the same ceiling, costs and real ETFs | CAGR | Sharpe | Worst fall | 2006-15 / 2016-25 |
|---|---|---|---|---|
| Always 18% in each of SPY, QQQ, DIA, MDY, IWM at the highest leverage available (about 2.4x) | 17.1% | 0.54 | **-81%** | 13.2% / 21.3% |
| Same, but leveraged Treasuries and gold while SPY is below its 200-day mean | 12.8% | 0.49 | -66% | 14.3% / 11.3% |

Even a portfolio picked knowing these 20 years, always almost fully in 2-3x US equity, makes 17% with an 81% fall;
2008 alone lost 61%. **20% a year over 2006-2025 is not reachable under these constraints without hindsight choices
outside the rule (3x tech or semis), and even those carry falls near -80%.**

## Defects found and fixed during the round (all re-run; only post-fix numbers count)

1. **Phantom churn.** Positions meant to be left alone were re-traded every decision day, paying a commission and a
   spread each time. Found when a static five-fund book made 8.1% in the engine against 9.5% by hand; after the fix,
   9.63% against 9.66%.
2. **A sliver of margin.** Kept positions drifting could push weights above 100%. Found by a test; new targets are now
   scaled into the room left.
3. **Ruin printed as "nan".** With costs doubled, commissions wiped some books out and the CAGR printed "nan". It now
   reports -100%.
4. **Selector switch costs** left out commission tickets (under 0.05 points).
5. **Wording.** The protocol's wording of S3 had dropped a hurdle that the design and the code contained.

An independent engine audit (two lenses and a judge) confirms the accounting:
* an SSO-only book makes 13.985% against SSO's total return of 13.994%;
* SPY after withholding makes 10.32%;
* no split artefacts.

Every remaining bias lowers returns, and "20% is not reachable under these constraints" holds.

## Trial ledger

* Iteration 1: S1, S2, S3, C47, MS47 and the 1x-only MS47 sensitivity, 6 looks.
* Iteration 2: 5.
* Hindsight references: 2.

N = 435 + 13 = **448**.

## Limits

* Yahoo has no closed ETFs. The 1x slots and the 8 leveraged lines all still trade, so the survivorship bias is small
  but not zero.
* Unverified:
  * Firstrade's $0-commission date;
  * whether a Taipei Firstrade account may buy 2x/3x ETFs;
  * whether bond-ETF interest is actually withheld.
* The 2000-2005 warm-up is unlevered, and its TLT/IEF history uses the VUSTX/VFITX stand-ins.
