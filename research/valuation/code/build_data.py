"""Download free data and build the monthly panel used by the valuation study.

Sources (all free, all reachable from the project's cloud environment):
  - Shiller monthly data (price, dividend, earnings, CPI, GS10) via the
    datasets/s-and-p-500 GitHub mirror (updated monthly).
  - Federal Reserve Z.1 Financial Accounts: nonfinancial corporate equities
    market value (LM103164105.Q) and GDP (FU086902005.Q).
  - Federal Reserve H.15: 3-month T-bill (1934-), 10y Treasury (1953-),
    10y TIPS (2003-).
  - Yahoo ^GSPC daily closes (1927-) for month-end prices.

Output: research/valuation/data/panel_monthly.csv (one row per month).

Usage:  python build_data.py [--raw DIR]   (DIR caches the downloads)
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
UA = {"User-Agent": "Mozilla/5.0 (research script)"}

SHILLER_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500/main/data/data.csv"
Z1_URL = "https://www.federalreserve.gov/releases/z1/current/z1_csv_files.zip"
H15_URL = "https://www.federalreserve.gov/datadownload/Output.aspx?rel=H15&filetype=zip"
H15_SERIES = {
    "RIFSGFSM03_N.M": "tbill3m",   # 3-month T-bill, secondary market, monthly avg
    "RIFLGFCY10_N.M": "gs10_h15",  # 10y constant maturity, monthly avg
    "RIFLGFCY10_XII_N.M": "tips10",  # 10y TIPS constant maturity
}


def fetch(url: str, path: Path) -> bytes:
    if path.exists():
        return path.read_bytes()
    r = requests.get(url, headers=UA, timeout=120)
    r.raise_for_status()
    path.write_bytes(r.content)
    return r.content


def load_shiller(raw: Path) -> pd.DataFrame:
    b = fetch(SHILLER_URL, raw / "shiller.csv")
    d = pd.read_csv(io.BytesIO(b), parse_dates=["Date"])
    d = d.rename(columns={"Date": "date", "SP500": "p_avg", "Dividend": "div",
                          "Earnings": "eps", "Consumer Price Index": "cpi",
                          "Long Interest Rate": "gs10_shiller", "PE10": "cape_shiller"})
    d["date"] = d["date"].dt.to_period("M")
    return d.set_index("date")[["p_avg", "div", "eps", "cpi", "gs10_shiller", "cape_shiller"]]


def load_z1(raw: Path) -> pd.DataFrame:
    b = fetch(Z1_URL, raw / "z1.zip")
    z = zipfile.ZipFile(io.BytesIO(b))

    def series(fname: str, col: str) -> pd.Series:
        d = pd.read_csv(z.open(f"csv/{fname}"))
        s = pd.to_numeric(d[col].replace("ND", np.nan), errors="coerce")
        s.index = d["date"]
        return s

    mv = series("S11_1_b.csv", "LM103164105.Q")      # $mn, end of quarter
    gdp = series("S1_1_i_q.csv", "FU086902005.Q")     # $mn, quarterly NSA flow
    df = pd.DataFrame({"nfc_equity_mv": mv, "gdp_q": gdp})
    # Early years (1945-1951) are annual entries labelled Q4; keep quarterly part only.
    df = df[df.index.str.match(r"^\d{4}:Q[1-4]$")]
    df.index = pd.PeriodIndex([q.replace(":", "") for q in df.index], freq="Q")
    df = df.loc["1952Q1":]
    df["gdp_ttm"] = df["gdp_q"].rolling(4).sum()
    df["buffett"] = df["nfc_equity_mv"] / df["gdp_ttm"]
    return df


def load_h15(raw: Path) -> pd.DataFrame:
    b = fetch(H15_URL, raw / "h15.zip")
    z = zipfile.ZipFile(io.BytesIO(b))
    xml = z.read("H15_data.xml").decode("utf-8")
    out = {}
    for code, name in H15_SERIES.items():
        m = re.search(r'SERIES_NAME="%s".*?</kf:Series>' % re.escape(code), xml, re.S)  # noqa: E501
        if not m:
            continue
        obs = re.findall(r'OBS_VALUE="([^"]+)"[^>]*?TIME_PERIOD="([^"]+)"', m.group(0))
        s = pd.Series({pd.Period(t[:7], "M"): float(v) for v, t in obs if v not in ("NA", "ND")})
        out[name] = s
    return pd.DataFrame(out)


def load_gspc(raw: Path) -> pd.Series:
    path = raw / "gspc_daily.csv"
    if not path.exists():
        import yfinance as yf
        d = yf.download("^GSPC", start="1927-01-01", interval="1d", progress=False, auto_adjust=False)
        d.to_csv(path)
    d = pd.read_csv(path, header=[0, 1], index_col=0, parse_dates=True)
    close = d[("Close", "^GSPC")].astype(float)
    m = close.groupby(close.index.to_period("M")).last()
    return m.rename("p_close")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(HERE.parent / ".raw"))
    a = ap.parse_args()
    raw = Path(a.raw)
    raw.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)

    sh = load_shiller(raw)
    h15 = load_h15(raw)
    px = load_gspc(raw)
    z1 = load_z1(raw)

    panel = sh.join(px, how="left").join(h15, how="left")
    # Z.1 quarterly -> month of quarter end
    zq = z1[["nfc_equity_mv", "gdp_ttm", "buffett"]].copy()
    zq.index = zq.index.asfreq("M", how="end")
    panel = panel.join(zq, how="left")
    panel.index.name = "month"
    panel.to_csv(DATA / "panel_monthly.csv")
    z1.to_csv(DATA / "z1_quarterly.csv")
    print(f"panel {panel.index[0]}..{panel.index[-1]} rows={len(panel)}")
    print(panel.tail(4).T)


if __name__ == "__main__":
    sys.exit(main())
