"""把原始資料算成分類規則需要的指標，輸出一個扁平 dict（可 JSON 化）。"""
from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from . import data_market as M
from . import data_sec as S
from . import industry as IND

CACHE = Path(__file__).resolve().parent / ".cache"
TAX = 0.21


def _f(x):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def _clean(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, (bool, str, list, dict)) or v is None:
            out[k] = v
        elif isinstance(v, (np.bool_,)):
            out[k] = bool(v)
        else:
            fv = _f(v)
            if fv is None and v is not None and isinstance(v, float) and math.isinf(v):
                out[k] = 1e9 if v > 0 else -1e9
            else:
                out[k] = fv
    return out


# ---------------------------------------------------------------- GDP
def gdp_growth() -> dict[int, float]:
    p = CACHE / "fred_gdpa.csv"
    if not p.exists():
        txt = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=GDPA", timeout=60).text
        p.write_text(txt)
    df = pd.read_csv(p)
    df.columns = ["date", "gdp"]
    df["year"] = pd.to_datetime(df["date"]).dt.year
    s = df.set_index("year")["gdp"].astype(float)
    return s.pct_change().dropna().to_dict()


def _cal_year(ts: pd.Timestamp) -> int:
    return ts.year if ts.month > 3 else ts.year - 1


# ---------------------------------------------------------------- fundamentals
def _frame(facts: dict) -> pd.DataFrame:
    ends = facts.get("fy_ends", [])
    if not ends:
        return pd.DataFrame()
    df = pd.DataFrame({k: pd.Series({e: v.get(e) for e in ends}, dtype=float) for k, v in facts["series"].items()})
    df.index = pd.to_datetime(df.index)
    df = df.sort_index()
    df = df[df["revenue"].notna() | df["op_income"].notna()]
    # 同一年度有兩個期末日（52/53 週或過渡期）時保留較晚者
    df = df[~(df.index.to_series().diff().dt.days.fillna(999) < 300)]
    return df.tail(11)


def fundamentals(df: pd.DataFrame, sic: int | None, mcap: float | None) -> dict:
    # 年數以「有營收或營業利益或淨利」的年度計，未有營收的早期公司也算（v0.3 修正）
    m: dict = {"fin_years": int((df["revenue"].notna() | df["op_income"].notna() | df["net_income"].notna()).sum()) if not df.empty else 0}
    if df.empty or m["fin_years"] < 2:
        return m
    rev = df["revenue"]
    gp = df["gross_profit"].fillna(rev - df["cogs"])
    gm = gp / rev
    op = df["op_income"].fillna(df["pretax"] + df["interest"].fillna(0))
    dna = df["dna"]
    ebitda = op + dna.fillna(0)
    ltd = np.fmax(df["ltd"].fillna(0), df["ltd_noncurrent"].fillna(0) + df["ltd_current"].fillna(0))
    debt = ltd + df["st_borrow"].fillna(0) + df["op_lease"].fillna(0)
    cash_all = df["cash"].fillna(0) + df["st_inv"].fillna(0)
    last = df.index[-1]
    L = lambda s: _f(s.iloc[-1]) if len(s) else None  # noqa: E731

    m["fy_end"] = last.date().isoformat()
    m["revenue"] = L(rev)
    m["op_income"] = L(op)
    m["net_income"] = L(df["net_income"])

    # 成長
    def cagr(n):
        r = rev.dropna()
        if len(r) <= n or r.iloc[-1] <= 0 or r.iloc[-1 - n] <= 0:
            return None
        return (r.iloc[-1] / r.iloc[-1 - n]) ** (1 / n) - 1
    m["rev_cagr3"], m["rev_cagr5"] = cagr(3), cagr(5)
    yoy = rev.pct_change().dropna().tail(10)
    m["rev_down_yrs"] = int((yoy < 0).sum())
    m["rev_yoy_sd"] = _f(yoy.std()) if len(yoy) >= 4 else None

    # 獲利回撤（加回非現金減損，避免一次性減損被當成景氣循環）
    imp = pd.concat([df["impairment"].fillna(0), df["imp_goodwill"].fillna(0) + df["imp_intangible"].fillna(0),
                     df["imp_other"].fillna(0)], axis=1).max(axis=1)
    op_adj = op + imp
    o = op_adj.dropna().tail(10)
    if len(o) >= 4 and (o > 0).any():
        peak, dd = -np.inf, 0.0
        for x in o:
            peak = max(peak, x)
            if peak > 0:
                dd = max(dd, (peak - x) / peak)
        m["ebit_dd"] = dd
    elif len(o) >= 4:
        m["ebit_dd"] = 2.0  # 從未獲利
    # EBITA 回撤：再加回併購無形資產攤銷（v0.3）
    oa = (op_adj + df["amortization"].fillna(0)).dropna().tail(10)
    if len(oa) >= 4 and (oa > 0).any():
        peak, dd = -np.inf, 0.0
        for x in oa:
            peak = max(peak, x)
            if peak > 0:
                dd = max(dd, (peak - x) / peak)
        m["ebita_dd"] = dd
    elif len(oa) >= 4:
        m["ebita_dd"] = 2.0
    m["gm_sd"] = _f(gm.dropna().tail(10).std() * 100) if gm.notna().sum() >= 4 else None
    m["gm_sd5"] = _f(gm.dropna().tail(5).std() * 100) if gm.notna().sum() >= 4 else None
    m["gm_5y"] = _f(gm.dropna().tail(5).mean()) if gm.notna().any() else None

    # 營收對 GDP 的 beta
    g = gdp_growth()
    pts = [(g.get(_cal_year(ts)), v) for ts, v in rev.pct_change().dropna().tail(10).items()]
    pts = [(a, b) for a, b in pts if a is not None]
    if len(pts) >= 6:
        x, y = np.array(pts).T
        m["rev_gdp_beta"] = float(np.polyfit(x, y, 1)[0])
    decl = [-v for ts, v in rev.pct_change().dropna().items() if _cal_year(ts) in (2009, 2020)]
    m["rev_decl_2009_2020"] = max(decl) if decl else None

    # ROIC 與定價權
    ic = df["equity"] + debt - cash_all
    nopat = op * (1 - TAX)
    roic = pd.Series(np.where(ic > 0, nopat / ic, np.where(op > 0, 1.0, -1.0)), index=df.index)
    roic[op.isna() | df["equity"].isna()] = np.nan
    r5 = roic.dropna().tail(5)
    m["roic_5y"] = _f(r5.mean()) if len(r5) >= 3 else None
    m["roic_years_above_10"] = int((r5 > 0.10).sum()) if len(r5) >= 3 else None
    ic_x = ic - df["goodwill"].fillna(0) - df["intangibles"].fillna(0)
    roic_x = pd.Series(np.where(ic_x > 0, nopat / ic_x, np.where(op > 0, 1.0, -1.0)), index=df.index)
    roic_x[op.isna() | df["equity"].isna()] = np.nan
    rx5 = roic_x.dropna().tail(5)
    m["roic_5y_xgw"] = _f(rx5.mean()) if len(rx5) >= 3 else None
    m["roic_years_above_10_xgw"] = int((rx5 > 0.10).sum()) if len(rx5) >= 3 else None
    m["roe_5y"] = _f((df["net_income"] / df["equity"]).dropna().tail(5).mean())

    # 成本結構
    m["ppe_a"] = _f((df["ppe"] / df["assets"]).dropna().iloc[-1]) if (df["ppe"] / df["assets"]).notna().any() else None
    cs = (df["capex"] / rev).dropna().tail(5)
    m["capex_s"] = _f(cs.mean()) if len(cs) >= 2 else None
    dols = []
    for i in range(1, len(df)):
        r0, r1, o0, o1 = rev.iloc[i - 1], rev.iloc[i], op.iloc[i - 1], op.iloc[i]
        if any(pd.isna(v) for v in (r0, r1, o0, o1)) or r0 <= 0 or o0 <= 0:
            continue
        dr = r1 / r0 - 1
        if abs(dr) > 0.03:
            dols.append((o1 / o0 - 1) / dr)
    m["dol"] = _f(np.median(dols[-5:])) if len(dols) >= 2 else None

    # 能見度
    m["rpo_ratio"] = _f(df["rpo"].iloc[-1] / rev.iloc[-1]) if pd.notna(df["rpo"].iloc[-1]) and rev.iloc[-1] else None

    # 生命週期
    for k in ("ocf", "icf", "fin_cf"):
        m[k] = L(df[k])
    m["fcf"] = _f(df["ocf"].iloc[-1] - (df["capex"].iloc[-1] if pd.notna(df["capex"].iloc[-1]) else 0)) if pd.notna(df["ocf"].iloc[-1]) else None
    prof = (op > 0).astype(int).tolist()
    m["ever_2y_profitable"] = any(prof[i] and prof[i + 1] for i in range(len(prof) - 1))
    last3 = df.tail(3)
    bad = 0
    for ts in last3.index:
        i = df.index.get_loc(ts)
        loss = pd.notna(op.iloc[i]) and op.iloc[i] < 0
        decline = i > 0 and pd.notna(rev.iloc[i]) and pd.notna(rev.iloc[i - 1]) and rev.iloc[i] < rev.iloc[i - 1]
        bad += int(loss or decline)
    m["loss_or_decline_yrs_3y"] = bad
    om = (op / rev).dropna()
    m["op_margin"] = _f(om.iloc[-1]) if len(om) else None
    m["op_margin_improving"] = bool(len(om) >= 2 and om.iloc[-1] > om.iloc[-2])
    m["op_margin_trend"] = _f(np.polyfit(range(len(om.tail(4))), om.tail(4).values, 1)[0]) if len(om) >= 3 else None

    # 資本結構
    nd = L(debt - cash_all)
    eb = L(ebitda)
    m["total_debt"], m["cash_all"], m["net_debt"], m["ebitda"] = L(debt), L(cash_all), nd, eb
    if nd is not None and eb is not None:
        m["nd_ebitda"] = nd / eb if eb > 0 else (1e9 if nd > 0 else -1e9)
    it = L(df["interest"])
    opl = L(op)
    if opl is not None:
        m["icr"] = opl / it if it and it > 0 else 1e9
    ta, tl = L(df["assets"]), L(df["liabilities"]) or ((L(df["assets"]) or 0) - (L(df["equity"]) or 0)) or None
    wc = (L(df["assets_current"]) or 0) - (L(df["liabilities_current"]) or 0)
    re_ = L(df["retained"]) or 0
    if ta and tl and opl is not None and m["revenue"]:
        m["is_mfg"] = bool(sic and 2000 <= sic <= 3999)
        if m["is_mfg"] and mcap:
            m["altman"] = 1.2 * wc / ta + 1.4 * re_ / ta + 3.3 * opl / ta + 0.6 * mcap / tl + 1.0 * m["revenue"] / ta
        else:
            m["altman"] = 6.56 * wc / ta + 3.26 * re_ / ta + 6.72 * opl / ta + 1.05 * (L(df["equity"]) or 0) / tl

    # 股東回饋
    dv = df["dividends"].fillna(0)
    m["dividends"] = L(dv)
    m["div_yield"] = (m["dividends"] / mcap) if mcap and m["dividends"] is not None else None
    m["payout_ratio"] = (m["dividends"] / m["net_income"]) if m["net_income"] and m["net_income"] > 0 else None
    cy = 0
    for v in reversed(dv.tolist()):
        if v > 0:
            cy += 1
        else:
            break
    m["consec_div_years"] = cy
    sh = _split_adjust(df["shares_diluted"].dropna())
    m["shares_cagr3"] = _f((sh.iloc[-1] / sh.iloc[-4]) ** (1 / 3) - 1) if len(sh) >= 4 and sh.iloc[-4] > 0 else None
    sbc = L(df["sbc"])
    m["sbc_rev"] = sbc / m["revenue"] if sbc and m["revenue"] else None

    # 估值與品質
    if mcap:
        ev = mcap + (nd or 0)
        m["ev"] = ev
        m["ep"] = m["net_income"] / mcap if m["net_income"] is not None else None
        m["fcf_yield"] = m["fcf"] / mcap if m["fcf"] is not None else None
        m["ev_ebit"] = ev / opl if opl and opl > 0 else None
        m["ps"] = mcap / m["revenue"] if m["revenue"] else None
    if ta:
        m["gp_a"] = L(gp) / ta if L(gp) is not None else None
    if len(df) >= 2 and pd.notna(df["assets"].iloc[-2]) and m["net_income"] is not None and m["ocf"] is not None:
        avg_ta = (df["assets"].iloc[-1] + df["assets"].iloc[-2]) / 2
        m["accruals"] = (m["net_income"] - m["ocf"]) / avg_ta if avg_ta else None
    m["beneish_m"] = _beneish(df, rev, gp, dna)
    return m


def _split_adjust(sh: pd.Series) -> pd.Series:
    """XBRL 舊年度股數不一定回溯調整分割；相鄰年度比值超出 0.4–2.5 倍時視為分割，往前調整。"""
    sh = sh.astype(float).copy()
    for i in range(len(sh) - 1, 0, -1):
        if sh.iloc[i - 1] > 0:
            r = sh.iloc[i] / sh.iloc[i - 1]
            if r > 2.5 or r < 0.4:
                sh.iloc[:i] = sh.iloc[:i] * r
    return sh


def _beneish(df, rev, gp, dna):
    if len(df) < 2:
        return None
    t, p = -1, -2
    g = lambda c, i: df[c].iloc[i] if c in df and pd.notna(df[c].iloc[i]) else None  # noqa: E731
    S1, S0 = rev.iloc[t], rev.iloc[p]
    if not (pd.notna(S1) and pd.notna(S0) and S1 > 0 and S0 > 0):
        return None
    missing = 0

    def ratio(a, b):
        nonlocal missing
        if a is None or b is None or b == 0 or (isinstance(a, float) and math.isnan(a)):
            missing += 1
            return 1.0
        return a / b

    rec1, rec0 = g("receivables", t), g("receivables", p)
    dsri = ratio((rec1 / S1) if rec1 else None, (rec0 / S0) if rec0 else None)
    gm1 = gp.iloc[t] / S1 if pd.notna(gp.iloc[t]) else None
    gm0 = gp.iloc[p] / S0 if pd.notna(gp.iloc[p]) else None
    gmi = ratio(gm0, gm1)
    def aq(i):
        ta = g("assets", i)
        if not ta:
            return None
        return 1 - ((g("assets_current", i) or 0) + (g("ppe", i) or 0) + (g("st_inv", i) or 0)) / ta
    aqi = ratio(aq(t), aq(p))
    sgi = S1 / S0
    def dep(i):
        d, pp = (dna.iloc[i] if pd.notna(dna.iloc[i]) else None), g("ppe", i)
        return d / (d + pp) if d and pp else None
    depi = ratio(dep(p), dep(t))
    sga1, sga0 = g("sga", t), g("sga", p)
    sgai = ratio((sga1 / S1) if sga1 else None, (sga0 / S0) if sga0 else None)
    def lev(i):
        ta = g("assets", i)
        return ((g("liabilities_current", i) or 0) + (g("ltd", i) or g("ltd_noncurrent", i) or 0)) / ta if ta else None
    lvgi = ratio(lev(t), lev(p))
    ni, ocf, ta = g("net_income", t), g("ocf", t), g("assets", t)
    tata = (ni - ocf) / ta if ni is not None and ocf is not None and ta else 0.0
    if missing >= 3:
        return None
    return (-4.84 + 0.920 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi
            - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi)


# ---------------------------------------------------------------- market
def market(ticker: str, px: pd.DataFrame, macro: pd.DataFrame, earnings_dates: list[str]) -> dict:
    m: dict = {}
    if px.empty or len(px) < 60:
        return m
    c, v = px["Close"], px["Volume"]
    m["price"] = _f(c.iloc[-1])
    m["adv_usd_60d"] = _f((c * v).tail(60).median())
    r = c.pct_change().dropna()
    m["vol_252"] = _f(r.tail(252).std() * math.sqrt(252))
    if len(c) >= 253:
        m["mom_12_1"] = _f(c.iloc[-22] / c.iloc[-253] - 1)
    # 財報日報酬占比
    r2 = r.tail(504) ** 2
    if earnings_dates and r2.sum() > 0:
        idx = r2.index
        hit = set()
        for d in earnings_dates:
            pos = idx.searchsorted(pd.Timestamp(d))
            for k in (pos - 1, pos, pos + 1):
                if 0 <= k < len(idx):
                    hit.add(idx[k])
        m["ea_share"] = _f(r2[r2.index.isin(hit)].sum() / r2.sum())
        m["ea_days"] = len(hit)
    # 週報酬 beta 與外部驅動
    w = c.resample("W-FRI").last().pct_change()
    mw = macro.copy()
    if "UST10Y" in mw:
        mw["UST10Y"] = mw["UST10Y"].diff()
    for col in mw.columns:
        if col != "UST10Y":
            mw[col] = mw[col].pct_change()
    j = pd.concat([w.rename("s"), mw], axis=1).dropna(subset=["s", "SPY"]).tail(104)
    if len(j) >= 52:
        cov = np.cov(j["s"], j["SPY"])
        m["beta_104w"] = _f(cov[0, 1] / cov[1, 1])
        m["r2_spx"] = _f(np.corrcoef(j["s"], j["SPY"])[0, 1] ** 2)
        corrs = {}
        for col in ("UST10Y", "DXY", "WTI", "SOX", "BTC"):
            if col in j:
                jj = j[["s", col]].dropna()
                if len(jj) >= 52:
                    corrs[col] = _f(jj["s"].corr(jj[col]))
        m["ext_corr"] = corrs
        m["corr_spx"] = _f(math.sqrt(m["r2_spx"]))
    return m


# ---------------------------------------------------------------- 組合
def build(ticker: str, as_of: str | None = None, refresh: bool = False, macro: pd.DataFrame | None = None) -> dict:
    as_of = as_of or date.today().isoformat()
    inf = M.info(ticker, refresh)
    mcap = _f(inf.get("marketCap"))
    m: dict = {"ticker": ticker, "as_of": as_of, "quote_type": inf.get("quoteType"), "name": inf.get("longName") or inf.get("shortName"),
               "industry": inf.get("industry"), "sector": inf.get("sector"), "mcap": mcap,
               "inst_own": _f(inf.get("heldPercentInstitutions")), "insider_own": _f(inf.get("heldPercentInsiders")),
               "short_float": _f(inf.get("shortPercentOfFloat")), "days_to_cover": _f(inf.get("shortRatio")),
               "analysts": inf.get("numberOfAnalystOpinions"),
               "float_ratio": (_f(inf.get("floatShares")) / _f(inf.get("sharesOutstanding")))
               if _f(inf.get("floatShares")) and _f(inf.get("sharesOutstanding")) else None,
               "exchange": inf.get("exchange")}
    cik = S.ticker_to_cik(ticker)
    m["cik"] = cik
    ev = {}
    if cik:
        sub = S.submissions(cik, refresh)
        m["sic"] = int(sub["sic"]) if sub.get("sic") else None
        m["sic_desc"] = sub.get("sicDescription")
        ev = S.filing_events(cik, as_of)
        m.update({k: v for k, v in ev.items() if k != "earnings_dates"})
        m["n_earnings_8k"] = len(ev.get("earnings_dates", []))
    if cik and m.get("quote_type") == "EQUITY":
        facts = S.annual_facts(cik, as_of, refresh)
        m["taxonomy"] = facts.get("taxonomy")
        m.update(fundamentals(_frame(facts), m.get("sic"), mcap))
        if ev.get("files_10k"):
            t = S.tenk_signals(cik, as_of, refresh)
            m.update({f"tx_{k}": v for k, v in t.items()})
            if t.get("backlog_usd") and m.get("revenue"):
                m["backlog_ratio"] = t["backlog_usd"] / m["revenue"]
    px = M.history(ticker, refresh=refresh)
    macro = macro if macro is not None else M.macro_weekly(refresh)
    m.update(market(ticker, px, macro, ev.get("earnings_dates", [])))
    yfd = _f(inf.get("trailingAnnualDividendYield"))
    m["yf_div_yield"] = yfd
    if yfd and not m.get("div_yield"):
        m["div_yield"] = yfd
        m["div_from_yf"] = True
    m["cycle_prior"] = IND.cycle_prior(m["industry"])
    m["tier_prior"] = IND.tier_prior(m["industry"])
    m["commodity"] = IND.is_commodity(m["industry"])
    m["utility"] = IND.is_utility(m["industry"])
    return _clean(m)
