"""Shared settings for the institutional-flow tracker."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"
OUT = ROOT / "output"

# CFTC Traders in Financial Futures (futures only), Socrata dataset id
CFTC_DATASET = "gpe5-46if"
CFTC_CONTRACTS = {
    "ES": "13874A",   # E-mini S&P 500, history from 2006
    "NQ": "209742",   # E-mini Nasdaq-100, history from 2006
}

# Index / ETF / single names shown on the dashboard
WATCHLIST = [
    "SPY", "QQQ", "RSP", "SMH", "SOXX", "SOXL",
    "NVDA", "TSM", "MSFT", "GOOGL", "AVGO", "META", "ORCL", "AMZN", "AAPL", "AMD", "INTC",
]
INDEXES = ["^GSPC", "^NDX", "^SOX", "^VIX"]

# Large caps used for the dark-pool short-volume index (a DIX-style proxy).
# This is today's list, so the history carries survivorship bias.
DIX_UNIVERSE = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "GOOG", "META", "AVGO", "TSLA", "BRK.B",
    "JPM", "LLY", "V", "XOM", "UNH", "MA", "COST", "WMT", "HD", "PG",
    "JNJ", "ORCL", "NFLX", "BAC", "ABBV", "CRM", "KO", "CVX", "MRK", "AMD",
    "PEP", "ADBE", "TMO", "CSCO", "ACN", "MCD", "LIN", "ABT", "WFC", "DIS",
    "INTU", "QCOM", "TXN", "CAT", "IBM", "GE", "AMGN", "VZ", "PFE", "INTC",
]

SHORTVOL_START = "2019-01-02"   # FINRA consolidated (CNMS) files exist from Aug 2018
ATS_WEEKS = 160                 # FINRA ATS weekly history to pull

UA = {"User-Agent": "Mozilla/5.0 (inst-tracker research script)"}
