# Institutional flow tracker

Tracks what institutional investors are doing with free public data, and tests whether it leads the stock market.

| Source | What it measures | Lag |
|---|---|---|
| CFTC Traders in Financial Futures (E-mini S&P 500, Nasdaq-100) | Net futures positions of asset managers, hedge funds (leveraged funds), dealers | Tuesday data, released Friday |
| FINRA Reg SHO daily short volume | Short-sale share of off-exchange (dark pool / internalizer) volume | Same evening |
| FINRA OTC Transparency weekly ATS data | Dark-pool share of each stock's trading | 2-4 weeks |
| Yahoo Finance | Daily prices and volume | Same day |

## Run

    pip install -r requirements.txt
    ./refresh.sh            # fetch.py all -> analyze.py -> export.py

- `fetch.py` downloads incrementally into `data/` (the first short-volume run takes ~15 min).
- `analyze.py` runs the leading-indicator backtest -> `output/backtest.json`, `output/signals_*.csv`.
- `export.py` writes the dashboard files `output/dash_*.csv`.

## Method
Signals are aligned to the date they became public (CFTC: next close after the Friday release; FINRA short volume: next close; ATS: 4 weeks after the week). Forward returns overlap, so t-stats use Newey-West errors; each test is repeated with prior 13-week momentum as a control, and in two sub-periods.
