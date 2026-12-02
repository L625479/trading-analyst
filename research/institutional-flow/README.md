# Institutional flow tracker (imported research)

Does what big institutions do in index futures and dark pools lead the US stock market? This folder is the user's local tool `institutional-flow-tracker`, imported so the scheduled report can use it. The daily readings come from `scripts/flow.py`; this folder holds the method, the backtest, and the original code.

## Key points for the analyst (read this first)

1. **Context, not timing.** 58 signal × horizon tests; 5 had |t| ≥ 2 (Newey-West), none had |t| ≥ 3. With 58 tests, a few |t| > 2 results are expected by chance.
2. **Asset managers follow price.** The prior 4-week index return explains their 4-week change in net futures position with t = +10.2 (ES) and +9.6 (NQ). Hedge funds (leveraged money) lean the other way (t = −8.9, ES). Positioning is mostly a result of the trend, not a cause.
3. **The few weak signals** (|t| ≥ 2):

   | Signal | Market | Horizon | Effect per 1 s.d. | t | Caveat |
   |---|---|---|---|---|---|
   | Dealers' net position z | Nasdaq-100 | 1 / 4 / 13 wk | +0.19 / +0.53 / +1.53% | 2.16 / 2.19 / 2.85 | Survives a momentum control (t 2.86 at 13 wk) but fades in 2016–2026 (t 1.37) |
   | QQQ dark-pool short ratio | Nasdaq-100 | 60 days | −1.58% | −2.24 | −1.99 with momentum control |
   | SPY dark-pool share of volume | S&P 500 | 4 wk | −0.69% | −2.44 | Only 158 weeks of data |

4. **Extremes are not reliable contrarian signals.** ES asset managers' z < −2 (14 non-overlapping events since 2006): next 13 weeks +1.8% on average, 57% up, versus +2.7% / 72% for all weeks. NQ asset managers' z < −2 (15 events): +6.1%, 87% up, versus +4.4% / 74%; better, but a small sample. Full event lists: `output/backtest.json` → `cftc_*` → `extremes`.
5. **The short ratio is high by construction.** FINRA short volume counts market makers' short sales that fill customer buys, so 40–55% is normal. Read changes and z-scores, not the level.

## Data and timing

| Source | What it measures | Published | Host |
|---|---|---|---|
| CFTC Traders in Financial Futures (E-mini S&P 500 `13874A`, Nasdaq-100 `209742`) | Net futures positions of asset managers, leveraged funds, dealers, as % of open interest | Tuesday positions, released Friday 3:30pm ET | publicreporting.cftc.gov |
| FINRA Reg SHO daily short volume (CNMS file) | Short share of off-exchange (TRF) volume per symbol | Same evening | cdn.finra.org |
| FINRA OTC Transparency weekly ATS data | Dark-pool dollar volume per symbol | 2–4 weeks late | api.finra.org |
| Yahoo Finance | Prices and volume (denominator of the dark-pool share; weights of the short-ratio index) | Same day | query1/query2.finance.yahoo.com |

All free, no API key. Signals are aligned to the date they became public (CFTC: first close after the Friday release; FINRA short volume: next close; ATS: 4 weeks after the week). Forward returns overlap, so t-stats use Newey-West errors; each test is repeated with prior 13-week momentum as a control and in two sub-periods (2006–2015, 2016–2026).

## Formulas (identical in `code/analyze.py` and `scripts/flow.py`)

- Net position % = (long − short) ÷ open interest × 100, per trader group. z = (x − 52-week mean) ÷ 52-week s.d. (min 26 weeks). 4-week change = x − x four reports ago.
- Dark-pool short ratio (DIX-style) = Σ(short volume × close) ÷ Σ(off-exchange volume × close) over the 50 large caps in `code/config.py` (`DIX_UNIVERSE`, today's list, so history has survivorship bias), 5-day average, z over 252 days.
- Per-symbol short ratio = short ÷ off-exchange volume, 5-day average, z over 252 days.
- Dark-pool share = weekly ATS dollar volume ÷ weekly Yahoo dollar volume (close × volume) × 100. Dollar volume, not shares, because Yahoo split-adjusts shares and FINRA does not.

`scripts/flow.py` was checked against the local tool's own output on 2026-12-02: every CFTC, short-ratio and dark-pool-share number matched (e.g. ES asset managers 42.09% / z −1.41, dark-pool short ratio 42.32 / z −0.03, NVDA dark-pool share 13.6% vs average 8.9%).

## Files

| Path | What |
|---|---|
| `code/` | The local tool's code, unchanged: `fetch.py` (download), `analyze.py` (backtest), `export.py` (dashboard CSVs), `config.py`, `refresh.sh`. Running it writes `code/data/` and `code/output/` (git-ignored; the price history alone is ~25 MB). |
| `output/backtest.json` | Full backtest results (regressions, quintiles, sub-periods, extreme events) as of 2026-12-01 |
| `output/dash_backtest.csv` | One row per test: effect per s.d., t, R², verdict |
| `../../scripts/flow.py` | Today's readings for the report (incremental fetch, cache fallback, stale flags) |
| `../../data/cache/flow/` | Cache the report run reads and updates: CFTC history since 2006, the last 400 trading days of FINRA short volume (gzip), ATS weekly, weekly dollar volume |
| `../../knowledge/core/institutional-flow.md` | Draft rule on how the report may use these readings (status: draft until the user activates it) |

## Source and re-sync

- **Source of truth:** the user's Mac, `~/Desktop/institutional-flow-tracker/inst_tracker/` (iCloud-synced Desktop). Imported 2026-12-02 from files dated 2026-10-31 (code) and 2026-12-01 (data).
- **This copy does not update itself.** Cloud runs only see what is in GitHub. After changing the local tool, ask Claude in this project to "re-sync institutional-flow-tracker". The steps:
  1. Copy `inst_tracker/{config,fetch,analyze,export}.py`, `README.md`, `refresh.sh`, `requirements.txt` into `code/` (unchanged).
  2. Copy `output/backtest.json` and `output/dash_backtest.csv` into `output/` if the backtest was rerun.
  3. If the formulas changed, port them into `scripts/flow.py` (functions `cftc_frame`, `dix_frame`, `short_ratio`, `ats_share`) and recheck against the local `output/dash_watchlist.csv` and `signals_*.csv`.
  4. If `CFTC_CONTRACTS` or `DIX_UNIVERSE` changed, nothing else to do: `scripts/flow.py` reads them from `code/config.py`.
  5. Update the "Key points" above and the draft rule if the backtest's conclusions moved.
- Not imported: `data/prices/` (~25 MB of Yahoo history; the report fetches what it needs), the full 2019– short-volume file (3.9 MB; the cache keeps the last 400 trading days, enough for the 1-year z-scores), and `reports/` + `research_notes/` (a separate "AI tech dip buying" study dated 2026-10-31, offered to the user as a separate import).
