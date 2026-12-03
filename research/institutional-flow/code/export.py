"""Write the CSV files the dashboard reads (output/dash_*.csv).

Run after fetch.py and analyze.py:  python export.py
"""
import json

import numpy as np
import pandas as pd

from analyze import ats_frame, cftc_frame, dix_frame, load_price, zscore
from config import DATA, OUT, WATCHLIST

CONTRACT_LABEL = {"ES": "S&P 500", "NQ": "Nasdaq-100"}
SIGNAL_LABEL = {
    "am_net_z": "Asset managers' net long (z-score)",
    "lev_net_z": "Hedge funds' net long (z-score)",
    "dealer_net_z": "Dealers' net position (z-score)",
    "am_net_d4": "Asset managers' 4-week change",
    "lev_net_d4": "Hedge funds' 4-week change",
    "dix_ma5": "Dark-pool short ratio, large caps (5-day)",
    "dix_z": "Dark-pool short ratio (z-score)",
    "spy_short_ratio": "SPY dark-pool short ratio",
    "qqq_short_ratio": "QQQ dark-pool short ratio",
}


def verdict(t):
    a = abs(t)
    return "Strong" if a >= 3 else "Weak" if a >= 2 else "None"


def positioning():
    rows = []
    for code, label in CONTRACT_LABEL.items():
        f = cftc_frame(code).loc["2010":]
        px = load_price({"ES": "^GSPC", "NQ": "^NDX"}[code])["close"]
        g = pd.DataFrame({
            "date": f.index.strftime("%Y-%m-%d"), "market": label,
            "asset_mgr_net_pct": f["am_net"].round(2), "asset_mgr_z": f["am_net_z"].round(2),
            "hedge_fund_net_pct": f["lev_net"].round(2), "hedge_fund_z": f["lev_net_z"].round(2),
            "dealer_net_pct": f["dealer_net"].round(2), "dealer_z": f["dealer_net_z"].round(2),
            "index_close": px.reindex(f.index, method="ffill").round(2).values,
        })
        rows.append(g)
    return pd.concat(rows)


def darkpool():
    f = dix_frame()
    spx = load_price("^GSPC")["close"].reindex(f.index).ffill()
    ndx = load_price("^NDX")["close"].reindex(f.index).ffill()
    return pd.DataFrame({
        "date": f.index.strftime("%Y-%m-%d"),
        "short_ratio_5d": f["dix_ma5"].round(2), "short_ratio_z": f["dix_z"].round(2),
        "spy_short_ratio": f["spy_short_ratio"].round(2), "qqq_short_ratio": f["qqq_short_ratio"].round(2),
        "sp500_close": spx.round(2).values, "nasdaq100_close": ndx.round(2).values,
    }).dropna(subset=["short_ratio_5d"])


def ats():
    s = ats_frame()
    out = s.reset_index().melt(id_vars="week", var_name="symbol", value_name="dark_pool_share_pct").dropna()
    out["week"] = out["week"].dt.strftime("%Y-%m-%d")
    out["dark_pool_share_pct"] = out["dark_pool_share_pct"].round(2)
    return out


def backtest():
    res = json.loads((OUT / "backtest.json").read_text())
    rows = []
    for code, label in CONTRACT_LABEL.items():
        r = res[f"cftc_{code}"]
        follows = r["explained_by_past"]
        for key, v in r["predict"].items():
            sig, h = key.split("|")
            a = v["alone"]
            base = sig.replace("_z", "").replace("_d4", "")
            rows.append({
                "test_id": f"{code}-{sig}-{h}", "data": "CFTC futures positioning", "market": label,
                "signal": SIGNAL_LABEL[sig], "horizon": h.replace("w", " wk"),
                "effect_per_sd_pct": round(a["coef"][sig] * 100, 2), "t_stat": a["t"][sig],
                "r2_pct": round(a["r2"] * 100, 2), "n": a["n"], "predictive": verdict(a["t"][sig]),
                "follows_price_t": follows.get(base, {}).get("t", {}).get("past_4w"),
            })
    if "dix" in res:
        follows = res["dix"]["explained_by_past"]
        for key, v in res["dix"]["predict"].items():
            idx, sig, h = key.split("|")
            a = v["alone"]
            rows.append({
                "test_id": f"{idx}-{sig}-{h}", "data": "FINRA dark-pool short volume",
                "market": "S&P 500" if idx == "^GSPC" else "Nasdaq-100",
                "signal": SIGNAL_LABEL[sig], "horizon": h.replace("d", " days"),
                "effect_per_sd_pct": round(a["coef"][sig] * 100, 2), "t_stat": a["t"][sig],
                "r2_pct": round(a["r2"] * 100, 2), "n": a["n"], "predictive": verdict(a["t"][sig]),
                "follows_price_t": follows.get(idx, {}).get("t", {}).get("past_20d"),
            })
    if "ats" in res:
        for key, a in res["ats"]["predict"].items():
            sym, sig, h = key.split("|")
            rows.append({
                "test_id": f"ATS-{sym}-{sig}", "data": "FINRA dark-pool (ATS) volume share",
                "market": "S&P 500" if sym == "SPY" else "Nasdaq-100",
                "signal": f"{sym} dark-pool share of volume" + (" (4-week change)" if "chg" in sig else ""),
                "horizon": "4 wk", "effect_per_sd_pct": round(a["coef"]["x"] * 100, 2), "t_stat": a["t"]["x"],
                "r2_pct": round(a["r2"] * 100, 2), "n": a["n"], "predictive": verdict(a["t"]["x"]),
                "follows_price_t": None,
            })
    return pd.DataFrame(rows)


def watchlist():
    sv = pd.read_csv(DATA / "shortvol.csv", parse_dates=["date"])
    share = ats_frame()
    rows = []
    for sym in WATCHLIST:
        p = load_price(sym)
        c, v = p["close"], p["volume"]
        dv = c * v
        s = sv[sv["symbol"] == sym].set_index("date")
        ratio = (s["short_volume"] / s["total_volume"] * 100)
        r5 = ratio.rolling(5).mean()
        rz = zscore(r5, 252)
        rows.append({
            "symbol": sym, "close": round(c.iloc[-1], 2),
            "chg_1w_pct": round((c.iloc[-1] / c.iloc[-6] - 1) * 100, 2),
            "chg_1m_pct": round((c.iloc[-1] / c.iloc[-22] - 1) * 100, 2),
            "from_52w_high_pct": round((c.iloc[-1] / c.iloc[-252:].max() - 1) * 100, 2),
            "dollar_volume_vs_50d": round(dv.iloc[-5:].mean() / dv.iloc[-55:-5].mean(), 2),
            "short_ratio_5d": round(r5.iloc[-1], 1) if len(r5.dropna()) else np.nan,
            "short_ratio_z": round(rz.iloc[-1], 2) if len(rz.dropna()) else np.nan,
            "dark_pool_share_pct": round(share[sym].dropna().iloc[-1], 1) if sym in share else np.nan,
            "dark_pool_share_avg_pct": round(share[sym].mean(), 1) if sym in share else np.nan,
            "as_of": c.index[-1].strftime("%Y-%m-%d"),
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    for name, fn in {"positioning": positioning, "darkpool": darkpool, "ats": ats,
                     "backtest": backtest, "watchlist": watchlist}.items():
        df = fn()
        df.to_csv(OUT / f"dash_{name}.csv", index=False)
        print(f"dash_{name}.csv: {len(df)} rows, {(OUT / f'dash_{name}.csv').stat().st_size // 1024} KB")
