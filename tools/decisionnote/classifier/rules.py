"""16 個向度的判定規則與 5 道閘門。輸入：metrics.build() 的 dict 與門檻 P；輸出：標籤、信心、理由。

純函式、不做 I/O，校準時可以用不同門檻反覆呼叫。
"""
from __future__ import annotations

import re

OTC = {"PNK", "OQB", "OQX", "OTC", "OEM", "OBB"}
LEV_RX = re.compile(r"\b(2x|3x|-1x|-2x|-3x|ultra|ultrapro|bull|bear|leveraged|inverse|daily)\b", re.I)


def _g(m, k):
    v = m.get(k)
    return None if v is None else v


def conf_margin(x, thr, completeness=1.0):
    """離門檻越遠信心越高：剛好在門檻上 0.5，離門檻一半以上為 1。"""
    if x is None or thr is None:
        return round(0.5 * completeness, 2)
    rel = abs(x - thr) / (abs(thr) if thr else 1.0)
    return round(min(1.0, 0.5 + 2 * rel) * completeness, 2)


def R(label, conf, why):
    return {"label": label, "conf": conf, "why": why}


def RM(labels, conf, why):
    return {"labels": labels, "conf": conf, "why": why}


# ---------------------------------------------------------------- gates
def instrument(m):
    qt = (m.get("quote_type") or "").upper()
    name = m.get("name") or ""
    if qt == "ETF":
        return "leveraged_etf" if LEV_RX.search(name) else "etf"
    if qt in ("MUTUALFUND", "INDEX", "CRYPTOCURRENCY", "FUTURE"):
        return qt.lower()
    sic = m.get("sic")
    ind = m.get("industry") or ""
    if sic == 6798 or ind.startswith("REIT"):
        return "reit"
    if sic == 6770:
        return "spac"
    if m.get("files_20f") and not m.get("files_10k"):
        return "adr"
    return "stock"


def gates(m, P):
    g = {"G1_instrument": instrument(m)}
    sic = m.get("sic") or 0
    g["G2_financial"] = bool(6000 <= sic <= 6499)
    g["G3_data_insufficient"] = (m.get("fin_years") or 0) < P["gates"]["min_fin_years"]
    price, adv = m.get("price"), m.get("adv_usd_60d")
    g["G4_untradable"] = bool((m.get("exchange") in OTC) or (price is not None and price < P["liquidity"]["rest_price"])
                              or (adv is not None and adv < P["gates"]["tradable_adv"]))
    return g


# ---------------------------------------------------------------- A 組
def cycle(m, P, G):
    c = P["cycle"]
    prior = m.get("cycle_prior")
    fy = m.get("fin_years") or 0
    comp = min(1.0, fy / 10)
    dd = _g(m, "ebita_dd") if c.get("ebita_drawdown") and m.get("ebita_dd") is not None else _g(m, "ebit_dd")
    gsd, beta = _g(m, "gm_sd"), _g(m, "rev_gdp_beta")
    cagr5, down, decl = _g(m, "rev_cagr5"), _g(m, "rev_down_yrs"), _g(m, "rev_decl_2009_2020")
    if fy < 4 or dd is None:
        return R(prior, 0.4, "資料不足，用產業先驗") if prior else R(None, 0, "資料不足")
    if (dd >= c["deep_ebit_dd"] and (gsd or 0) >= c["deep_gm_sd"]):
        return R("deep", conf_margin(dd, c["deep_ebit_dd"], comp), f"EBIT 回撤 {dd:.0%}、毛利率標準差 {gsd:.1f}pp")
    if prior == "deep" and dd >= c["deep_prior_ebit_dd"]:
        return R("deep", conf_margin(dd, c["deep_prior_ebit_dd"], comp) * 0.9, f"產業先驗深度循環且 EBIT 回撤 {dd:.0%}")
    if cagr5 is not None and cagr5 >= c["secular_cagr5"] and (down or 0) <= c["secular_max_down_yrs"]:
        return R("secular", conf_margin(cagr5, c["secular_cagr5"], comp), f"營收 5 年 CAGR {cagr5:.0%}、衰退 {down} 年")
    if beta is not None and beta < c["defensive_gdp_beta"] and dd < c["defensive_ebit_dd"] and (decl is None or decl < c["defensive_recession_decl"]):
        return R("defensive", conf_margin(dd, c["defensive_ebit_dd"], comp), f"營收對 GDP beta {beta:.2f}、EBIT 回撤 {dd:.0%}")
    if prior == "defensive" and dd < c["defensive_prior_ebit_dd"]:
        return R("defensive", 0.6 * comp, f"產業先驗防禦型且 EBIT 回撤 {dd:.0%}")
    beta_hit = beta is not None and beta >= c["cyc_gdp_beta"] and dd >= c.get("cyc_beta_min_dd", 0)
    if dd >= c["cyc_ebit_dd"] or beta_hit or prior == "cyc":
        return R("cyc", conf_margin(dd, c["cyc_ebit_dd"], comp), f"EBIT 回撤 {dd:.0%}、GDP beta {beta if beta is None else round(beta, 2)}")
    if cagr5 is not None and cagr5 >= 0.08 and (down or 0) <= 1:
        return R("secular", 0.4, "無規則命中，穩定成長→結構成長（低信心）")
    return R("defensive", 0.4, "無規則命中，低波動→防禦型（低信心）")


def pricing(m, P, G):
    c = P["pricing"]
    if G["G2_financial"]:
        return R(None, 0, "金融業不適用")
    gm, gsd = _g(m, "gm_5y"), _g(m, "gm_sd5")
    if c.get("roic_ex_goodwill"):
        roic, yrs = _g(m, "roic_5y_xgw"), _g(m, "roic_years_above_10_xgw")
    else:
        roic, yrs = _g(m, "roic_5y"), _g(m, "roic_years_above_10")
    if c["commodity_is_taker"] and m.get("commodity"):
        return R("taker", 0.7, "大宗商品產業")
    if roic is None:
        return R(None, 0, "ROIC 資料不足")
    if gm is not None and gsd is not None:
        if roic >= c["oligo_roic"] and gsd <= c["oligo_gm_sd"] and gm >= c["oligo_proxy_gm"] and yrs == 5:
            return R("oligo", 0.6, f"ROIC {roic:.0%}、毛利率 {gm:.0%} 且穩定（無市占資料，信心上限 0.6）")
        if gm >= c["diff_gm"] and gsd <= c["diff_gm_sd"] and (yrs or 0) >= c["diff_roic_years"]:
            return R("diff", conf_margin(gm, c["diff_gm"]), f"毛利率 {gm:.0%}、標準差 {gsd:.1f}pp、ROIC>10% 共 {yrs} 年")
        if roic < c["taker_roic"] or (gsd > c["taker_gm_sd"] and roic < 0.15):
            return R("taker", conf_margin(gsd, c["taker_gm_sd"]), f"毛利率標準差 {gsd:.1f}pp、ROIC {roic:.0%}")
    else:
        if roic < c["taker_roic"]:
            return R("taker", 0.5, f"無毛利資料，ROIC {roic:.0%}")
    if roic >= 0.15 and (yrs or 0) >= c["diff_roic_years"]:
        return R("diff", 0.4, f"ROIC {roic:.0%} 持續偏高（低信心）")
    return R("taker", 0.4, "無規則命中（低信心）")


def cost(m, P, G):
    c = P["cost"]
    if G["G2_financial"]:
        return R(None, 0, "金融業不適用")
    ppe, cx, dol = _g(m, "ppe_a"), _g(m, "capex_s"), _g(m, "dol")
    if ppe is None and cx is None:
        return R(None, 0, "資料不足")
    why = f"PP&E/資產 {ppe if ppe is None else f'{ppe:.0%}'}、capex/營收 {cx if cx is None else f'{cx:.0%}'}、DOL {dol if dol is None else round(dol, 1)}"
    if (ppe or 0) >= c["heavy_ppe_a"] or (cx or 0) >= c["heavy_capex_s"] or (dol or 0) >= c["heavy_dol"]:
        return R("heavy", max(conf_margin(ppe, c["heavy_ppe_a"]), conf_margin(cx, c["heavy_capex_s"])), why)
    if (ppe if ppe is not None else 1) < c["light_ppe_a"] and (cx if cx is not None else 1) < c["light_capex_s"]:
        return R("light", conf_margin(ppe, c["light_ppe_a"]), why)
    return R("medium", 0.6, why)


def visibility(m, P, G):
    c = P["visibility"]
    out, why = [], []
    if (m.get("rpo_ratio") or 0) >= c["recurring_rpo"]:
        out.append("recurring"); why.append(f"RPO/營收 {m['rpo_ratio']:.2f}")
    if (m.get("backlog_ratio") or 0) >= c["backlog_ratio"]:
        out.append("backlog"); why.append(f"backlog/營收 {m['backlog_ratio']:.2f}")
    if m.get("commodity") or (m.get("rev_yoy_sd") or 0) >= c["spot_yoy_sd"]:
        out.append("spot"); why.append("大宗商品或營收年增率波動大")
    return RM(out, 0.6, "；".join(why) or "無特殊能見度特徵")


def tier(m, P, G):
    t = m.get("tier_prior")
    return R(t, 0.6 if t else 0, f"產業先驗（{m.get('industry')}），尚未用 10-K 文字驗證")


def concentration(m, P, G):
    c = P["concentration"]
    out, why = [], []
    cu = m.get("tx_customer_max_pct") or 0
    if cu >= c["customer_pct"]:
        out.append("customer"); why.append(f"單一客戶 {cu:.0f}%" + ("（高）" if cu >= c["customer_high_pct"] else ""))
    ch, ex = m.get("tx_china_max_pct") or 0, m.get("tx_export_control_mentions") or 0
    if ch >= c["geo_china_pct"] or ex >= c["geo_export_mentions"]:
        out.append("geo"); why.append(f"中國營收 {ch:.0f}%、出口管制提及 {ex} 次")
    fo = m.get("tx_foreign_max_pct") or 0
    if fo >= c["fx_foreign_pct"]:
        out.append("fx"); why.append(f"海外營收 {fo:.0f}%")
    return RM(out, 0.6, "；".join(why) or ("無 10-K 文字" if not m.get("tx_available") else "未偵測到集中度"))


# ---------------------------------------------------------------- B 組
def stage(m, P, G):
    c = P["stage"]
    op, ocf, icf, fin = _g(m, "op_income"), _g(m, "ocf"), _g(m, "icf"), _g(m, "fin_cf")
    c3, trend = _g(m, "rev_cagr3"), _g(m, "op_margin_trend")
    if op is None or ocf is None:
        return R(None, 0, "資料不足")
    if op < 0 and ocf < 0 and not m.get("ever_2y_profitable"):
        return R("early", 0.9, "營業利益與營業現金流皆為負，且從未連續兩年獲利")
    if ((m.get("loss_or_decline_yrs_3y") or 0) >= c["turn_bad_years"] and (m.get("op_margin_improving") or m.get("restructuring_2y"))
            and (c3 is None or c3 < c["growth_cagr3_alt"])):
        return R("turn", 0.7, f"近 3 年有 {m.get('loss_or_decline_yrs_3y')} 年虧損或衰退，且利潤率改善或有重組")
    if c3 is not None and c3 < c["decline_cagr3"] and (trend or 0) < 0:
        return R("decline", conf_margin(c3, c["decline_cagr3"]), f"營收 3 年 CAGR {c3:.0%}、利潤率下滑")
    if c3 is not None and (c3 >= c["growth_cagr3"] or (c3 >= c["growth_cagr3_alt"] and (trend or 0) > 0)):
        return R("growth", conf_margin(c3, c["growth_cagr3"]), f"營收 3 年 CAGR {c3:.0%}")
    returns = (m.get("dividends") or 0) > 0 or (m.get("yf_div_yield") or 0) > 0 or (m.get("shares_cagr3") or 0) < 0
    if c3 is not None and c3 < c["growth_cagr3_alt"] and returns and ((m.get("fcf") or 0) > 0 or (m.get("ocf") or 0) > 0):
        return R("mature", 0.7, f"營收 3 年 CAGR {c3:.0%}、營業現金流為正且有股東回饋")
    sig = tuple("+" if (x or 0) >= 0 else "-" for x in (ocf, icf, fin))
    dk = {("-", "-", "+"): "early", ("+", "-", "+"): "growth", ("+", "-", "-"): "mature",
          ("-", "+", "+"): "decline", ("-", "+", "-"): "decline"}.get(sig, "turn")
    if dk == "early" and m.get("ever_2y_profitable"):
        dk = "turn"  # 曾連續獲利的公司出現「早期型」現金流，是轉折而非新創（v0.3 修正）
    return R(dk, 0.5, f"Dickinson 現金流型態 {''.join(sig)}")


def capital(m, P, G):
    c = P["capital"]
    if G["G2_financial"]:
        return R(None, 0, "金融業改用 CET1 等指標（尚未實作）")
    icr, nde, z = _g(m, "icr"), _g(m, "nd_ebitda"), _g(m, "altman")
    if icr is None and nde is None:
        return R(None, 0, "資料不足")
    zthr = c["z_mfg"] if m.get("is_mfg") else c["z_nonmfg"]
    z_bad = z is not None and z < zthr and not m.get("utility")
    if c["z_mode"] == "off":
        z_hit = False
    elif c["z_mode"] == "and_icr":
        z_hit = z_bad and icr is not None and icr < 3
    else:
        z_hit = z_bad
    if m.get("tx_going_concern"):
        return R("distress", 0.9, "10-K 有繼續經營疑慮")
    if (m.get("cash_all") or 0) > (m.get("total_debt") or 0):
        return R("netcash", conf_margin(m.get("cash_all"), m.get("total_debt") or 1), "現金與短期投資大於總債務（淨現金公司不判困境）")
    if (icr is not None and icr < c["distress_icr"] and not m.get("utility")) or z_hit:
        return R("distress", 0.8, f"ICR {icr if icr is None else round(icr, 1)}、Z {z if z is None else round(z, 2)}")
    if m.get("utility"):
        if nde is not None and nde > c["utility_high_nd_ebitda"]:
            return R("high", conf_margin(nde, c["utility_high_nd_ebitda"]), f"公用事業，淨負債/EBITDA {nde:.1f}")
        return R("mod", 0.6, f"公用事業，淨負債/EBITDA {nde if nde is None else round(nde, 1)}（產業常態）")
    lim = c["high_nd_ebitda"]
    if (nde is not None and nde > lim) or (icr is not None and icr < c["high_icr"]):
        return R("high", conf_margin(nde, lim), f"淨負債/EBITDA {nde if nde is None else round(nde, 1)}、ICR {icr if icr is None else round(icr, 1)}")
    return R("mod", 0.7, f"淨負債/EBITDA {nde if nde is None else round(nde, 1)}、ICR {icr if icr is None else round(icr, 1)}")


def payout(m, P, G):
    c = P["payout"]
    out = []
    dy, pr, yrs, sh = _g(m, "div_yield"), _g(m, "payout_ratio"), _g(m, "consec_div_years"), _g(m, "shares_cagr3")
    if (dy or 0) >= c["div_yield"] or ((pr or 0) >= c["div_payout"] and (yrs or 0) >= c["div_years"]):
        out.append("div")
    if sh is not None and sh <= c["buyback_cagr"]:
        out.append("buyback")
    if not (m.get("dividends") or 0) and not (m.get("yf_div_yield") or 0) and sh is not None and sh >= 0:
        out.append("reinvest")
    if sh is not None and sh > c["dilutive_cagr"]:
        out.append("dilutive")
    return RM(out, 0.8, f"殖利率 {dy if dy is None else f'{dy:.1%}'}、配息率 {pr if pr is None else f'{pr:.0%}'}、股數 3 年 CAGR {sh if sh is None else f'{sh:.1%}'}")


def factor(m, P, G):
    c = P["factor"]
    out = []
    v = sum([(m.get("ep") or 0) >= c["value_ep"], (m.get("fcf_yield") or 0) >= c["value_fcf_yield"],
             0 < (m.get("ev_ebit") or 1e9) <= c["value_ev_ebit"]])
    if v >= 2:
        out.append("value")
    if (m.get("rev_cagr3") or 0) >= c["growth_cagr3"] and (m.get("ps") or 0) >= c["growth_ps"]:
        out.append("growth")
    if ((m.get("gp_a") or 0) >= c["quality_gpa"] and (m.get("roic_5y") or 0) >= c["quality_roic"]
            and (m.get("accruals") or 0) < 0.05 and (m.get("nd_ebitda") or 0) < 2):
        out.append("quality")
    if (m.get("mom_12_1") or 0) >= c["momentum"]:
        out.append("momentum")
    if m.get("vol_252") is not None and m["vol_252"] <= c["lowvol"]:
        out.append("lowvol")
    return RM(out, 0.5, "絕對門檻近似全市場百分位（未校準）")


# ---------------------------------------------------------------- C 組
def driver(m, P, G):
    c = P["driver"]
    out = []
    if m.get("pending_mna_target"):
        out.append("event")
    if (m.get("ps") or 0) >= c["narr_ps"] and (m.get("op_income") or 0) < 0:
        out.append("narr")
    if (m.get("mcap") or 0) >= c["passive_mcap"]:
        out.append("flow")
    if (m.get("ea_share") or 0) >= c["fund_ea_share"]:
        out.append("fund")
    if not out:
        return RM(["fund"], 0.4, f"無規則命中，預設基本面（財報日報酬占比 {m.get('ea_share')}）")
    return RM(out[:2], 0.6, f"財報日報酬占比 {m.get('ea_share') if m.get('ea_share') is None else round(m['ea_share'], 2)}")


def holders(m, P, G):
    c = P["holders"]
    out = []
    inst = m.get("inst_own")
    if inst is not None and inst >= c["inst"]:
        out.append("inst")
    if inst is not None and inst < c["retail"]:
        out.append("retail")
    if (m.get("insider_own") or 0) >= c["insider"] or (m.get("float_ratio") is not None and m["float_ratio"] < c["float_ratio"]):
        out.append("insider")
    if (m.get("short_float") or 0) >= c["crowded_si"] or (m.get("days_to_cover") or 0) >= c["crowded_dtc"]:
        out.append("crowded")
    return RM(out, 0.7, f"機構 {inst}、內部人 {m.get('insider_own')}、放空 {m.get('short_float')}、回補天數 {m.get('days_to_cover')}")


def liquidity(m, P, G):
    c = P["liquidity"]
    adv, mc, px = m.get("adv_usd_60d"), m.get("mcap"), m.get("price")
    if adv is None:
        return R(None, 0, "無價量資料")
    if G["G4_untradable"] or (px is not None and px < c["rest_price"]):
        return R("rest", 0.9, "OTC、股價低於 1 美元或成交極低")
    if adv >= c["deep_adv"] and (mc or 0) >= c["deep_mcap"]:
        return R("deep", conf_margin(adv, c["deep_adv"]), f"日均成交 {adv/1e6:,.0f} 百萬美元")
    if adv < c["thin_adv"]:
        return R("thin", conf_margin(adv, c["thin_adv"]), f"日均成交 {adv/1e6:,.1f} 百萬美元")
    return R("mid", 0.7, f"日均成交 {adv/1e6:,.0f} 百萬美元")


def info_flags(m, P):
    c = P["info"]
    f = []
    if m.get("beneish_m") is not None and m["beneish_m"] > c["beneish"]:
        f.append("beneish")
    if m.get("accruals") is not None and m["accruals"] > c["accruals"]:
        f.append("accruals")
    for k, name in (("auditor_change_3y", "auditor_change"), ("non_reliance_3y", "restatement"), ("nt10k_3y", "late_filing"),
                    ("tx_material_weakness", "material_weakness"), ("tx_vie", "vie")):
        if m.get(k):
            f.append(name)
    return f


def info(m, P, G):
    c = P["info"]
    f = info_flags(m, P)
    if len(f) >= c["opaque_flags"]:
        return R("opaque", min(1.0, 0.5 + 0.2 * len(f)), "紅旗：" + "、".join(f))
    n = m.get("analysts")
    note = ("；會計觀察：" + f[0]) if f else ""
    if n is None:
        return R(None, 0, "無分析師資料" + note)
    if n >= c["high_analysts"]:
        return R("high", conf_margin(n, c["high_analysts"]), f"分析師 {n} 位" + note)
    if n < c["low_analysts"]:
        return R("low", conf_margin(n, c["low_analysts"]), f"分析師 {n} 位" + note)
    return R("mid", 0.7, f"分析師 {n} 位" + note)


def beta(m, P, G):
    c = P["beta"]
    b, r2 = m.get("beta_104w"), m.get("r2_spx")
    if b is None:
        return R(None, 0, "無價量資料")
    if b > c["hbeta"]:
        lab = "hbeta"
    elif b < c["lbeta"] or (r2 is not None and r2 < c["lbeta_r2"]):
        lab = "lbeta"
    else:
        lab = "neutral"
    return R(lab, conf_margin(b, c["hbeta"] if lab == "hbeta" else c["lbeta"]), f"104 週 beta {b:.2f}、R² {r2:.2f}" if r2 is not None else f"beta {b:.2f}")


def ext_driver(m, P):
    corr = m.get("ext_corr") or {}
    base = m.get("corr_spx") or 0
    best = None
    for k, v in corr.items():
        if v is None:
            continue
        if abs(v) > P["beta"]["ext_corr"] and abs(v) > base and (best is None or abs(v) > abs(best[1])):
            best = (k, v)
    return best


DIMENSIONS = [
    ("cycle", cycle), ("pricing", pricing), ("cost", cost), ("visibility", visibility), ("tier", tier),
    ("concentration", concentration), ("stage", stage), ("capital", capital), ("payout", payout), ("factor", factor),
    ("driver", driver), ("holders", holders), ("liquidity", liquidity), ("info", info), ("beta", beta),
]
FUNDAMENTAL_DIMS = {"cycle", "pricing", "cost", "visibility", "tier", "concentration", "stage", "capital", "payout"}


def classify_dims(m, P):
    G = gates(m, P)
    out = {"instrument": R(G["G1_instrument"], 1.0, "閘門 G1")}
    non_stock = G["G1_instrument"] not in ("stock", "adr")
    for name, fn in DIMENSIONS:
        if non_stock and name in FUNDAMENTAL_DIMS | {"factor"}:
            out[name] = R(None, 0, "非普通股：請看成分資產")
            continue
        r = fn(m, P, G)
        if G["G3_data_insufficient"] and name in ("cycle", "pricing", "cost", "stage") and r.get("conf"):
            r["conf"] = min(r["conf"], 0.5)
        out[name] = r
    G["G5_accounting_red_flag"] = out["info"].get("label") == "opaque"
    out["passive"] = (m.get("mcap") or 0) >= P["driver"]["passive_mcap"]
    ed = ext_driver(m, P)
    out["ext_driver"] = {"name": ed[0], "corr": round(ed[1], 2)} if ed else None
    return G, out
