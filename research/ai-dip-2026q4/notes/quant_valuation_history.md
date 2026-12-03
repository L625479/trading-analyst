# Original Quant Analysis: US Equity Valuation vs. Rates, and Historical Analogs for Tech Corrections in Rising-Rate Regimes (as of Oct 31, 2026)

**How this was done.** Daily index data came from the Yahoo Finance chart API: ^GSPC from 1927, ^IXIC from 1971, ^NDX from Oct 1985, ^SOX from 1994, ^W5000, ^SPXEW, ^TNX and BZ=F. Rates, credit, CPI, Fed target and Z.1 data came from FRED CSV endpoints. CAPE, trailing P/E and trailing EPS came from multpl.com monthly tables. Forward P/E and EPS came from the FactSet Earnings Insight PDFs dated Oct 30 and Oct 23, 2026, which I downloaded and parsed myself. I did all calculations in Python with pandas.

**Last data dates.** Index closes run through **Oct 30, 2026** (Yahoo). FRED DGS10 and DFII10 run through **Oct 29, 2026**, and T10YIE through Oct 30. FRED Brent spot runs through Oct 27. CPI runs through Sep 2026. Z.1 equity market value runs through 2026 Q2 and GDP through 2026 Q3. multpl CAPE and P/E run through Oct 30, 2026. The FactSet data is as of the Oct 29 close (published Oct 30).

**Blocked source.** Stooq served a JavaScript proof-of-work bot-check, so I did not use it.

**Data-source URLs** (cited below as [FRED], [Yahoo], [multpl], [FactSet EI 10/30/26]):
- FRED: https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10 (and DFII10, T10YIE, DGS2, DFEDTAR, DFEDTARU, FEDFUNDS, BAMLC0A0CM, BAMLH0A0HYM2, DCOILBRENTEU, CPIAUCSL, CPILFESL, NCBEILQ027S, GDP)
- Yahoo: https://query1.finance.yahoo.com/v8/finance/chart/%5ENDX (and ^GSPC, ^IXIC, ^SOX, ^W5000, ^SPXEW, ^TNX, BZ=F)
- multpl: https://www.multpl.com/shiller-pe/table/by-month ; https://www.multpl.com/s-p-500-pe-ratio/table/by-month ; https://www.multpl.com/s-p-500-earnings/table/by-month
- FactSet Earnings Insight Oct 30, 2026: https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf

## Verified market snapshot (my data pull), with corrections to the brief's context

### Takeaway
Some figures in the brief are stale or inexact:
- The **10Y Treasury is ~4.93–4.98%, not 5.2–5.3%.** That 5.2–5.3% range was the early-October peak; the close of 5.31% on Oct 5 was the highest since May 2002.
- The **Nasdaq 100 is down 9.09% from its record on a closing basis.** It went past −10% only intraday on Oct 30.
- FRED's seasonally adjusted Sept CPI is **4.0% headline / 2.8% core y/y**. The brief says 3.7% / 2.6%.

### Cited Findings
- **S&P 500:**
  - Closed **7,580.07** on Oct 30, 2026. Its record close was **7,818.93 on Oct 6**, so it is down −3.05% (intraday high 7,844.52).
  - Down −1.82% on Oct 30. Up **+10.7% YTD.** — [Yahoo ^GSPC](https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC)
- **Nasdaq 100:**
  - Closed **28,384.85** on Oct 30, down **−3.46%** that day. Its record close was **31,224.47 on Oct 6**.
  - Close-to-close drawdown is **−9.09%**. The intraday low of 28,093.24 was −10.42% from the Oct 6 intraday high (31,361.37) and −10.03% from the record close.
  - A close below **~28,102** would mark a closing −10% correction. Up +12.4% YTD. — [Yahoo ^NDX](https://query1.finance.yahoo.com/v8/finance/chart/%5ENDX)
- **Nasdaq Composite:** 25,437.00, down −7.84% from its Oct 6 record close of 27,599.79. — [Yahoo ^IXIC](https://query1.finance.yahoo.com/v8/finance/chart/%5EIXIC)
- **Philadelphia Semiconductor Index (SOX):**
  - Closed **10,688.80**, down **−26.96%** from its **Jun 22, 2026** record of 14,634.72. It hit an earlier low of 10,447 on Jul 29.
  - Down −7.20% on Oct 30 alone. Still up +50.9% YTD. — [Yahoo ^SOX](https://query1.finance.yahoo.com/v8/finance/chart/%5ESOX)
- **10Y Treasury (DGS10):**
  - **4.98% on Oct 29**. Yahoo ^TNX closed at **4.929% on Oct 30**.
  - The 2026 high was **5.31% on Oct 5**. The last time DGS10 was at or above 5.31% was **May 14, 2002**; the 2007 high was below that.
  - Change: +56bp over 6 months (4.42% on Apr 29), +90bp over 12 months. — [FRED DGS10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10); [Yahoo ^TNX](https://query1.finance.yahoo.com/v8/finance/chart/%5ETNX)
- **10Y TIPS real yield (DFII10):** **2.63% on Oct 29**. The 2026 high was 2.95% on Oct 5. Up +67bp over 6 months and +85bp over 12 months. — [FRED DFII10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10)
- **10Y breakeven (T10YIE):** 2.34% on Oct 30, down 12bp over 6 months. Higher nominal yields since April come from **real yields, not inflation compensation**. — [FRED T10YIE](https://fred.stlouisfed.org/graph/fredgraph.csv?id=T10YIE)
- **2Y Treasury:** 4.61% on Oct 29. The 2026 high was 4.92% on Sep 28. — [FRED DGS2](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS2)
- **Fed funds target:**
  - Upper bound **4.00%** since **Sep 17, 2026** (target range 3.75–4.00%), after 3.75% from Dec 11, 2025.
  - Target path: 5.50% (2024) → 4.75 → 4.50 (Dec 2024) → 4.25 (Sep 2025) → 4.00 (Oct 2025) → 3.75 (Dec 2025) → **4.00 (Sep 2026)**. — [FRED DFEDTARU](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU)
- **Credit spreads:**
  - IG OAS: **0.89%** on Oct 29 (2026 range 0.73–0.94).
  - HY OAS: **3.26%** (2026 range 2.60–3.46).
  - Credit is not under stress. — [FRED BAMLC0A0CM](https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLC0A0CM); [FRED BAMLH0A0HYM2](https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLH0A0HYM2)
- **VIX:** 19.42 at the Oct 30 close, with an intraday high of 23.93. — [Yahoo ^VIX](https://query1.finance.yahoo.com/v8/finance/chart/%5EVIX)
- **Brent:**
  - Front-month futures (BZ=F): **$117.64** on Oct 30.
  - FRED dated-Brent spot: **$123.10** on Oct 27. The 2026 high was $138.21 on Apr 7. Up +$57.6 y/y. — [Yahoo BZ=F](https://query1.finance.yahoo.com/v8/finance/chart/BZ=F); [FRED DCOILBRENTEU](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU)
- **CPI (FRED, seasonally adjusted):** Sept 2026 headline **4.02% y/y**, core **2.79% y/y**. The brief says 3.7% / 2.6%; the difference may be SA vs NSA or a different release, and I could not reconcile it. — [FRED CPIAUCSL](https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL); [FRED CPILFESL](https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPILFESL)
- **FactSet updates (Oct 30 report, data as of Oct 29):**
  - Forward 12M P/E: **18.7**. The 5-year average is 19.8 and the 10-year average is 19.1. It was 19.0 on Sep 30.
  - Trailing P/E: 25.9.
  - Q3 blended EPS growth: **30.2%** (29.5% on Oct 23).
  - CY2026 EPS growth: **32.9%**; CY2026 bottom-up EPS: **$363.94**. CY2027 EPS growth: **16.3%**.
  - Bottom-up target: 9,327.80 (+20.8% vs 7,720.39). — [FactSet EI 10/30/26](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf)
- **"Magnificent 7" in Q3 2026 (FactSet):**
  - Aggregate earnings **missed estimates by 14.7%**; 2 of the 5 that have reported beat.
  - Blended growth fell to **22.6%** from 33.6% on Sep 30. The other 493 companies are at **32.6%**.
  - This would be the first quarter since Q4 2022 in which the Mag 7 grew earnings more slowly than the other 493.
  - Apple reports Nov 2; NVIDIA reports **Nov 17**. — [FactSet EI 10/30/26](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf)

### Inferences
- **The current tech drawdown is not a rates shock, at least not over the last 3½ weeks.** Since the Oct 6 peak, the 10Y fell about 33bp and TIPS about 32bp, while the NDX fell 9%. The trigger looks like earnings and AI expectations: Mag 7 misses, and the SOX down 27% from its June peak. The level of yields is still a valuation headwind.
- **The S&P drawdown (−3%) is mild next to NDX (−9%) and SOX (−27%).** Over Oct 6–30, the equal-weight S&P rose +2.8%. This is a rotation within equities, not broad de-risking. Credit spreads are tight, consistent with that.

### Gaps
- I could not obtain an official NSA CPI print. The 3.7% / 2.6% figures in the brief are unverified; FRED SA shows 4.0% / 2.8%.

## Q1. Equity risk premium now vs. history; implied P/E on 2027 EPS

### Takeaway
At the Oct 30 close, I estimate the S&P 500 forward P/E at **≈18.4x**, a **5.45% forward earnings yield**:
- **Nominal "Fed-model" ERP** (earnings yield minus the 10Y Treasury) is about **+0.5%**. It was **−0.03% on Sep 30** with the 10Y at 5.29%. This is the thinnest ERP since the 2000–02 era, which was negative (−2.1% at the Mar 2000 peak).
- **Real ERP** (earnings yield minus TIPS) is **≈2.8%**. That compares with ~4.2% in Oct 2007, ~5.0% at the Oct 2022 low, and ~2.6% in late Oct 2025.
- **Shiller CAPE 40.1 is in the 98.6th percentile since 1871.** CAPE yield minus TIPS is ~−0.1%, the lowest since TIPS data began in 2003.
- **On 2027 EPS of $385–$450, the index trades at 16.8–19.7x.**

### Cited Findings
- **Inputs:**
  - FactSet forward P/E 18.7 at the 7,720.39 close (Oct 29) implies forward 12M EPS of **$412.9**.
  - At 7,580.07 (Oct 30), that is a forward P/E of **18.36** and an earnings yield of **5.45%**.
  - Rates: 10Y 4.929% (^TNX, Oct 30) and TIPS 2.63% (DFII10, Oct 29). — calculation from [FactSet EI 10/30/26](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf), [Yahoo ^GSPC](https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC), [FRED DFII10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10)

**ERP history table (my calculation).** Forward earnings yield is 1/forward P/E. Yields come from FRED on each date.

| Date | Fwd P/E | Fwd EY | 10Y | **EY − 10Y** | 10Y TIPS | **EY − TIPS** | P/E source |
|---|---|---|---|---|---|---|---|
| 2000-03-24 (S&P peak) | 24.4 | 4.10% | 6.20% | **−2.10%** | n/a (FRED TIPS starts 2003) | n/a | [FactSet](https://insight.factset.com/highest-forward-12-month-p/e-ratio-for-sp-500-since-2002) |
| 2007-10-09 (S&P peak) | 15.2 | 6.58% | 4.67% | **+1.91%** | 2.34% | **+4.24%** | FactSet via [icfs.com](https://icfs.com/financial-knowledge-center/sp-500-pe-ratio) |
| 2018-09-20 (pre-Q4 selloff) | ~16.8 | 5.95% | 3.07% | +2.88% | 0.92% | +5.03% | approx., read from FactSet 10-yr chart |
| 2018-12-24 (trough) | ~13.6 | 7.35% | 2.74% | +4.61% | 0.99% | +6.36% | approx., chart |
| 2020-03-23 | ~13.2 | 7.58% | 0.76% | +6.82% | −0.04% | +7.62% | approx., chart |
| 2021-12-31 (pre-2022 bear) | ~21.5 | 4.65% | 1.52% | +3.13% | −1.04% | +5.69% | approx., chart |
| 2022-10-12 (bear trough) | ~15.2 | 6.58% | 3.91% | +2.67% | 1.62% | +4.96% | approx., chart |
| 2023-10-27 (10Y ~5% episode) | ~17.1 | 5.85% | 4.84% | +1.01% | 2.42% | +3.43% | approx., chart |
| 2025-10-29 | ~22.9 | 4.37% | 4.08% | +0.29% | 1.78% | +2.59% | approx., chart |
| 2026-09-30 | 19.0 | 5.26% | 5.29% | **−0.03%** | 2.93% | +2.33% | [FactSet EI 10/30/26](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf) |
| 2026-10-29 | 18.7 | 5.35% | 4.98% | +0.37% | 2.63% | +2.72% | FactSet EI 10/30/26 |
| **2026-10-30 (est.)** | **18.36** | **5.45%** | **4.93%** | **+0.52%** | **2.63%** | **+2.82%** | derived |

("approx., chart" means read off the FactSet "Forward 12M P/E: 10 Years" chart on p.35 of the 10/30/26 report, accurate to about ±0.3x.)

- **FactSet 10-year chart:**
  - Peaks: ~23.4x in Sept 2020 and ~23x in late 2025.
  - Lows: ~13.1x in Mar 2020, ~13.5x in Dec 2018, ~15.1x in Oct 2022.
  - Current 18.7x is the lowest reading since about late 2023. — [FactSet EI 10/30/26, p.35 chart](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf)
- **Conflicting Mar 2000 forward P/E figures:** FactSet's own article gives **24.4 on Mar 24, 2000**. icfs.com attributes **25.6** to FactSet. — [FactSet](https://insight.factset.com/highest-forward-12-month-p/e-ratio-for-sp-500-since-2002); contradicted by [icfs.com](https://icfs.com/financial-knowledge-center/sp-500-pe-ratio)

**Implied P/E at 7,580.07 on different EPS bases (my calculation):**

| EPS basis | EPS | P/E | EY | EY − 10Y (4.93%) | EY − TIPS (2.63%) |
|---|---|---|---|---|---|
| CY2026 FactSet bottom-up | $363.94 | 20.83 | 4.80% | −0.13% | +2.17% |
| Goldman 2027 (per brief) | $385 | 19.69 | 5.08% | +0.15% | +2.45% |
| JPM 2027 (per brief) | $420 | 18.05 | 5.54% | +0.61% | +2.91% |
| FactSet CY2027 (363.94 × 1.163) | $423.3 | 17.91 | 5.58% | +0.65% | +2.95% |
| Jefferies 2027 (per brief) | $450 | 16.84 | 5.94% | +1.01% | +3.31% |

- CY2026 EPS ($363.94) and CY2027 growth (+16.3%) come from [FactSet EI 10/30/26](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf). I did not verify the bank 2027 estimates; they are as given in the brief.

**Fed-model sensitivity grid.** Fair forward P/E = 1/(10Y + target ERP). Implied S&P level = $412.9 × P/E.

| Target ERP | 10Y 4.50% | 10Y 4.93% (now) | 10Y 5.31% (Oct 5 high) |
|---|---|---|---|
| −0.5% | 25.0x (10,321) | 22.6x (9,320) | 20.8x (8,583) |
| 0.0% | 22.2x (9,175) | 20.3x (8,374) | 18.8x (7,775) |
| +0.5% (≈ now) | 20.0x (8,257) | 18.4x (7,603) | 17.2x (7,106) |
| +1.0% (≈ Oct 2023) | 18.2x (7,506) | 16.9x (6,962) | 15.8x (6,543) |
| +2.0% (≈ Oct 2007) | 15.4x (6,352) | 14.4x (5,958) | 13.7x (5,648) |

**Real-ERP grid.** Fair P/E = 1/(TIPS + ERP).
- At TIPS 2.63%: ERP 2.5% → 19.5x (8,048); ERP 3.0% → 17.8x (7,333); ERP 3.5% → 16.3x (6,735).
- At TIPS 2.95% (the Oct 5 high): ERP 3.0% → 16.8x (6,939).

**Shiller CAPE and trailing measures (multpl data, my percentiles):**
- **CAPE 40.13** on Oct 30, 2026 (40.81 Oct 1). That is the **98.6th percentile of all months since 1871** and the 94.1st since 1990.
  - Higher only around the dot-com peak: max **44.19 in Dec 1999**.
  - Above the 2021 peak (38.58) and well above Oct 2007 (27.32). — [multpl Shiller PE](https://www.multpl.com/shiller-pe/table/by-month)
- **Trailing P/E 25.86** (multpl estimate, Oct 30). TTM GAAP EPS was $298.03 at Jun 2026, **+28.2% y/y**. — [multpl P/E](https://www.multpl.com/s-p-500-pe-ratio/table/by-month); [multpl earnings](https://www.multpl.com/s-p-500-earnings/table/by-month)
- **Trailing earnings yield minus 10Y** = 3.87% − 4.98% = **−1.11%**:
  - 30th percentile of months since 1962: about 30% of months were lower, almost all of them 1960s–2002, when yields were structurally high.
  - **3rd percentile since 2003.**
  - Comparison months: Mar 2000 −2.72%, Jan 2000 −3.22%, Aug 1987 −4.09%, Dec 1994 −1.09%, Oct 2007 +0.31%, Oct 2022 +0.91%, Dec 2024 −0.89%.
  - Every month with a lower gap falls in 1989–2002, 2009 (when earnings collapsed), or 2026. — calculation from [multpl](https://www.multpl.com/s-p-500-pe-ratio/table/by-month) + [FRED DGS10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10)
- **Excess CAPE yield, TIPS version** (1/CAPE − 10Y TIPS):
  - **≈−0.14%** on Oct 30 (2.49% − 2.63%). The October monthly average was **−0.34%**, the lowest month since FRED TIPS data begin in 2003 (1st percentile).
  - Comparison months: Oct 2007 +1.46%, Oct 2022 +2.10%, Dec 2021 +3.60%, Oct 2023 +1.07%, Dec 2024 +0.56%, Dec 2025 +0.63%. — calculation from [multpl](https://www.multpl.com/shiller-pe/table/by-month) + [FRED DFII10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10)
- **Excess CAPE yield, Shiller-style proxy** (real rate = 10Y minus trailing 10-year CPI inflation, so it extends back to 1962):
  - **+0.89%** in Sept 2026, the **10th percentile since 1962**.
  - Lower months: 1967–70, 1994–2002, and **Dec 1999 / Mar 2000 at −1.07% / −1.05%**.
  - So on this measure the market is expensive but **not at 2000 extremes**. Today's trailing 10-year inflation (3.41%) lowers the proxy real rate. — calculation from [multpl](https://www.multpl.com/shiller-pe/table/by-month), [FRED DGS10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10), [FRED CPIAUCSL](https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL)

### Inferences
- **Two readings conflict.** On the FactSet forward P/E, the S&P looks below its 5- and 10-year averages (18.7 vs 19.8 / 19.1). But high bond yields have nearly erased the yield premium:
  - The nominal ERP of +0.4% to +0.5% is the lowest in the FactSet-anchored reference set except Sep 30, 2026 (−0.03%) and late 2025 (+0.29%), and above only the 2000 bubble (−2.1%).
  - The real ERP (~2.8%) is about 1.4pp below Oct 2007 and about 2.2pp below the Oct 2022 low.
- **The multiple has de-rated while earnings grew.** The forward P/E went from ~23x to ~18.4x in 12 months even as the index rose (+10.7% YTD), because forward EPS surged. The cheapness depends on 2026–27 estimates (+32.9% / +16.3%) holding.
  - If 2027 EPS comes in at Goldman's $385 instead of ~$423, the multiple is ~19.7x, with ERP near zero against the 10Y.
- **Rough fair-value bands:**
  - Holding today's thin ERP (~0.5%) at a 4.93% 10Y supports roughly the current level (~7,600).
  - Returning to Oct 2023's ERP (~1.0%) implies ~6,960 (−8%).
  - At the Oct 5 yield high (5.31%) with ERP 0.5%: ~7,100.
  - Upside to the 8,000s needs the 10Y back toward 4.5% or ERP compression toward zero/negative (2000-style).
- **Long-history measures are more stretched than the forward P/E suggests.** The forward P/E is mid-range, but trailing/CAPE-based measures are in the top 1–3% of post-2003 history. The gap reflects very fast expected earnings growth, which is the main risk if AI earnings disappoint (see the Mag 7 Q3 miss).

### Gaps
- No free daily forward-P/E history before 2016 was available. Pre-2016 points (2000, 2007) are single sourced values, and 2018–2025 points are read off a chart (about ±0.3x). So the ERP percentile is a reference-point comparison, not a full-distribution rank.
- The FRED 10Y TIPS series starts in 2003, so I cannot compute a TIPS-based ERP for 2000.

## Q2. Nasdaq 100 / tech valuation vs. 2000 and 2021 peaks

### Takeaway
The S&P 500 **Information Technology sector trades at 19.9x forward earnings**, far below its own 5-year (25.5x) and 10-year (23.1x) averages and roughly in line with the S&P 500 (18.7x). Communication Services is at 16.0x.

I could not find a verified current Nasdaq 100 forward P/E. A sector-weighted estimate puts it around **~20–22x**. That would be about **one-third of the ~57x at the 2000 peak** and **about 30% below the ~30x at the 2020–21 peak**.

### Cited Findings
- **FactSet sector forward 12M P/E** (Oct 29, 2026), each with its 5-yr / 10-yr averages:

| Sector | Fwd P/E | 5-yr avg | 10-yr avg |
|---|---|---|---|
| Info Tech | **19.9** | 25.5 | 23.1 |
| Comm Services | **16.0** | 18.3 | 17.7 |
| Consumer Discretionary | **23.8** | 25.9 | 25.6 |
| Consumer Staples | 22.9 | — | — |
| Industrials | 22.8 | — | — |
| Health Care | 20.0 | — | — |
| S&P 500 | 18.7 | — | — |
| Energy | 13.2 | — | — |
| Financials | 14.9 | — | — |

  — [FactSet EI 10/30/26, p.34 chart](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf)
- **IT earnings:** Q3 2026 blended earnings growth is **67.5%** (63.8% on Sep 30). FactSet's bottom-up target implies **+27.9%** upside for IT over 12 months. — [FactSet EI 10/30/26](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_103026.pdf)
- **NDX forward P/E history:** about **57x in March 2000** — [Benzinga](https://benzinga.com/z/39321675). About **30x in November 2021** — [Bloomberg Opinion (J. Levin)](https://www.bloomberg.com/opinion/articles/2022-11-21/nasdaq-100-peak-a-year-later-it-was-a-bubble-after-all). The two figures come from different sources and bases.
- **NDX April 2026:** one low-quality source (an exchange blog) gives **~25x forward**. Unverified. — [BingX](https://bingx.com/ur/learn/article/nasdaq-100-nas100-outlook-and-price-prediction-is-nas100-a-good-investment)
- **Price moves:** NDX is down 9.1% from Oct 6. NDX outperformed the S&P since end-2023 (+68.7% vs +58.9%). — [Yahoo](https://query1.finance.yahoo.com/v8/finance/chart/%5ENDX)

### Inferences
- **NDX estimate method:** weights of roughly 55–60% tech, ~15% communication services, ~13–15% consumer discretionary, with the rest near 20x, applied as a harmonic average of the FactSet sector P/Es. That gives **~19.5–20x**.
- NDX constituents skew to higher-multiple names such as Tesla, and the NDX holds non-S&P names. So **~20–22x** is a reasonable but **unverified** range. Even at ~25x, it is far below 2000 (~57x) and below 2021 (~30x).
- **Tech multiples have already compressed a lot.** IT at 19.9x is about 22% below its 5-year average, a de-rating consistent with real yields up ~85bp y/y.
- **The risk is now on the earnings side** (E), not the multiple (P): IT earnings growth of 67.5% is extraordinary, and the Mag 7 just missed by 14.7% in aggregate.

### Gaps
- I could not obtain a verified current forward P/E for the Nasdaq 100 or the Mag 7 as a group (FactSet's Mag 7 section gives growth, not P/E). The Nasdaq 100 figure above is my estimate, not a sourced value.

## Q3. Historical analogs: Nasdaq ≥10% corrections and the rate regime

### Takeaway
Tech corrections that started while the **10Y was rising and the Fed was hiking**, as now, did **not** systematically go deeper in the Nasdaq 100 era (1985+). Their median max drawdown was ~12%, though 12-month forward returns were lower than in other regimes.

Adding the 1970s–80s inflation era (Nasdaq Composite, 1971+) flips the result. Rising-rate, Fed-hiking corrections then had a **median max drawdown of −22% to −25%**, with **57–73% going to −20% or worse** and flat-to-negative 3–6 month forward returns.

Today's setup sits squarely in the "10Y up and Fed hiking" bucket: 10Y +56bp over 6 months and a Sept hike.

### Cited Findings (all my calculations from [Yahoo ^NDX/^IXIC](https://query1.finance.yahoo.com/v8/finance/chart/%5ENDX), [FRED DGS10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10), [FRED DFEDTAR](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTAR)/[DFEDTARU](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU)/[FEDFUNDS](https://fred.stlouisfed.org/graph/fredgraph.csv?id=FEDFUNDS))

**Method:**
- **Definition A (ATH-based):** an episode starts at an all-time-high close. It counts once the close is ≥10% below that high, and it ends at the next new all-time-high close.
- **Definition B (52-week-high-based):** the reference is the trailing 252-day high at the crossing, and the episode ends at a new 252-day high. B adds the 2000–2015 sub-cycles that A merges into one 15-year episode.
- **Forward returns** run 63, 126 and 252 trading days from the close on the day −10% was first crossed.
- **Max drawdown** is measured from the reference peak.
- **Rate regime at the crossing date:**
  - "10Y up" = DGS10 change over the prior 6 months > 0.
  - "Fed hiking" = fed funds target (effective FF before Oct 1982) higher than 6 months earlier.

**Current state (Oct 30, 2026):**
- NDX: −9.09% close, −10.4% intraday.
- 10Y 6-month change: **+0.56pp**. Fed 6-month change: **+0.25pp**.
- So the current case falls in the "10Y up ≥50bp" and "both" buckets.

**Conditional on a −9% close, the base rate for going further** (completed ATH-to-ATH episodes):

| Index | n | Reached −10% | −15% | −20% | −30% | Median max DD |
|---|---|---|---|---|---|---|
| NDX | 36 | 94% | 42% | 22% | 11% | −13.8% |
| IXIC | 37 | 84% | 46% | 35% | 19% | −13.7% |

- Forward returns from the first −9% close:
  - NDX: 3m median +8.0% (69% positive); 12m median +19.6% (79% positive).
  - IXIC: 3m median +7.1%; 12m median +14.2%.

**Summary statistics, NDX 1985–2026, Definition A (34 episodes)** (median max DD; % reaching −20% / −30%; median forward 3m / 6m / 12m; % positive at 12m):

| Regime | n | Med max DD | ≥20% | ≥30% | Fwd 3m | Fwd 6m | Fwd 12m | 12m >0 |
|---|---|---|---|---|---|---|---|---|
| All | 34 | −14.1% | 24% | 12% | +9.8% | +17.9% | +25.8% | 76% |
| 10Y up (6m) | 17 | −11.9% | 24% | 12% | +12.2% | +18.9% | +17.7% | 65% |
| 10Y flat/down | 17 | −16.3% | 24% | 12% | +7.9% | +15.2% | +38.4% | 88% |
| 10Y up ≥50bp | 12 | −11.9% | 25% | 17% | +12.2% | +20.3% | +14.5% | 67% |
| Fed hiked (6m) | 11 | −12.0% | 27% | 18% | +9.5% | +15.0% | +17.3% (mean +5.3%) | 64% |
| Fed not hiking | 23 | −14.2% | 22% | 9% | +11.6% | +21.9% | +38.4% | 83% |
| **10Y up AND Fed hiking** | **8** | **−11.9%** | **25%** | **12%** | **+9.8%** | **+15.2%** | **+13.5% (mean +8.1%)** | **62%** |

**NDX Definition B (45 episodes, adds 2004–2015 sub-cycles and the Oct 2023 dip):**
- All: median max DD −14.2%; 20% of episodes reached −20%; 12m median +21.0% (80% positive).
- 10Y up AND Fed hiking (n=11): median max DD −12.0%; 18% reached −20%; 3m +9.5%; 6m +15.0% (91% positive); 12m +17.3% (73% positive).

**Nasdaq Composite 1971–2026, Definition A (31 episodes):**

| Regime | n | Med max DD | ≥20% | ≥30% | Fwd 3m | Fwd 6m | Fwd 12m | 12m >0 |
|---|---|---|---|---|---|---|---|---|
| All | 31 | −16.4% | 42% | 23% | +5.1% | +18.2% | +21.9% | 74% |
| 10Y up | 19 | −20.4% | 53% | 26% | +0.7% | +6.3% | +15.3% | 63% |
| 10Y flat/down | 12 | −13.3% | 25% | 17% | +8.2% | +19.6% | +36.3% | 92% |
| Fed hiked | 13 | −23.6% | 62% | 31% | −0.2% | +6.3% | +14.6% | 62% |
| Fed not hiking | 18 | −14.6% | 28% | 17% | +8.6% | +20.0% | +26.2% | 83% |
| **10Y up AND Fed hiking** | **11** | **−24.9%** | **73%** | **36%** | **−0.3%** | **−2.6%** | **+10.3% (mean +4.1%)** | **55%** |

- IXIC Definition B (42 episodes), 10Y up AND Fed hiking (n=14): median max DD −22.0%; 57% reached −20%; 3m +0.3%; 6m +5.5%; 12m +15.3% (64% positive).

**S&P 500 1962–2026, Definition A (21 episodes):**
- All: median max DD −19.9%; 48% reached −20%; 12m median +10.9%.
- 10Y up AND Fed hiking (n=9): median max DD −22.2%; 56% reached −20%; 12m median +5.0%.
- Fed hiked (n=10): 12m median −1.2%; 50% positive.

**Named analog episodes (NDX, Definition A unless noted)** (peak → −10% crossing → trough; max DD; days from peak to recovery; 10Y 6m change / Fed 6m change at crossing; forward 3m / 6m / 12m from crossing):

| Episode | Peak | −10% cross | Trough | Max DD | Peak→recovery | Δ10Y / ΔFed (6m) | Fwd 3m / 6m / 12m |
|---|---|---|---|---|---|---|---|
| 1987 crash | 1987-10-05 | 10-16 | 10-26 | −39.9% | 599d | +2.20 / +1.31 | −13.2 / −5.3 / −4.3 |
| **1994 bond rout** | 1994-03-17 | 04-04 | 06-24 | −15.9% | 307d | **+1.82 / +0.50** | −4.9 / +4.6 / +19.5 |
| 1999 summer (rate hikes) | 1999-07-16 | 08-04 | 08-10 | −12.0% | 40d | +1.07 / +0.25 | +19.2 / +69.0 / +58.3 |
| Jan 2000 | 2000-01-03 | 01-06 | 01-06 | −11.9% | 16d | +0.69 / +0.50 | +22.3 / +15.0 / −32.1 |
| **Mar 2000 bubble top** | 2000-03-27 | 04-03 | 2002-10-07 | **−82.9%** | 5,699d (2015) | 0.00 / +0.75 | −6.7 / −15.2 / **−65.7** |
| 2018 Feb (vol shock) | 2018-01-26 | 02-08 | 02-08 | −10.2% | 42d | +0.56 / +0.25 | +10.4 / +18.4 / +9.6 |
| **2018 Q4** | 2018-08-29 | 10-24 | 12-24 | −23.0% | 231d | +0.10 / +0.50 | −1.4 / +15.5 / +18.3 |
| **2022 bear** | 2021-11-19 | 2022-01-20 | 2022-12-28 | −35.6% | 756d | +0.60 / 0.00* | −7.6 / −16.5 / −20.0 |
| **Oct 2023 (10Y→5%)** (Def. B) | 2023-07-18 | 10-26 | 10-26 | −10.9% | 125d | **+1.43 / +0.50** | +24.7 / +26.0 / **+44.2** |
| Aug 2024 (yen carry) | 2024-07-10 | 08-02 | 08-07 | −13.6% | 119d | −0.23 / 0.00 | +7.9 / +17.0 / +26.4 |
| **Apr 2025 (tariffs)** | 2025-02-19 | 03-10 | 04-08 | −22.9% | 125d | +0.57 / −1.00 | +12.2 / +22.7 / +28.5 |
| Mar 2026 | 2025-10-29 | 2026-03-27 | 2026-03-30 | −12.1% | 168d | +0.24 / −0.50 | +28.7 / +30.9 / n/a |
| Jul 2026 | 2026-06-02 | 07-29 | 07-29 | −11.3% | 112d | +0.43 / 0.00 | +9.0 / n/a / n/a |
| **Now** | 2026-10-06 | not yet on a close (−9.09%) | — | — | — | **+0.56 / +0.25** | — |

\*The 2022 crossing came before the first hike (Mar 2022), so my 6-month look-back records "not hiking" even though hikes were fully priced. This understates the "hiking" bucket's damage.

**Nasdaq Composite 1970s–80s rising-rate / hiking episodes behind the IXIC result:**

| Episode | Max DD | Δ10Y / ΔFed (6m) | Fwd 12m |
|---|---|---|---|
| 1973–74 | −59.9% | +0.39 / +1.77 | −24.0% |
| 1978 | −20.4% | +0.52 / +2.07 | +10.3% |
| 1980 | −24.9% | +3.78 / +5.76 | +34.5% |
| 1981–82 | −28.8% | +2.11 / +1.89 | −15.4% |
| 1983–84 | −31.5% | +1.21 / +0.94 | −15.5% |
| 1987 | −36.0% | +2.20 / +1.31 | −5.3% |

**Durations:** NDX median time from crossing −10% to trough is short. Many troughs were within 0–15 trading days (e.g., 2023, 2024, both 2026 episodes). Deep episodes took 40–630 trading days.

### Inferences
- **Base rates for the current setup:**
  - A −9% close has turned into a closing −10% about 94% of the time for the NDX.
  - Only about **1 in 4–5** NDX corrections reached a bear market (−20%), even in rising-rate / hiking regimes (1985+).
  - **Median eventual max drawdown is ~12–14%.** From −9%, that is another ~3–5% of downside in the median case.
- **The rate regime matters more in the longer sample.** The 1970s–80s cases (inflation plus aggressive hiking) produced −20% to −60% drawdowns. Today has inflation-like features (headline CPI ~4%, Brent ~$115–123, a Fed hiking off 3.75%) but core inflation is ~2.6–2.8%. So the outcome probably sits **between** the benign NDX-era distribution and the IXIC 1970s–80s distribution.
- **Which analogs fit best:**
  - **1994** (10Y +182bp, Fed hiking; −15.9%, 10 months to recover).
  - **2018 Q4** (Fed hiking, −23%).
  - **Oct 2023** (10Y up 143bp to ~5%; the bottom came the day −10% was crossed, then +44% in 12 months).
- **Worst-case analogs:** **Mar 2000** and **2022**. Both started with very high valuations (NDX ~57x and ~30x forward). If my ~20–22x NDX estimate is right, today's multiple is lower, which argues against a 2000-style outcome unless earnings fall.
- **The 2026 pattern so far:** two prior 2026 NDX corrections (−12.1% in March, −11.3% in July) both recovered within 2–4 months. Dip-buying has been rewarded repeatedly this cycle, which may itself be a positioning risk.
- **Important difference from 1994 and 2022:** the current selloff came while yields were *falling* (see Q5). It is more like an earnings/AI-expectations correction, closer to 2018 Q4 or 2024's AI-led wobble than to a pure rate shock.

### Gaps
- The samples are small (8–14 episodes per regime bucket) and the episodes overlap. None of these differences is statistically significant.
- I used price-only indices (no dividends).
- The NDX regime result depends on the sample start: 1985 excludes the 1970s.
- Definition A merges 2000–2015 into one episode. Definition B mitigates this.

## Q4. Midterm-year seasonality (from Oct 31 of midterm years)

### Takeaway
From the last close on or before Oct 31 of a midterm year, the S&P 500 rose over the next 6 and 12 months in **19 of 19 midterm years since 1950**:
- Mean returns: **+7.9% (3m), +14.8% (6m), +16.6% (12m)**.
- Other years: +3.2% / +4.3% / +6.9%.

Nasdaq results are similar. The base point for 2026 is the Oct 30 close (7,580.07 S&P; 28,384.85 NDX; 25,437 IXIC), since Oct 31 is a Saturday.

### Cited Findings (my calculations from [Yahoo ^GSPC/^IXIC/^NDX](https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC); horizons end Jan 31, Apr 30 and Oct 31 of the following year)

| Index / sample | n | 3m mean / median / % up | 6m mean / median / % up | 12m mean / median / % up / worst |
|---|---|---|---|---|
| **S&P midterm years 1950–2022** | 19 | **+7.9 / +8.0 / 79%** | **+14.8 / +15.2 / 100%** | **+16.6 / +16.3 / 100% / +3.0%** |
| S&P non-midterm years | 57 | +3.2 / +4.0 / 72% | +4.3 / +4.5 / 68% | +6.9 / +7.7 / 74% / −37.5% |
| **Nasdaq Comp. midterm years 1974–2022** | 13 | +9.7 / +7.0 / 77% | +19.5 / +14.6 / 100% | +25.9 / +20.8 / 92% / −10.4% (1986) |
| Nasdaq Comp. non-midterm | 42 | +5.0 / +5.3 / 74% | +5.4 / +6.1 / 64% | +9.3 / +12.6 / 79% |
| **NDX midterm years 1986–2022** | 10 | +11.5 / +4.8 / 60% | +21.4 / +13.4 / 100% | +34.4 / +27.8 / 100% / +3.9% |
| NDX non-midterm | 30 | +5.1 / +5.6 / 73% | +5.8 / +6.1 / 67% | +12.2 / +17.6 / 83% |

- **S&P 12m returns after midterm Oct 31** (%):
  - 1950s–80s: 1950 17.5, 1954 33.6, 1958 12.1, 1962 30.9, 1966 16.3, 1970 13.2, 1974 20.5, 1978 9.3, 1982 22.3, 1986 3.2.
  - 1990 onward: 1990 29.1, **1994 23.1**, 1998 24.1, 2002 18.6, 2006 12.4, 2010 5.9, 2014 3.0, **2018 12.0**, **2022 8.3**.
- **3-month S&P returns were negative in 4 of 19 cases:** 1994 −0.4, 2002 −3.4, 2014 −1.1, 2018 −0.3.
- **NDX 3-month returns were negative in 4 of 10:** 1994 −1.9, 2002 −0.7, 2014 −0.2, 2018 −0.9.
- **Rising-rate midterm years:** 1994 (Fed hiking) had a flat first 3 months, then +23% over 12 months. 2018 (Fed hiking) fell into the Dec 2018 low, then +12% over 12 months. 2022 (Fed hiking) returned +8.3% over 12 months.

### Inferences
- The seasonal tailwind is one of the most consistent patterns in US equity data. But n=19 is small, and the years overlap with other drivers.
- In the closest rate analogs (1994, 2018, 2022), the **first 3 months were flat to negative** before the 6–12 month gains. So seasonality does not argue against further near-term downside.

### Gaps
- There is no theory-based control. This is a calendar regularity with small samples. The NDX sample (n=10) is especially thin.

## Q5. Rates sensitivity: Nasdaq 100 vs. 10Y yield changes, 2022 vs. 2026

### Takeaway
On daily data, **2026 YTD NDX sensitivity to yields is higher than in 2022**:
- Correlation with Δ10Y: −0.25 in 2026 vs −0.16 in 2022.
- Beta: about **−0.85% NDX per +10bp real yield** in 2026 vs −0.61% in 2022.
- The 63-day rolling correlation reached **−0.65 in May 2026**.

But the relationship **broke during the current selloff**. Over Oct 6–30, NDX moved *with* yields (correlation +0.63): it fell 9% while the 10Y fell 33bp. That points to an earnings/AI-driven correction, not a rate-driven one. In level terms, 2022 NDX tracked real yields closely (R² 0.87); 2025–26 does not (R² 0.19).

### Cited Findings (my calculations from [Yahoo ^NDX](https://query1.finance.yahoo.com/v8/finance/chart/%5ENDX), [FRED DGS10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10), [FRED DFII10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10))

| Period | Daily corr(NDX ret, Δ10Y) | corr(NDX, ΔTIPS) | NDX beta per +10bp real yield | Δ10Y | ΔTIPS | NDX % |
|---|---|---|---|---|---|---|
| 2013 (taper) | +0.13 | −0.01 | −0.01% | +1.26 | +1.47 | +35.0% |
| 2018 | +0.30 | +0.21 | +1.04% | +0.29 | +0.54 | −1.0% |
| **2022** | **−0.16** | **−0.24** | **−0.61%** | +2.36 | +2.62 | −33.0% |
| 2023 | −0.12 | −0.15 | −0.27% | 0.00 | +0.14 | +53.8% |
| 2024 | −0.01 | −0.08 | −0.20% | +0.70 | +0.52 | +24.9% |
| 2025 | +0.18 | +0.03 | +0.12% | −0.40 | −0.31 | +20.2% |
| **2026 YTD** | **−0.25** | **−0.25** | **−0.85%** | +0.80 | +0.70 | +16.4% |
| Jul 1–Oct 30, 2026 | −0.12 | −0.07 | −0.19% | +0.54 | +0.43 | −2.9% |
| **Oct 6–30, 2026** | **+0.63** | **+0.70** | **+2.16%** (sign flipped) | −0.33 | −0.32 | −5.4% (−9.1% from peak close) |

- **Weekly data**, correlation of NDX with Δreal yield (beta per +10bp):
  - 2022: −0.32 (−0.74%)
  - 2023: −0.36 (−0.69%)
  - 2024: −0.35 (−0.95%)
  - 2025: +0.24 (+0.76%)
  - 2026: −0.13 (−0.45%)
- **63-day rolling daily correlation (NDX vs Δ10Y):**
  - 2022: average −0.07, minimum −0.43.
  - 2026: average **−0.28**, minimum **−0.68**, maximum +0.17.
  - 2026 month-ends: Jan −0.07, Feb +0.07, Mar −0.23, Apr −0.24, **May −0.65**, Jun −0.47, Jul −0.42, Aug −0.35, Sep −0.44, **Oct −0.05**.
- **Level ("duration-style") regression** of log(NDX) on the 10Y TIPS level:
  - Nov 2021–Dec 2022: slope **−13.3% per +100bp, R² 0.87**.
  - Jan 2025–Oct 2026: slope **+22.3% per +100bp, R² 0.19**. The positive slope is spurious; earnings growth dominated.

### Inferences
- **Theoretical duration:** for a ~20x forward P/E asset with high payout, a Gordon-style duration implies roughly −20% to −25% per +100bp rise in the discount rate (holding growth and ERP fixed).
- **Empirical duration was smaller:** about −13% per 100bp in 2022, and a daily beta of −6% to −9% per 100bp. Earnings growth and ERP shifts absorb part of the rate move.
- **Scenario arithmetic using the 2026 YTD beta:**
  - A re-test of the Oct 5 real-yield high (+32bp to 2.95%) implies about −2.7% for NDX.
  - A 2022-style +100bp real-yield shock implies roughly −8.5% (daily beta) to −13% (2022 level regression).
- **What drives the current leg:** with yields falling while NDX falls, the driver is idiosyncratic to tech and AI:
  - Mag 7 Q3 aggregate EPS 14.7% below estimates.
  - SOX −27% from its June peak.
  - NDX −3.46% and SOX −7.2% on Oct 30 alone.
- So lower yields have **not** cushioned tech this time. A further yield fall (for example on growth fears) is not an obvious catalyst for a rebound.

### Gaps
- These are price-only correlations and do not separate out common macro shocks.
- I had no forward-P/E time series for NDX, so I could not run a true multiple-vs-real-yield regression. I used the price level as a proxy.

## Q6. Market concentration and market cap / GDP (Buffett indicator)

### Takeaway
The Buffett indicator is at a **record**:
- Fed Z.1 market value of nonfinancial corporate equities / GDP = **255% in 2026 Q2**.
- My estimate for Oct 30 is **~252%**.
- Comparisons: 163% in 2000 Q1, 121% in 2007 Q3, 219% in 2021 Q4.

On concentration, cap-weighted dominance reached a record on Oct 7, 2026. The S&P equal-weight / cap-weight ratio was at its lowest since the series began in Dec 2006. It then reversed sharply in the selloff.

### Cited Findings (my calculations)
- **Z.1 NCBEILQ027S / GDP:**

| Quarter | Equity MV | GDP | Ratio |
|---|---|---|---|
| 2025 Q2 | $65.33T | $30.63T | 213.3% |
| 2025 Q4 | $71.99T | $31.46T | 228.8% |
| 2026 Q1 | $70.02T | $31.91T | 219.5% |
| **2026 Q2** | **$83.05T** | **$32.56T** | **255.0%**, the series maximum (100th percentile) |

  — [FRED NCBEILQ027S](https://fred.stlouisfed.org/graph/fredgraph.csv?id=NCBEILQ027S); [FRED GDP](https://fred.stlouisfed.org/graph/fredgraph.csv?id=GDP)
- **Oct 30 extrapolation:** the Wilshire 5000 went from 75,293 (Jun 30) to 75,517 (Oct 30), +0.3%. That gives estimated equity MV of ~$83.3T against Q3 GDP of $33.01T, or **≈252%**. The W5000 peaked at 78,043 on Aug 13, 2026. — [Yahoo ^W5000](https://query1.finance.yahoo.com/v8/finance/chart/%5EW5000)
- **Check on the Q2 jump:** the Q2 2026 Z.1 jump (+18.6% q/q) is consistent with the W5000's +15.2% rise in Q2 2026 (65,363 → 75,293). — [Yahoo ^W5000](https://query1.finance.yahoo.com/v8/finance/chart/%5EW5000)
- **Alternative measure:** W5000 index points / GDP ($bn) = 2.29 now, vs 1.47 (Mar 2000) and 1.96 (Dec 2021).
- **Concentration proxy:** ^SPXEW / ^GSPC, normalized to 1.0 at Dec 2006.

| Date | Ratio |
|---|---|
| Oct 2007 | 0.978 |
| End-2015 | 1.134 |
| End-2021 | 1.030 |
| End-2022 | 1.111 |
| End-2023 | 0.998 |
| End-2024 | 0.897 |
| End-2025 | 0.843 |
| **Oct 7, 2026 (series low)** | **0.813** |
| Oct 30, 2026 | 0.867 |

  — [Yahoo ^SPXEW](https://query1.finance.yahoo.com/v8/finance/chart/%5ESPXEW)
- **Recent relative performance:**
  - Oct 6–30, 2026: S&P −3.1%, equal-weight **+2.8%**, NDX −9.1%.
  - 2026 YTD: S&P +10.7%, equal-weight +13.9%.
  - End-2023 to now: S&P +58.9%, equal-weight +38.1%, NDX +68.7%. — [Yahoo](https://query1.finance.yahoo.com/v8/finance/chart/%5ESPXEW)

### Inferences
- Market cap / GDP is about 1.5× the 2000 peak. Part of this is structural: more global revenue, higher margins, more intangible assets. But it confirms the CAPE signal that aggregate valuations are at or near records even though the forward P/E looks average.
- The equal-weight index rose 2.8% during the NDX's 9% decline, which looks like an unwinding of record concentration. If it continues, cap-weighted and tech indices could lag even if the broad market holds up.

### Gaps
- I could not obtain the top-10 S&P 500 weight or Mag 7 index weight from a verified free source. The equal-weight / cap-weight ratio is a proxy.
- The Z.1 Q3 2026 equity value is not yet released. The Oct 30 figure is my extrapolation.
