"""精簡層（03 文件）：主原型、市場模式、附加註記、5 條連續軸分數。"""
from __future__ import annotations


def _lab(D, k):
    return (D.get(k) or {}).get("label")


def _labs(D, k):
    return set((D.get(k) or {}).get("labels") or [])


def _clip(x):
    return max(0.0, min(1.0, x))


def archetype(m, G, D, P):
    a = P["archetype"]
    inst = G["G1_instrument"]
    if inst not in ("stock", "adr"):
        return {"id": None, "why": f"閘門 G1：{inst}，改走專用流程"}
    if inst == "adr" and (m.get("fin_years") or 0) == 0:
        return {"id": None, "why": f"ADR 以 {m.get('taxonomy') or 'IFRS'} 申報，尚未支援"}
    cyc, stg, cap, prc = _lab(D, "cycle"), _lab(D, "stage"), _lab(D, "capital"), _lab(D, "pricing")
    icr = m.get("icr")
    if G["G2_financial"]:
        if m.get("tx_going_concern"):
            return {"id": "P2_distress_turn", "why": "金融業且有繼續經營疑慮"}
        roe = m.get("roe_5y")
        if roe is not None and roe >= a["fin_quality_roe"]:
            return {"id": "P6_quality", "why": f"金融業，5 年平均 ROE {roe:.0%}"}
        return {"id": "P8_mature_value", "why": f"金融業，5 年平均 ROE {roe if roe is None else f'{roe:.0%}'}"}
    if G["G3_data_insufficient"]:
        if stg == "early" or (m.get("op_income") or 0) < 0:
            return {"id": "P1_early", "why": "資料不足且未獲利"}
        return {"id": "P4_growth", "why": "資料不足（上市未滿 3 年）"}
    if stg == "early":
        return {"id": "P1_early", "why": "生命週期＝早期未獲利"}
    turn_ok = stg in ("turn", "decline") and not (a["p2_turn_excludes_cyclical"] and cyc in ("deep", "cyc"))
    nde = m.get("nd_ebitda")
    hi_lev = (cap == "high" and icr is not None and icr < a["p2_high_lev_icr"]
              and (nde if nde is not None else 0) >= a.get("p2_high_lev_nde", 0) and not m.get("utility"))
    if cap == "distress" or turn_ok or hi_lev:
        return {"id": "P2_distress_turn", "why": f"資本結構 {cap}、生命週期 {stg}、ICR {icr if icr is None else round(icr, 1)}"}
    if cyc == "deep" or (cyc == "cyc" and prc == "taker" and _lab(D, "cost") == "heavy"):
        return {"id": "P3_deep_cyclical", "why": f"景氣敏感度 {cyc}"}
    roic = m.get("roic_5y_xgw") if P["pricing"].get("roic_ex_goodwill") else m.get("roic_5y")
    quality = prc in ("diff", "oligo") and (roic or 0) > a["quality_roic"]
    defensive_inc = cyc == "defensive" and "div" in _labs(D, "payout")
    if a.get("p7_before_p6") and defensive_inc:
        return {"id": "P7_defensive_income", "why": "防禦型且配息（P7 優先於 P6）"}
    if a.get("p6_over_secular_mature") and cyc == "secular" and stg != "growth" and quality:
        return {"id": "P6_quality", "why": f"結構成長但已非高成長期，且定價權 {prc}、ROIC {roic:.0%}"}
    if (stg == "growth" and cyc != "cyc") or cyc == "secular":
        return {"id": "P4_growth", "why": f"生命週期 {stg}、景氣敏感度 {cyc}"}
    if cyc == "cyc":
        return {"id": "P5_cyclical", "why": "景氣敏感度＝一般循環"}
    if quality:
        return {"id": "P6_quality", "why": f"定價權 {prc}、ROIC {roic:.0%}"}
    if defensive_inc:
        return {"id": "P7_defensive_income", "why": "防禦型且配息"}
    return {"id": "P8_mature_value", "why": "其餘"}


def market_mode(m, G, D, P):
    drv, hol = _labs(D, "driver"), _labs(D, "holders")
    if "event" in drv:
        return {"id": "M3_event", "score": None, "why": "有待決併購等事件"}
    items = []
    if drv & {"narr", "flow"} - ({"flow"} if D.get("passive") else set()):
        items.append("敘事或資金流驅動")
    if hol & {"retail", "crowded"}:
        items.append("散戶或籌碼擁擠")
    if _lab(D, "liquidity") == "thin":
        items.append("低流動")
    if _lab(D, "info") == "low":
        items.append("低覆蓋")
    mom = m.get("mom_12_1")
    if mom is not None and (mom >= 1.0 or mom <= -0.5):
        items.append("動能極端")
    s = len(items)
    mid = "M2_sentiment_flow" if s >= P["mode"]["sentiment_min"] else "M1_fundamental"
    return {"id": mid, "score": s, "why": "、".join(items) or "無情緒或資金面特徵"}


def overlays(m, G, D, P, arch_id):
    w = P["overlays"]["weights"]
    cand = []
    cu = m.get("tx_customer_max_pct") or 0
    if cu >= P["concentration"]["customer_pct"]:
        cand.append(("customer", _clip((cu - 10) / 15), 0.6, f"單一客戶 {cu:.0f}%"))
    ch, ex = m.get("tx_china_max_pct") or 0, m.get("tx_export_control_mentions") or 0
    if "geo" in _labs(D, "concentration"):
        cand.append(("geo", max(_clip((ch - 20) / 20), _clip((ex - 15) / 30)), 0.6, f"中國營收 {ch:.0f}%、出口管制 {ex} 次"))
    nde = m.get("nd_ebitda")
    if arch_id != "P2_distress_turn" and _lab(D, "capital") == "high" and nde is not None:
        cand.append(("high_leverage", _clip((min(nde, 10) - 2.5) / 2.5), 0.9, f"淨負債/EBITDA {nde:.1f}"))
    si = m.get("short_float") or 0
    if "crowded" in _labs(D, "holders"):
        cand.append(("crowded", max(_clip((si - 0.15) / 0.15), _clip(((m.get("days_to_cover") or 0) - 7) / 7)), 0.8, f"放空比例 {si:.0%}"))
    b = m.get("beta_104w")
    if b is not None and b > P["beta"]["hbeta"]:
        cand.append(("high_beta", _clip((b - 1.3) / 0.7), 0.9, f"beta {b:.2f}"))
    tnx = (m.get("ext_corr") or {}).get("UST10Y")
    if tnx is not None and tnx <= -0.3:
        cand.append(("rate_sensitive", _clip((abs(tnx) - 0.3) / 0.3), 0.8, f"與 10 年期殖利率變動相關 {tnx:.2f}"))
    ed = D.get("ext_driver")
    if ed and ed["name"] != "UST10Y":
        cand.append(("ext_driver", _clip((abs(ed["corr"]) - 0.4) / 0.4), 0.8, f"外部驅動 {ed['name']}（相關 {ed['corr']}）"))
    sh = m.get("shares_cagr3")
    if sh is not None and sh > P["payout"]["dilutive_cagr"]:
        cand.append(("dilutive", _clip((sh - 0.03) / 0.05), 0.9, f"股數年增 {sh:.0%}"))
    adv = m.get("adv_usd_60d")
    if _lab(D, "liquidity") == "thin" and adv is not None:
        cand.append(("thin_liquidity", _clip(1 - adv / 1e7), 0.9, f"日均成交 {adv/1e6:.1f} 百萬美元"))
    fo = m.get("tx_foreign_max_pct") or 0
    if fo >= P["concentration"]["fx_foreign_pct"]:
        cand.append(("fx_commodity", _clip((fo - 50) / 30), 0.6, f"海外營收 {fo:.0f}%"))
    scored = [{"id": k, "salience": round(w.get(k, 0.5) * e * c, 3), "why": why} for k, e, c, why in cand]
    scored.sort(key=lambda x: -x["salience"])
    keep = [s for s in scored if s["salience"] >= P["overlays"]["min_salience"]][: P["overlays"]["max_count"]]
    return keep, scored


def axes(m, D):
    def avg(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 2) if xs else None
    cost = {"heavy": 1.0, "medium": 0.5, "light": 0.0}.get(_lab(D, "cost"))
    tier = {"up": 1.0, "mid": 0.5, "end": 0.0}.get(_lab(D, "tier"))
    dd = m.get("ebit_dd")
    X1 = avg([_clip(dd) if dd is not None else None, _clip((m.get("gm_sd") or 0) / 15) if m.get("gm_sd") is not None else None,
              _clip((m.get("dol") or 0) / 5) if m.get("dol") is not None else None, cost, tier])
    roic, gsd, gm = m.get("roic_5y"), m.get("gm_sd5"), m.get("gm_5y")
    X2 = avg([_clip(roic / 0.3) if roic is not None else None, 1 - _clip(gsd / 8) if gsd is not None else None,
              _clip(gm / 0.7) if gm is not None else None, 1.0 if "recurring" in _labs(D, "visibility") else 0.0])
    capmap = {"netcash": 0.0, "mod": 0.33, "high": 0.67, "distress": 1.0}
    X3 = capmap.get(_lab(D, "capital"))
    eff = [1.0 if _lab(D, "liquidity") == "deep" else 0.5 if _lab(D, "liquidity") == "mid" else 0.0 if _lab(D, "liquidity") else None,
           {"high": 1.0, "mid": 0.6, "low": 0.2, "opaque": 0.0}.get(_lab(D, "info")),
           _clip((m.get("ea_share") or 0) / 0.3) if m.get("ea_share") is not None else None,
           _clip(m.get("inst_own")) if m.get("inst_own") is not None else None]
    X4 = avg(eff)
    b = m.get("beta_104w")
    X5 = avg([_clip(((m.get("tx_customer_max_pct") or 0)) / 50), _clip((m.get("tx_china_max_pct") or 0) / 40),
              _clip((b or 0) / 2.5) if b is not None else None])
    return {"X1_profit_elasticity": X1, "X2_moat": X2, "X3_financial_risk": X3, "X4_market_efficiency": X4, "X5_external_exposure": X5}


def reduce(m, G, D, P):
    arch = archetype(m, G, D, P)
    mode = market_mode(m, G, D, P) if arch["id"] else {"id": None, "score": None, "why": "—"}
    keep, allc = overlays(m, G, D, P, arch["id"]) if arch["id"] else ([], [])
    return {"archetype": arch, "mode": mode, "overlays": keep, "overlay_candidates": allc, "axes": axes(m, D)}
