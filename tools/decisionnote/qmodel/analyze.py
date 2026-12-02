"""單一個股分析：分類 → 同類型同業的規則層 → 判讀範本 → HTML 報告。

用法（在 DecisionNote 資料夾下執行）：
    python3 -m qmodel.analyze NVDA              # 分類、算規則層、產生判讀範本與報告（判讀層空白）
    （依報告裡的類型手冊填 reports/NVDA_<日期>/judgment.yaml）
    python3 -m qmodel.analyze NVDA --render     # 填完後重新產生報告
選項：
    --date YYYY-MM-DD   分析日（預設今天）
    --refresh           重新下載這檔股票的財報、價格與總經資料
    --peers DATE        指定同業基準（forward/<DATE>，預設為分析日之前最近一輪）

流程對應 06 §4.1：步驟 1 定類型（classifier v0.3，校準參數）→ 步驟 2–4 排雷與規則層（v0.2）
→ 步驟 3、5–7 由判讀層依類型手冊填寫。報告的目的是指出「這檔股票要想清楚什麼、要盯什麼」，不是預測股價。
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import sys
import warnings
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
FWD = HERE / "forward"
REPORTS = PROJECT / "reports"
DOC06 = PROJECT / "06_質性分析模型.md"
EVENT_CSV = HERE / ".cache" / "event_matrix.csv"
QUANT_LIVE = PROJECT / "quant" / "results" / "live"   # 07 量化模組的快照（quant/run.sh -m quant.live build）


def _early_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker", nargs="?")
    ap.add_argument("--track", action="store_true", help="列出每份報告之後的股價表現（reports/ledger.jsonl）")
    ap.add_argument("--date", default=None)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--render", action="store_true", help="只用現有的 data.json 與 judgment.yaml 重新產生報告")
    ap.add_argument("--peers", default=None)
    ap.add_argument("--add-lens", action="append", default=[], metavar="類型:理由",
                    help="研究者補充觀點，例如 P5_cyclical:營收取決於客戶資本支出循環（可重複）")
    ap.add_argument("--pdf", action="store_true", help="另外輸出 report.pdf（用本機 Chrome 無頭模式列印）")
    a = ap.parse_args()
    if a.track:
        return a
    if not a.ticker:
        ap.error("請給股票代號")
    a.ticker = a.ticker.upper().replace(".", "-")
    a.date = a.date or date.today().isoformat()
    if not a.render:
        rounds = sorted(p.name for p in FWD.iterdir() if p.is_dir() and (p / "universe.pkl").exists() and p.name <= a.date)
        if a.peers:
            rounds = [r for r in rounds if r == a.peers]
        if not rounds:
            sys.exit("找不到同業基準：先跑一輪 python3 -m qmodel.forward round --refresh")
        a.peers = rounds[-1]
        cdir = FWD / a.peers / "cache"
        if cdir.exists():  # 該輪用 --refresh 下載過資料 → 用該輪的快取
            os.environ["QMODEL_CACHE"] = str(cdir)
    return a


# ---------------------------------------------------------------- 常數
TYPE_NAME = {
    "P1_early": "P1 早期／投機型", "P2_distress_turn": "P2 困境／轉機型", "P3_deep_cyclical": "P3 深度循環型",
    "P4_growth": "P4 高成長型", "P5_cyclical": "P5 景氣循環型", "P6_quality": "P6 品質複利型",
    "P7_defensive_income": "P7 防禦收益型", "P8_mature_value": "P8 成熟價值型", "G2": "G2 金融業",
}
MODE_NAME = {"M1_fundamental": "M1 基本面主導", "M2_sentiment_flow": "M2 情緒／資金面主導", "M3_event": "M3 事件主導"}
OVERLAY_NAME = {"geo": "地緣／出口管制", "customer": "客戶集中", "high_leverage": "高槓桿", "crowded": "籌碼擁擠",
                "high_beta": "高 beta", "rate_sensitive": "利率敏感", "ext_driver": "外部價格驅動", "dilutive": "持續稀釋",
                "thin_liquidity": "流動性薄", "fx_commodity": "匯率／海外營收"}
# 附加註記 → 要多看的因子（forward.py 只用 geo、customer；單股分析多加幾個）
OVERLAY_FACTOR_X = {"geo": "Q9", "customer": "Q10", "high_leverage": "Q2", "crowded": "Q12", "rate_sensitive": "Q11",
                    "dilutive": "Q7", "fx_commodity": "Q11", "ext_driver": "Q5"}
DIM_NAME = {"instrument": "工具類型", "cycle": "景氣敏感度", "pricing": "定價權", "cost": "成本結構", "visibility": "營收能見度",
            "tier": "產業鏈位置", "concentration": "集中風險", "stage": "生命週期", "capital": "資本結構", "payout": "股東回饋",
            "factor": "因子風格", "driver": "股價驅動", "holders": "持股結構", "liquidity": "流動性", "info": "資訊環境", "beta": "市場 beta"}
LABEL_NAME = {"deep": "深度循環", "secular": "結構成長", "defensive": "防禦", "cyc": "一般循環", "oligo": "寡占", "diff": "差異化",
              "taker": "價格接受者", "nearest": "近似", "heavy": "重資產", "light": "輕資產", "medium": "中等", "backlog": "訂單",
              "recurring": "經常性", "spot": "現貨", "customer": "客戶", "fx": "匯率", "geo": "地緣", "distress": "困境", "high": "高",
              "mod": "適中", "netcash": "淨現金", "buyback": "回購", "dilutive": "稀釋", "div": "配息", "reinvest": "再投資",
              "growth": "成長", "lowvol": "低波動", "momentum": "動能", "quality": "品質", "value": "價值", "event": "事件",
              "flow": "資金流", "fund": "基本面", "narr": "敘事", "crowded": "擁擠", "insider": "內部人", "inst": "機構", "retail": "散戶",
              "mid": "中", "rest": "受限", "thin": "薄", "low": "低", "opaque": "不透明", "hbeta": "高 beta", "lbeta": "低 beta",
              "neutral": "中性", "passive": "被動", "stock": "普通股", "early": "早期", "mature": "成熟", "decline": "衰退",
              "upstream": "上游", "end": "終端", "turnaround": "轉機"}
LABEL_BY_DIM = {  # 同一代碼在不同維度意思不同
    "liquidity": {"deep": "充足", "mid": "中等", "thin": "偏低", "rest": "受限"},
    "tier": {"mid": "中游", "upstream": "上游", "end": "終端"},
    "info": {"high": "透明度高", "mid": "中等", "low": "覆蓋少", "opaque": "不透明"},
    "capital": {"high": "槓桿偏高", "mod": "適中"},
    "visibility": {"spot": "短單為主"},
    "cycle": {"deep": "深度循環"},
}
FACTOR = {
    "Q1": "會計品質與或有負債", "Q2": "財務體質與存活", "Q3": "營運動能", "Q4": "競爭結構與護城河",
    "Q5": "產業週期位置", "Q6": "估值", "Q7": "管理層與資本配置", "Q8": "消息面與預期差",
    "Q9": "政策、法規與地緣", "Q10": "客戶與供應鏈集中", "Q11": "總經與利率敏感度", "Q12": "籌碼與市場面",
}
FACTOR_Q = {
    "Q1": "帳上的獲利與資產是真的嗎？有沒有藏起來的負債？", "Q2": "撐得過下一次逆風嗎？", "Q3": "營運正在變好還是變壞？",
    "Q4": "超額報酬能持續多久？", "Q5": "產業處在週期的哪裡？", "Q6": "價格反映了多少？", "Q7": "錢交給這群人會變多還是變少？",
    "Q8": "最新消息比市場預期好還是壞？", "Q9": "政府或地緣會不會改變遊戲規則？", "Q10": "少數對手方能不能左右它？",
    "Q11": "總經環境對這種類型順風還是逆風？", "Q12": "資金站在哪一邊？",
}
SIGNALS = [  # (CORE 名稱, 原始欄位, 中文, 對應因子, 越高越好?, 格式)
    ("acc", "accruals", "應計項目占總資產", "Q1", False, "pct"),
    ("lev", "nd_ebitda", "淨負債／EBITDA", "Q2", False, "x"),
    ("g", "g", "營收成長（近四季年增）", "Q3", True, "pct"),
    ("roic", "roic_5y_xgw", "五年平均投入資本報酬率", "Q4", True, "pct"),
    ("ep", "ep", "盈餘殖利率（本益比倒數）", "Q6", True, "pct"),
    ("sh", "sh_chg", "股數年變化", "Q7", False, "pct"),
    ("ear", "ear", "最近財報後股價反應（相對大盤）", "Q8", True, "pct"),
    ("mom", "mom", "股價動能（12 個月，不含最近 1 個月）", "Q12", True, "pct"),
]
EVENT_TO_GUIDE = {  # 5.1 回測事件 → 5.2 解讀指引的列
    "財報後大漲（≥+5%）": "財報大幅超預期、股價大漲", "財報後大跌（≤−5%）": "財報後股價大跌", "營收衰退（≤−5%）": "營收衰退",
    "利潤率在 10 年高點（z≥1）": "利潤率創 10 年新高", "利潤率在 10 年低點（z≤−1）": "利潤率跌到 10 年低點",
    "存貨增速比營收快 15pp": "存貨大增", "高資本支出（capex/折舊≥2）": "資本支出大增", "積極回購（股數 ≤−3%）": "大規模回購",
    "股數稀釋 ≥5%": "增資或大量稀釋", "大型併購（商譽增 ≥ 總資產 15%）": "大型併購", "重組公告（8-K 2.05，1 年內）": "宣布重組、裁員",
    "接近 52 週高點（≥98%）": "股價接近 52 週高點", "12 個月跌幅前 10%": "12 個月跌幅前 10%",
    "實質利率半年升 ≥0.75pp": "實質利率急升", "會計紅旗（重編或延遲申報）": "會計紅旗（重編、延遲申報）",
}
EVENT_PLAIN = {
    "財報後大跌（≤−5%）": "財報後股價相對大盤下跌 5% 以上", "財報後大漲（≥+5%）": "財報後股價相對大盤上漲 5% 以上",
    "營收衰退（≤−5%）": "營收年減 5% 以上", "營收加速（≥+10pp）": "營收成長率較半年前加快 10 個百分點以上",
    "利潤率在 10 年高點（z≥1）": "營業利益率明顯高於過去十年平均", "利潤率在 10 年低點（z≤−1）": "營業利益率明顯低於過去十年平均",
    "存貨增速比營收快 15pp": "存貨增速高於營收增速 15 個百分點以上", "高資本支出（capex/折舊≥2）": "資本支出達折舊的兩倍以上",
    "股數稀釋 ≥5%": "流通股數年增 5% 以上", "積極回購（股數 ≤−3%）": "流通股數年減 3% 以上（積極買回）",
    "大型併購（商譽增 ≥ 總資產 15%）": "大型併購（新增商譽達總資產 15% 以上）", "重組公告（8-K 2.05，1 年內）": "一年內曾公告重組或裁員",
    "高槓桿（淨負債/EBITDA≥4）": "淨負債達 EBITDA 四倍以上", "接近 52 週高點（≥98%）": "股價接近 52 週高點",
    "12 個月跌幅前 10%": "過去 12 個月跌幅居全體前 10%", "實質利率半年升 ≥0.75pp": "實質利率半年內上升 0.75 個百分點以上",
    "會計紅旗（重編或延遲申報）": "三年內曾重編財報或延遲申報",
}
UNTESTABLE = ["砍股利", "財測下修", "換 CEO", "內部人集體買進", "放空機構發布報告", "出口管制、關稅", "降息", "納入 S&P 500"]
GUIDE_COLS = ["P4_growth", "P6_quality", "P5_cyclical", "P3_deep_cyclical", "P7_defensive_income", "P2_distress_turn", "P1_early"]
MATRIX_COLS = ["P1_early", "P2_distress_turn", "P3_deep_cyclical", "P4_growth", "P5_cyclical", "P6_quality", "P7_defensive_income", "P8_mature_value"]


# 八項指標綜合評分在各類型的可信度。依據：06 §4.2（研發樣本 418 檔，2014–19／2020–25）與 07 §10.1–10.2
# （換成兩批未參與研發的中小型股）。06 §13.2 有完整對照表；兩邊要一起改。
#   usable          三批樣本都為正 → 可當輔助參考
#   weak            三批中兩批有效 → 可參考但要打折
#   not_replicated  只在研發樣本有效，新股票上接近零 → 分數只供比較，不作判斷依據
#   insufficient    樣本太少，無法下結論
#   failed          研發樣本就沒有通過
SCORE_STATUS = {
    "P4_growth": "usable", "P2_distress_turn": "weak", "P5_cyclical": "not_replicated", "P6_quality": "not_replicated",
    "P1_early": "insufficient", "P3_deep_cyclical": "failed", "P7_defensive_income": "failed", "P8_mature_value": "failed",
}
SCORE_EVIDENCE = {  # (研發樣本驗證期 IC, 新樣本一 IC, 新樣本二 IC)
    "P4_growth": ("0.109", "0.095", "0.046"), "P2_distress_turn": ("0.084", "0.001", "0.070"),
    "P5_cyclical": ("0.061", "−0.009", "0.010"), "P6_quality": ("0.050", "0.027", "0.019"),
}
ITEM_8K = {
    "1.01": "簽訂重大合約", "1.02": "終止重大合約", "1.03": "破產或接管", "2.01": "完成收購或處分資產", "2.02": "財報",
    "2.03": "新增債務或表外義務", "2.04": "觸發債務加速清償", "2.05": "重組或裁員", "2.06": "資產減損", "3.01": "下市或不符上市標準通知",
    "3.02": "私募發行股權", "3.03": "股東權利變更", "4.01": "更換會計師", "4.02": "先前財報不可信賴", "5.01": "控制權變更",
    "5.02": "董事或高階主管異動", "5.03": "章程修訂", "5.07": "股東會表決結果", "7.01": "公平揭露", "8.01": "其他重大事件", "9.01": "附件",
}
ITEM_MUST = {"1.01", "1.02", "1.03", "2.01", "2.03", "2.04", "2.05", "2.06", "3.01", "3.02", "4.01", "4.02", "5.01", "5.02"}
FORMS_KEEP = ("8-K", "10-Q", "10-K", "S-1", "S-4", "SC 13D", "SC TO", "DEFM14", "NT 10")  # 不含 424B（銀行每天申報結構型商品）


# ---------------------------------------------------------------- 06 文件解析
def _doc():
    return DOC06.read_text()


def playbook_md(arch: str) -> str:
    key = "G2" if arch == "G2" else arch.split("_")[0]
    t = _doc()
    m = re.search(rf"^#### {key} .*?$(.*?)(?=^#### |^### |^---)", t, re.S | re.M)
    return m.group(0).strip() if m else ""


def main_question(arch: str) -> str:
    m = re.search(r"\*\*主問題\*\*：(.+)", playbook_md(arch))
    return m.group(1).replace("**", "").strip() if m else ""  # 報告直接引用，去掉 Markdown 粗體


def _table_after(heading: str) -> list[list[str]]:
    t = _doc()
    i = t.find(heading)
    if i < 0:
        return []
    rows = []
    started = False
    for line in t[i:].splitlines()[1:]:
        if line.startswith("|"):
            started = True
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(set(c) <= set("-:") for c in cells):
                rows.append(cells)
        elif started:
            break
    return rows


def guide_rows() -> dict:
    rows = _table_after("### 5.2 事件解讀指引")
    out = {}
    for r in rows[1:]:
        ev = r[0].replace("**", "")
        out[ev] = {GUIDE_COLS[i]: r[i + 1].replace("**", "") for i in range(len(GUIDE_COLS))}
        out[ev]["_evidence"] = r[-1]
    return out


def reading_matrix() -> dict:
    rows = _table_after("### 4.4 解讀矩陣")
    out = {}
    for r in rows[1:]:
        q = r[0].split()[0]
        out[q] = {MATRIX_COLS[i]: r[i + 1].replace("**", "") for i in range(len(MATRIX_COLS))}
    return out


def reliability_row(arch: str) -> dict:
    """06 §4.2 的一列（欄位：類型｜開發期／驗證期 IC｜驗證期命中率｜換樣本 IC｜綜合狀態｜怎麼用）。"""
    key = arch.split("_")[0]
    for r in _table_after("### 4.2 規則層在各類型的可信度"):
        if r[0].startswith(key) and len(r) >= 6:
            dv = [x.strip() for x in r[1].split("／")]
            return {"status": r[4].replace("**", ""), "ic_dev": dv[0], "ic_val": dv[1] if len(dv) > 1 else "—", "hit_val": r[2],
                    "cross_sample": r[3], "use": r[5].replace("**", "")}
    return {}


# ---------------------------------------------------------------- 資料
def _num(x):
    try:
        x = float(x)
        return None if math.isnan(x) or math.isinf(x) else x
    except (TypeError, ValueError):
        return None


def peers_full(rnd: str):
    """完整快照（prep 需要原始欄位），每一輪只算一次。"""
    import pandas as pd
    from concurrent.futures import ProcessPoolExecutor
    from .forward import _snap
    p = REPORTS / "_peers" / f"{rnd}.pkl"
    if p.exists():
        return pd.read_pickle(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    U = pd.read_pickle(FWD / rnd / "universe.pkl")
    print(f"建立同業快照（{rnd}，{len(U)} 檔，只需做一次）…", flush=True)
    with ProcessPoolExecutor(6) as ex:
        rows = [r for r in ex.map(_snap, [(t, rnd) for t in U["ticker"]], chunksize=4) if r and "err" not in r]
    D = pd.DataFrame(rows).merge(U[["ticker", "arch"]], on="ticker", how="inner")
    D.to_pickle(p)
    return D


def freshen(ticker: str, cik, as_of: str, refresh: bool):
    """分析日比快取新 → 刪掉這檔股票（與 SPY、總經）的快取，讓它重新下載。"""
    import pandas as pd
    from . import pit
    stale = []
    for t in (ticker, "SPY"):
        f = pit.CACHE / f"px_{t}.csv"
        if f.exists():
            last = pd.read_csv(f, index_col=0, parse_dates=True).index.max()
            if refresh or (pd.Timestamp(as_of) - last).days > 5:
                stale.append(t)
    for t in stale:
        for n in (f"px_{t}.csv", f"pxraw_{t}.csv", f"splits_{t}.json"):
            (pit.CACHE / n).unlink(missing_ok=True)
    import time
    old_sec = []
    for n in ([f"raw_{cik}.json", f"subfull_{cik}.json"] if cik else []):
        f = pit.CACHE / n
        if f.exists() and (refresh or time.time() - f.stat().st_mtime > 3 * 86400) and pd.Timestamp(as_of) >= pd.Timestamp.today().normalize() - pd.Timedelta(days=7):
            old_sec.append(n)  # 只在分析近期日期時重抓；回溯分析用既有快取即可（時點過濾在讀取時做）
    if refresh:
        old_sec += [f"fred_{x}.csv" for x in ("DFII10", "DGS10", "INDPRO", "BAA10Y")]
    for n in old_sec:
        (pit.CACHE / n).unlink(missing_ok=True)
    if old_sec and hasattr(pit.raw_facts, "cache_clear"):
        pit.raw_facts.cache_clear()
    return stale


def facts_block(cik, as_of: str, snap: dict) -> dict:
    """最新一季與近四季的數字。規則層為了和回測一致，部分指標用上一個完整會計年度；這裡提供較新的數字並標出落差。"""
    import pandas as pd
    from . import pit
    out: dict = {"stale": []}
    t = pd.Timestamp(as_of)

    def ttm(c):
        try:
            q = pit.quarterly(cik, as_of, c)
        except Exception:  # noqa: BLE001
            return None, None
        q = q.dropna()
        if len(q) < 4 or (t - q.index[-1]).days > 200 or (q.index[-1] - q.index[-4]).days > 300:
            return None, None
        return float(q.iloc[-4:].sum()), str(q.index[-1].date())
    for c in ("revenue", "op_income", "net_income", "ocf", "capex"):
        out[c + "_ttm"], d = ttm(c)
        if d:
            out["quarter_end"] = d
    mcap = snap.get("mcap")
    ni, ocf, cap = out.get("net_income_ttm"), out.get("ocf_ttm"), out.get("capex_ttm")
    out["pe_ttm"] = (mcap / ni) if mcap and ni and ni > 0 else None
    out["fcf_ttm"] = (ocf - abs(cap)) if ocf is not None and cap is not None else None
    out["fcf_yield_ttm"] = (out["fcf_ttm"] / mcap) if out.get("fcf_ttm") is not None and mcap else None
    out["cash_conversion_ttm"] = (ocf / ni) if ocf is not None and ni and ni > 0 else None
    cash, debt = snap.get("cash"), snap.get("debt")
    out["net_debt_latest"] = (debt - cash) if cash is not None and debt is not None else None
    out["net_debt_annual"], out["ebitda_annual"] = snap.get("net_debt"), snap.get("ebitda")
    nd0, nd1, eb = out["net_debt_annual"], out["net_debt_latest"], out["ebitda_annual"]
    if nd0 is not None and nd1 is not None and eb and eb > 0 and abs(nd1 - nd0) > 0.5 * eb:
        out["stale"].append({"signal": "lev", "msg": f"負債指標以上一個完整會計年度計算（淨負債 {money(nd0) if nd0 > 0 else '為淨現金'}）；"
                                                     f"最新一季淨負債{'約 ' + money(nd1) if nd1 > 0 else '為淨現金'}，相當於年度 EBITDA 的 {nd1 / eb:.1f} 倍，同業排名已不反映現況"})
    ep, ni_a = snap.get("ep"), (snap.get("ep") * mcap if snap.get("ep") is not None and mcap else None)
    if ni and ni_a and ni_a > 0 and abs(ni / ni_a - 1) > 0.25:
        out["stale"].append({"signal": "ep", "msg": f"盈餘殖利率以上一個完整會計年度的淨利計算；近四季淨利比該年度{'高' if ni > ni_a else '低'} {abs(ni / ni_a - 1) * 100:.0f}%，"
                                                    f"以近四季計算的本益比約 {mcap / ni:.0f} 倍" if ni > 0 else "盈餘殖利率以上一個完整會計年度計算，近四季已轉為虧損"})
    return out


def recent_block(ticker: str, cik, as_of: str) -> dict:
    """近期股價異動與申報文件。目的是不漏掉重大事件（NVDA 第一版報告漏了執行長辭職）。"""
    import pandas as pd
    from classifier import data_sec as S
    from . import pit
    out: dict = {"moves": [], "filings": []}
    t = pd.Timestamp(as_of)
    try:
        px, spy = pit.prices(ticker)["Close"], pit.prices("SPY")["Close"]
        d = pd.DataFrame({"p": px, "s": spy}).dropna()
        d = d[d.index <= t]
        if len(d) > 260:
            def rel(n):
                return float(d.p.iloc[-1] / d.p.iloc[-1 - n] - d.s.iloc[-1] / d.s.iloc[-1 - n])
            y = d.iloc[-252:]
            out.update({"last": str(d.index[-1].date()), "rel_1m": rel(21), "rel_3m": rel(63), "rel_12m": rel(252),
                        "from_high": float(d.p.iloc[-1] / y.p.max() - 1), "high_date": str(y.p.idxmax().date()),
                        "from_low": float(d.p.iloc[-1] / y.p.min() - 1), "low_date": str(y.p.idxmin().date())})
            r = y.pct_change().dropna()
            r["rel"] = r.p - r.s
            sd = float(r.rel.std())
            big = r[r.rel.abs() >= max(0.04, 3 * sd)].sort_index(ascending=False).head(12)
            out["moves"] = [{"date": str(k.date()), "ret": float(v.p), "rel": float(v.rel)} for k, v in big.iterrows()]
    except Exception as e:  # noqa: BLE001
        out["price_err"] = str(e)[:120]
    if cik:
        try:  # 直接抓最新的申報清單，不用快取
            f = S._get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json")["filings"]["recent"]
            for i in range(len(f["form"])):
                dt, form = f["filingDate"][i], f["form"][i]
                if dt > as_of or (t - pd.Timestamp(dt)).days > 150:
                    continue
                if not form.startswith(FORMS_KEEP):
                    continue
                items = [x for x in (f.get("items", [""] * len(f["form"]))[i] or "").split(",") if x]
                must = [x for x in items if x in ITEM_MUST]
                if len(out["filings"]) >= 40:
                    break
                out["filings"].append({"date": dt, "form": form, "items": [f"{x} {ITEM_8K.get(x, '')}".strip() for x in items], "must_check": bool(must) or not form.startswith(("8-K", "10-Q", "10-K")),
                                       "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['accessionNumber'][i].replace('-', '')}/{f['primaryDocument'][i]}"})
        except Exception as e:  # noqa: BLE001
            out["filings_err"] = str(e)[:120]
    return out


def red_flags(D: dict, m: dict) -> list:
    """排雷（06 §4.1 步驟 2）：每一檔都要過的會計與存活檢查。回傳白話敘述；沒有問題也要明說。"""
    R = D.get("rule") or {}
    raw, F = R.get("raw") or {}, D.get("facts") or {}
    out = []
    if raw.get("non_reliance_3y"):
        out.append("三年內曾公告先前財報不可信賴（8-K 4.02）")
    if raw.get("nt10k_3y"):
        out.append("三年內曾延遲申報年報或季報")
    if raw.get("auditor_change_3y"):
        out.append("三年內曾更換簽證會計師（8-K 4.01）")
    if m.get("tx_going_concern"):
        out.append("年報出現繼續經營疑慮的文字")
    if "會計紅旗（G5）" in D["classification"]["gate_flags"]:
        out.append("分類程式判定資訊環境不透明")
    acc = next((s for s in R.get("signals", []) if s["key"] == "acc"), None)
    if acc and acc["pctl"] is not None and acc["pctl"] <= 10:
        out.append(f"應計項目占總資產 {fmtv(acc['value'], 'pct')}，在同類型中屬最差的一成，帳面獲利中非現金的比例偏高")
    cc = F.get("cash_conversion_ttm")
    if cc is not None and cc < 0.7:
        out.append(f"近四季營業現金流只有淨利的 {cc * 100:.0f}%")
    icr, nde, rw = raw.get("icr"), raw.get("nd_ebitda"), raw.get("runway_m")
    if icr is not None and icr < 2:
        out.append("營業利益為負，無法支應利息" if icr < 0 else f"利息保障倍數僅 {icr:.1f} 倍")
    eb, nd1 = F.get("ebitda_annual"), F.get("net_debt_latest")
    lev = (nd1 / eb) if nd1 is not None and eb and eb > 0 else nde
    if lev is not None and lev >= 4:
        out.append(f"淨負債約為 EBITDA 的 {lev:.1f} 倍")
    if rw is not None and rw < 18:
        out.append(f"依目前的燒錢速度，現金只夠約 {rw:.0f} 個月")
    return out



def classify_live(ticker: str, refresh: bool):
    """完整分類（含 10-K 文字、持股結構、分析師數），用校準參數。回傳 (結果, (m, G, D, P))，後者供備選類型推演。"""
    from classifier import data_market as DM
    from classifier import metrics as MT
    from classifier import run as RUN
    macro = DM.macro_weekly(refresh)
    m = MT.build(ticker, None, refresh, macro)
    P = RUN.load_params("calibrated")
    c = RUN.classify(m, P)
    return json.loads(json.dumps(c, default=str)), (m, c["gates"], c["dims"], P)


# 判定若不同，哪些相鄰的判定也說得通（依分類程式的決策順序，只列會影響主原型的維度）
NEIGHBORS = {
    "cycle": {"deep": ["cyc"], "cyc": ["deep", "secular", "defensive"], "secular": ["cyc", "defensive"], "defensive": ["cyc", "secular"]},
    "stage": {"early": ["growth"], "growth": ["early", "mature"], "mature": ["growth", "decline"], "decline": ["mature", "turn"], "turn": ["decline", "mature"]},
    "capital": {"distress": ["high"], "high": ["distress", "mod"], "mod": ["high"], "netcash": ["mod"]},
    "pricing": {"taker": ["diff"], "diff": ["taker", "oligo"], "oligo": ["diff"]},
}
CONF_UNSURE = 0.7  # 信心低於此值的判定，視為「可能判錯」


def arch_alternatives(m, G, D, P, primary: str) -> dict:
    """把信心偏低的判定改成相鄰判定、或把關鍵財務數字上下調整三成，看主原型會不會改變。回傳 {類型: [依據...]}。"""
    import copy
    from classifier import reduce as RD
    out: dict = {}
    for dim, nb in NEIGHBORS.items():
        v = D.get(dim) or {}
        lab, conf = v.get("label"), v.get("conf") or 0
        if not lab or conf >= CONF_UNSURE:
            continue
        for alt in nb.get(lab, []):
            D2 = copy.deepcopy(D)
            D2[dim]["label"] = alt
            a = RD.archetype(m, G, D2, P).get("id")
            if a and a != primary:
                out.setdefault(a, []).append(
                    f"「{DIM_NAME[dim]}」目前判為{LABEL_BY_DIM.get(dim, {}).get(lab) or LABEL_NAME.get(lab, lab)}（信心 {conf:.2f}），"
                    f"若改判為{LABEL_BY_DIM.get(dim, {}).get(alt) or LABEL_NAME.get(alt, alt)}，類型會變成{TYPE_PLAIN.get(a, a)}")
    for key, name in (("roic_5y_xgw", "資本報酬率"), ("roic_5y", "資本報酬率"), ("icr", "利息保障倍數")):
        x = m.get(key)
        if x is None or abs(x) > 1e6:
            continue
        for f in (0.7, 1.3):
            m2 = dict(m)
            m2[key] = x * f
            a = RD.archetype(m2, G, D, P).get("id")
            if a and a != primary:
                sup = f"{name}若{'低估' if f > 1 else '高估'}三成，類型會變成{TYPE_PLAIN.get(a, a)}"
                if sup not in out.setdefault(a, []):
                    out[a].append(sup)
    return out


def arch_history(ticker: str) -> list:
    """時點版分類程式在最近三年（每年 4 月底）的判定；只有回測樣本內的公司有紀錄。"""
    from . import pit
    for base in (pit.CACHE, HERE / ".cache"):
        f = base / "archetypes.json"
        if f.exists():
            a = json.loads(f.read_text())
            return [(k.split("|")[1][:4], v.get("arch")) for k, v in sorted(a.items()) if k.startswith(ticker + "|") and v.get("arch")][-3:]
    return []


def build_lenses(primary: str, alts: dict, hist: list, pit_now: str | None = None) -> list:
    """主要類型加最多兩個備選；備選依支持它的依據數排序。"""
    cands = {a: list(v) for a, v in alts.items()}
    seen: dict = {}
    for yr, a in hist:
        if a and a != primary:
            seen.setdefault(a, []).append(yr)
    recency = {}
    for a, yrs in seen.items():  # 三年內類型變動過，代表屬性正在移動或落在邊界上
        cands.setdefault(a, []).append(f"時點版分類程式在 {'、'.join(yrs)} 年 4 月的判定為{TYPE_PLAIN.get(a, a)}")
        recency[a] = int(yrs[-1])
    if pit_now and pit_now != primary:
        cands.setdefault(pit_now, []).insert(0, f"同業基準所用的時點版分類程式，目前把它判為{TYPE_PLAIN.get(pit_now, pit_now)}")
        recency[pit_now] = 9999
    order = sorted(cands, key=lambda a: (-len(cands[a]), -recency.get(a, 0), a))[:2]
    lenses = [{"arch": primary, "role": "primary", "support": []}]
    lenses += [{"arch": a, "role": "alternative", "support": cands[a]} for a in order]
    return lenses


def rule_layer(ticker: str, snap: dict, arch: str, peers, peers_date: str) -> dict:
    import numpy as np
    import pandas as pd
    from .v02b import prep
    from .v02c import core_score
    from .events import EVENTS
    from .forward import RELIABLE
    row = dict(snap)
    row.update({"ticker": ticker, "arch": arch, "as_of": peers_date})
    U = pd.concat([peers[peers["ticker"] != ticker], pd.DataFrame([row])], ignore_index=True)
    for c in U.columns:  # 本公司某欄全是 None（例如淨值為負）時，併表後會變成物件型別
        if c not in ("ticker", "as_of", "arch") and U[c].dtype == object:
            U[c] = pd.to_numeric(U[c], errors="coerce")
    U["mom_pctl"] = U["mom"].rank(pct=True) * 100
    P = prep(U)
    P["S_type"], P["core_cov"] = core_score(P, ["as_of", "_grp"])
    me = P[P["ticker"] == ticker].iloc[0]
    grp = me["_grp"]
    G = P[P["_grp"] == grp]
    sig = []
    for name, col, label, q, hib, fmt in SIGNALS:
        z = _num(me.get("z_" + name))
        sig.append({"key": name, "label": label, "factor": q, "higher_better": hib, "fmt": fmt,
                    "value": _num(me.get(col)), "peer_median": _num(G[col].median()) if col in G else None,
                    "pctl": None if z is None else round((z + 0.5) * 100),
                    "quintile": None if z is None else int(math.floor(min(max(z + 0.5, 0), 0.9999) * 5) - 2)})
    S_type, cov = _num(me["S_type"]), int(me["core_cov"])
    validated = arch in RELIABLE
    if arch == "P2_distress_turn":
        zz = [x for x in (_num(me.get("z_acc")), _num(me.get("z_ear"))) if x is not None]
        S_rule = (sum(zz) / len(zz) * 4) if zz else None
        validated = True
    elif validated and cov >= 5:
        S_rule = S_type
    else:
        S_rule = None
    # 同業中的排名（同組全部股票的 S_type）
    rank = None
    if S_type is not None:
        rank = round(float((G["S_type"] < S_type).mean() * 100))
    # 觸發的事件
    evs = []
    one = P[P["ticker"] == ticker]
    for ev, f in EVENTS.items():
        try:
            hit = bool(f(one).fillna(False).astype(bool).iloc[0])
        except Exception:  # noqa: BLE001  欄位不存在 → 無法判斷
            hit = False
        if hit:
            evs.append(ev)
    raw = {k: _num(me.get(k)) for k in ("mcap", "rev_ttm", "g", "g_accel", "m_ttm", "margin_avg", "dm", "mz", "ep", "fcf_yield", "div_yield",
                                         "evs", "ev_norm_ebit", "nd_ebitda", "icr", "runway_m", "accruals", "roic_5y_xgw", "gm_sd5", "sh_chg",
                                         "sbc_rev", "capex_da", "inv_gap", "gw_jump", "ear", "mom", "mom_pctl", "hi52", "tips", "tips_6m",
                                         "ip_accel", "spread_6m", "fy_age_days")}
    raw.update({k: bool(me.get(k)) for k in ("non_reliance_3y", "nt10k_3y", "auditor_change_3y", "restructuring_1y") if k in me})
    status = SCORE_STATUS.get(arch, "failed")
    if S_rule is None and status in ("usable", "weak", "not_replicated"):
        status = "insufficient"  # 指標不足五項
    return {"group": "樣本數不足的類型合併（同類型少於 15 檔）" if grp == "_all" else TYPE_NAME.get(grp, grp), "group_n": int(len(G)), "fallback": grp == "_all",
            "peers_date": peers_date, "validated": validated, "status": status, "use_score": status in ("usable", "weak"), "S_type": S_type, "S_rule": S_rule, "coverage": cov,
            "rank_in_group": rank, "signals": sig, "events": evs, "raw": raw,
            "call": None if S_rule is None else ("偏多" if S_rule >= 0.5 else ("偏空" if S_rule <= -0.5 else "中性"))}


def event_table(arch: str, evs: list) -> list:
    import pandas as pd
    em = pd.read_csv(EVENT_CSV) if EVENT_CSV.exists() else None
    G = guide_rows()
    out = []
    for ev in evs:
        r = {"event": ev, "guide": None, "med_type": None, "med_all": None, "n_type": None, "consistent": None}
        if em is not None:
            a = em[(em.event == ev) & (em.arch == arch)]
            b = em[(em.event == ev) & (em.arch == "ALL")]
            if len(a):
                r["med_type"], r["n_type"] = _num(a.med.iloc[0]), int(a.n.iloc[0])
                md, mv = _num(a.med_dev.iloc[0]), _num(a.med_val.iloc[0])
                r["consistent"] = None if md is None or mv is None else (md > 0) == (mv > 0)
            if len(b):
                r["med_all"] = _num(b.med.iloc[0])
        g = G.get(EVENT_TO_GUIDE.get(ev, ""), {})
        r["guide"] = g.get(arch)
        r["evidence"] = g.get("_evidence")
        out.append(r)
    return out


# ---------------------------------------------------------------- 判讀範本
TYPE_PLAIN = {
    "P1_early": "早期成長型", "P2_distress_turn": "困境轉機型", "P3_deep_cyclical": "深度循環型", "P4_growth": "高成長型",
    "P5_cyclical": "景氣循環型", "P6_quality": "品質複利型", "P7_defensive_income": "防禦收益型", "P8_mature_value": "成熟價值型",
    "G2": "金融業",
}
TYPE_DESC = {
    "P1_early": "尚未穩定獲利、營運仰賴外部資金，股價取決於關鍵里程碑能否達成",
    "P2_distress_turn": "財務或營運陷入困境，股價取決於修復能否成真",
    "P3_deep_cyclical": "獲利隨商品價格與產業供需大幅波動，股價領先基本面反轉",
    "P4_growth": "營收快速成長，評價主要取決於成長能延續多久",
    "P5_cyclical": "獲利隨景氣與訂單循環起伏，股價取決於循環所處位置",
    "P6_quality": "具長期競爭優勢、資本報酬率穩定偏高，評價取決於優勢能否維持",
    "P7_defensive_income": "營運穩定、以股利回饋股東，評價與利率環境高度相關",
    "P8_mature_value": "成長有限、評價偏低，關鍵在於低評價是被忽略還是基本面衰退",
    "G2": "資產負債表即營業本身，關鍵在資本、流動性與資產品質",
}


def factor_roles(arch: str, overlays: list) -> dict:
    from .forward import REQUIRED
    req = list(REQUIRED.get(arch, ["Q2", "Q1", "Q4", "Q3", "Q6"]))  # G2 金融業：資本與流動性 → 資產品質 → 獲利 → 估值
    for ov in overlays:
        if ov in OVERLAY_FACTOR_X and OVERLAY_FACTOR_X[ov] not in req:
            req.append(OVERLAY_FACTOR_X[ov])
    M = reading_matrix()
    roles = {}
    for q in FACTOR:
        how = (M.get(q) or {}).get(arch, "")
        if q in req:
            role, rank = "重點", req.index(q)
        elif how.startswith("●"):
            role, rank = "主力", 20
        elif how.startswith("○"):
            role, rank = "次要", 30
        elif "觸發時" in how:
            role, rank = "觸發時才看", 40
        else:
            role, rank = "不需評估", 50
        roles[q] = {"role": role, "rank": rank, "how_to_read": how.lstrip("●○— ").strip()}
    return roles


def _pp(x) -> str:
    return "—" if x is None else f"{x * 100:+.1f} 個百分點"


def type_guide(D: dict, arch: str, R: dict, events: list, support: list) -> dict:
    """分析某個類型觀點時的參考資料（不會出現在報告）。"""
    roles = factor_roles(arch, D["classification"]["overlays_ids"])
    order = sorted(FACTOR, key=lambda q: (roles[q]["rank"], int(q[1:])))
    G = guide_rows()
    g = {
        "type": f"{TYPE_PLAIN.get(arch, arch)}：{TYPE_DESC.get(arch, '')}",
        "main_question": main_question(arch),
        "analysis_order": [f"{FACTOR[q]}（{roles[q]['role']}）：{roles[q]['how_to_read'] or FACTOR_Q[q]}" for q in order if roles[q]["role"] != "不需評估"],
        "playbook": playbook_md(arch),
        "quant_signals": [f"{s['label']}：本公司 {fmtv(s['value'], s['fmt'])}，同類型中位數 {fmtv(s['peer_median'], s['fmt'])}，{rank_text(s['pctl'])}" for s in (R or {}).get("signals", [])],
        "quant_score": None if not R else f"綜合評分 {None if R.get('S_rule') is None else round(R['S_rule'], 2)}，同類型 {R.get('group_n')} 家中{rank_text(R.get('rank_in_group'))}；{reliability_text({'arch_eff': arch, 'rule': R, 'reliability': reliability_row(arch)})}",
        "events_detected": [f"{EVENT_PLAIN.get(e['event'], e['event'])}：此類型的讀法「{(G.get(EVENT_TO_GUIDE.get(e['event'], ''), {}).get(arch)) or '無既定讀法'}」；同類型歷史經驗 {_pp(e['med_type'])}" for e in events],
    }
    g["quant_model"] = quant_lines(D.get("quant"), arch)
    if R and R.get("status") == "not_replicated":
        g["quant_score"] += " 正文不得用這個綜合評分支持看法，只能描述各項指標相對同業的位置。"
    if support:
        g["為何這個觀點成立"] = support
    return g


def checklist_factors(D: dict) -> list:
    """附錄檢核表要涵蓋的面向：會計品質與財務體質每一檔都要看（排雷），其餘取各觀點需要評估的面向的聯集。"""
    archs = [D["arch_eff"]] + [L["arch"] for L in D.get("lenses") or [] if L["arch"] != D["arch_eff"]]
    best: dict = {"Q1": 5, "Q2": 6}
    for a in archs:
        for q, r in factor_roles(a, D["classification"]["overlays_ids"]).items():
            if r["role"] != "不需評估":
                best[q] = min(best.get(q, 99), r["rank"])
    return sorted(best, key=lambda q: (best[q], int(q[1:])))


def common_guide(D: dict) -> dict:
    """與類型無關、每一檔都要先看的事實：排雷、最新一季數字、近期股價異動、近期申報。"""
    F, RC = D.get("facts") or {}, D.get("recent") or {}
    g = {"red_flags（排雷：正文或附錄要交代，每一項都要查證原因）": D.get("red_flags") or ["程式未偵測到會計或存活紅旗；仍須確認近期申報文件沒有新的或有負債、擔保或訴訟"]}
    lf = []
    if F.get("quarter_end"):
        lf.append(f"最新一季截至 {F['quarter_end']}")
    for k, lab in (("revenue_ttm", "近四季營收"), ("op_income_ttm", "近四季營業利益"), ("net_income_ttm", "近四季淨利"),
                   ("ocf_ttm", "近四季營業現金流"), ("fcf_ttm", "近四季自由現金流")):
        if F.get(k) is not None:
            lf.append(f"{lab} {money(F[k]) if F[k] > 0 else '−' + money(-F[k])}")
    if F.get("pe_ttm"):
        lf.append(f"近四季本益比約 {F['pe_ttm']:.0f} 倍（帳面淨利；調整後盈餘要另外查）")
    if F.get("fcf_yield_ttm") is not None:
        lf.append(f"近四季自由現金流殖利率 {F['fcf_yield_ttm'] * 100:.1f}%")
    if F.get("cash_conversion_ttm") is not None:
        lf.append(f"營業現金流 ÷ 淨利 {F['cash_conversion_ttm'] * 100:.0f}%")
    if F.get("net_debt_latest") is not None:
        nd = F["net_debt_latest"]
        lf.append(f"最新一季淨負債 {money(nd)}" if nd > 0 else f"最新一季為淨現金 {money(-nd)}")
    g["latest_facts（規則層部分指標用上一完整年度，寫作時以這裡的近四季數字為準）"] = lf
    if F.get("stale"):
        g["stale_signals（同業比較表中已過時的指標，正文必須說明）"] = [x["msg"] for x in F["stale"]]
    if RC.get("last"):
        g["recent_price"] = [
            f"截至 {RC['last']}：近 1 個月相對大盤 {RC['rel_1m'] * 100:+.1f}%、近 3 個月 {RC['rel_3m'] * 100:+.1f}%、近 12 個月 {RC['rel_12m'] * 100:+.1f}%",
            f"距 52 週高點（{RC['high_date']}）{RC['from_high'] * 100:+.1f}%，距 52 週低點（{RC['low_date']}）{RC['from_low'] * 100:+.1f}%",
            "過去一年相對大盤的大幅異動日（每一天都要查出原因）：" + ("；".join(f"{m['date']} {m['ret'] * 100:+.1f}%（相對 {m['rel'] * 100:+.1f}%）" for m in RC.get("moves") or []) or "無"),
        ]
    fl = RC.get("filings") or []
    g["recent_filings（近 150 天的申報；標「必讀」的要打開看內容）"] = [
        f"{x['date']} {x['form']}{'：' + '、'.join(x['items']) if x['items'] else ''}{'　必讀' if x['must_check'] else ''}　{x['url']}" for x in fl
    ] or [RC.get("filings_err") or "無"]
    return g


def sync_lenses(jp: Path, D: dict) -> None:
    """多觀點時，確保判讀檔有每個觀點的撰寫欄位與參考資料；單一觀點時不動。"""
    import yaml
    if not jp.exists():
        return
    J = yaml.safe_load(jp.read_text())
    # 每次重跑都更新參考資料（_guide 不會出現在報告），並補齊檢核表面向；已寫的正文不動
    keep = {k: v for k, v in (J.get("_guide") or {}).items() if k in ("events_to_watch", "low_confidence_classification")}
    J["_guide"] = {**type_guide(D, D["arch_eff"], D.get("rule") or {}, D.get("events") or [], []), **common_guide(D), **keep}
    fc = J.setdefault("factor_checklist", {})
    for q in checklist_factors(D):
        fc.setdefault(q, {"name": FACTOR[q], "score": None, "note": ""})
    if not D.get("lenses"):
        jp.write_text(yaml.safe_dump(J, allow_unicode=True, sort_keys=False, width=200))
        return
    J.setdefault("attribute_view", {"intro": "", "how_to_decide": ""})
    have = {x.get("arch") for x in J.get("lenses") or []}
    J.setdefault("lenses", [])
    for L in D["lenses"]:
        if L["arch"] not in have:
            J["lenses"].append({"arch": L["arch"], "label": TYPE_PLAIN.get(L["arch"], L["arch"]),
                                "premise": "", "findings": "", "conclusion": "", "watch": "", "dismiss_reason": ""})
    for x in J["lenses"]:
        x.setdefault("dismiss_reason", "")
    J["_guide_lenses"] = [type_guide(D, L["arch"], L.get("rule") or {}, L.get("events") or [], L["support"]) for L in D["lenses"]]
    J["_lens_writing"] = [
        "分類程式對這家公司的屬性沒有把握，或研究後認為市場會以不同的框架看待它，因此每個觀點都各自分析",
        "attribute_view.intro：一段話，說明這家公司為什麼不容易單一歸類（具體的事實，不是抽象描述）",
        "每個 lens：premise 寫這個觀點的前提與市場通常怎麼定價；findings 寫在此觀點下的分析結論；conclusion 一句話；watch 此觀點下要盯什麼",
        "各觀點要得出自己的結論，不要為了一致而寫成相同；讀者要能看出「我怎麼看待它，就會得到什麼結論」",
        "attribute_view.how_to_decide：哪些事實或指標的變化，能幫讀者判斷該採哪個觀點",
        "程式列出的觀點若經研究後確定不適用（例如循環的痕跡來自一次性事件），在該觀點填 dismiss_reason（一兩句具體理由），"
        "報告會把它列為「曾考慮但不採用」，不再展開；不要為了湊數而寫一段沒有資訊的分析",
    ]
    jp.write_text(yaml.safe_dump(J, allow_unicode=True, sort_keys=False, width=200))


def judgment_template(D: dict) -> dict:
    """判讀者的工作範本。_guide 是分析時的參考（不會出現在報告），其餘欄位是報告正文。"""
    arch = D["arch_eff"]
    roles = factor_roles(arch, D["classification"]["overlays_ids"])
    order = sorted(FACTOR, key=lambda q: (roles[q]["rank"], int(q[1:])))
    R = D.get("rule") or {}
    sig = {s["factor"]: s for s in R.get("signals", [])}
    G = guide_rows()
    guide = type_guide(D, arch, R, D.get("events") or [], [])
    guide["events_to_watch"] = [f"{k}：{G[k].get(arch)}" for k in G if any(k.startswith(u) for u in UNTESTABLE) and G[k].get(arch)]
    guide.update(common_guide(D))
    guide["low_confidence_classification"] = [f"{DIM_NAME.get(k, k)}：{v.get('why')}" for k, v in D["classification"]["dims"].items() if (v.get("conf") or 1) < 0.6]
    return {
        "_guide": guide,
        "_writing_rules": [
            "寫給沒有讀過內部文件的讀者：不出現 P1–P8、Q1–Q12、規則層、判讀層、06 §x 等內部代號",
            "先講結論再講理由；每一段只講一件事，用完整段落而非條列堆疊",
            "數字要放在脈絡裡解讀（相對同業、相對歷史、代表什麼），不要只貼數字",
            "不寫目標價與買賣建議；重點是這家公司要想清楚什麼、接下來要觀察什麼",
            "語氣平實克制：少用粗體、驚嘆與「不是…而是…」句型，不用口號式標題",
            "每個關鍵事實都要有來源與日期，列在 sources；證據不足就直說「目前無法判斷」",
            "風險位置與報酬區間是在說不確定性有多大，不是在預測方向；只有高成長型可以引用量化排序，而且只當加減分",
        ],
        "ticker": D["ticker"], "as_of": D["as_of"], "analyst": "", "filled_at": "",
        "arch_override": None, "arch_override_reason": "",
        "title": "",
        "key_points": [],
        "sections": [
            {"heading": "公司概況與分析重點", "body": "", "exhibits": []},
            {"heading": "量化指標解讀", "body": "", "exhibits": ["peers", "quant"]},
            {"heading": "", "body": "", "exhibits": []},
        ],
        "risks": [],
        "monitoring": [],
        "view_change": [],
        "open_questions": [],
        "factor_checklist": {q: {"name": FACTOR[q], "score": None, "note": ""} for q in checklist_factors(D)},
        "sources": [],
        "review_date": "",
    }


# ---------------------------------------------------------------- HTML
def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def fmtv(v, fmt):
    if v is None:
        return "—"
    if fmt == "pct":
        return f"{v * 100:+.1f}%" if abs(v) < 50 else "—"
    if fmt == "x":
        return f"{v:.1f} 倍"
    return f"{v:.2f}"


def rank_text(p) -> str:
    """方向調整後的百分位 → 「前 7%」「後 5%」。"""
    if p is None:
        return "—"
    p = int(round(p))
    return f"前 {max(1, 100 - p)}%" if p >= 50 else f"後 {max(1, p)}%"


def reliability_text(D: dict) -> str:
    R = D.get("rule") or {}
    arch = D["arch_eff"]
    if arch == "G2":
        return "金融業的財務結構與一般企業不同，量化評分不適用，本報告以質性分析為主。"
    st = R.get("status") or SCORE_STATUS.get(arch, "failed")
    ev = SCORE_EVIDENCE.get(arch)
    if st == "usable" and ev:
        return (f"這項評分與其後 12 個月相對報酬的排序相關係數，在研發樣本的 2020–2025 年為 {ev[0]}，換成兩批未參與研發的股票後為 {ev[1]} 與 {ev[2]}，方向一致但幅度不大；"
                "高分與低分判斷的命中率在研發樣本約 54%，在新樣本約 50–51%。它在大量樣本中有排序能力，用於單一公司時誤差很大，只宜作為輔助參考。")
    if st == "weak" and ev:
        return (f"困境轉機型只採用應計項目與財報後股價反應兩項指標。這個評分在三批樣本中的兩批有效（排序相關係數 {ev[0]}、{ev[2]}），一批無效（{ev[1]}），"
                "因此只能作為打折後的輔助參考。")
    if st == "not_replicated" and ev:
        return (f"這項評分在研發樣本中有效（排序相關係數 {ev[0]}），但換成兩批未參與研發的股票後接近零（{ev[1]}、{ev[2]}）。"
                "因此本報告不以綜合評分作為判斷依據，表中各項排名只用來描述公司相對同業的位置。")
    if st == "insufficient":
        return "這個類型的歷史樣本太少，或本公司可用的指標不足，量化評分無法下結論，本報告不採用。"
    return "歷史回測未能證實量化評分對這類公司有預測力，因此本報告不採用評分，結論以質性分析為主。"


def score_cell(R: dict) -> tuple:
    """綜合評分的顯示方式：(分數文字, 排名文字)。不採用的類型不顯示排名，避免讀者誤用。"""
    if not R:
        return "無法計算", "—"
    st, S = R.get("status"), R.get("S_rule")
    if S is None or st in ("failed", "insufficient"):
        return "不採用", "—"
    if st == "not_replicated":
        return f"{S:+.2f}（僅供比較）", rank_text(R.get("rank_in_group"))
    return f"{S:+.2f}", rank_text(R.get("rank_in_group"))


def md(s: str) -> str:
    import markdown
    lines, prev = [], ""
    for ln in (s or "").splitlines():  # 列表前補空行
        is_li = bool(re.match(r"\s*(\d+\.|-) ", ln))
        if is_li and prev.strip() and not re.match(r"\s*(\d+\.|-) ", prev):
            lines.append("")
        lines.append(ln)
        prev = ln
    return markdown.markdown("\n".join(lines), extensions=["tables", "sane_lists"])


def inline(s) -> str:
    t = esc(s)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return t.replace("\n", "<br>")


def money(v) -> str:
    if v is None:
        return "—"
    if v >= 1e12:
        return f"{v / 1e12:.2f} 兆美元"
    if v >= 1e9:
        return f"{v / 1e8:,.0f} 億美元"
    return f"{v / 1e6:,.0f} 百萬美元"


CSS = """
:root{--bg:#f4f2ec;--paper:#fffdf9;--ink:#1c1c1a;--ink2:#3d3c38;--mute:#77746c;--line:#dcd8cd;--rule:#1f3a5a;--acc:#1f3a5a;--soft:#eef1f5;--bar:#dfdbd0;--pos:#2d6a46;--neg:#a13d2b}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#131312;--paper:#1c1c1a;--ink:#ecebe6;--ink2:#cfcdc6;--mute:#9a978e;--line:#34332f;--rule:#8fb4dc;--acc:#8fb4dc;--soft:#232a33;--bar:#3a3934;--pos:#79c497;--neg:#e38a75}}
:root[data-theme="dark"]{--bg:#131312;--paper:#1c1c1a;--ink:#ecebe6;--ink2:#cfcdc6;--mute:#9a978e;--line:#34332f;--rule:#8fb4dc;--acc:#8fb4dc;--soft:#232a33;--bar:#3a3934;--pos:#79c497;--neg:#e38a75}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15.5px/1.85 -apple-system,"PingFang TC","Noto Sans TC","Microsoft JhengHei",sans-serif}
.paper{max-width:900px;margin:24px auto 56px;background:var(--paper);border:1px solid var(--line);padding:40px 48px 48px}
.mast{display:flex;justify-content:space-between;align-items:baseline;border-bottom:3px solid var(--rule);padding-bottom:8px;font-size:13px;color:var(--mute);letter-spacing:.04em}
.mast b{color:var(--acc);font-size:14px;letter-spacing:.08em}
.top{display:grid;grid-template-columns:1fr 250px;gap:32px;margin-top:22px}
.co{font-size:14px;color:var(--mute)}.co strong{color:var(--ink);font-size:17px;margin-right:6px}
h1{font-family:"Songti TC","Noto Serif TC",serif;font-size:27px;line-height:1.45;margin:8px 0 16px;font-weight:700}
.kp p{margin:0 0 12px;color:var(--ink2)}
.box{background:var(--soft);padding:14px 16px;font-size:13.5px;align-self:start}
.box h4{margin:0 0 8px;font-size:12.5px;color:var(--acc);letter-spacing:.06em}
.box dl{margin:0;display:grid;grid-template-columns:auto 1fr;gap:5px 10px}.box dt{color:var(--mute)}.box dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
.box .t{margin-top:10px;padding-top:8px;border-top:1px solid var(--line);color:var(--mute);font-size:12.5px;line-height:1.6}
h2{font-family:"Songti TC","Noto Serif TC",serif;font-size:20px;margin:34px 0 10px;padding-top:12px;border-top:1px solid var(--line)}
.body p{margin:0 0 12px}.body ul,.body ol{padding-left:22px;margin:6px 0 12px}
.ex{margin:18px 0 22px}.ex .cap{font-size:13.5px;font-weight:650;color:var(--acc);border-bottom:1.5px solid var(--acc);padding-bottom:4px;margin-bottom:4px}
.ex .src{font-size:12px;color:var(--mute);margin-top:6px;line-height:1.6}
table{width:100%;border-collapse:collapse;font-size:13.5px;line-height:1.6}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mute);font-weight:600;font-size:12.5px;border-bottom:1px solid var(--ink2)}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.bar{position:relative;height:6px;background:var(--bar);min-width:90px;margin-top:8px}.bar i{position:absolute;top:-4px;width:3px;height:14px;background:var(--acc)}.bar b{position:absolute;left:50%;top:-3px;width:1px;height:12px;background:var(--mute)}
.pos{color:var(--pos)}.neg{color:var(--neg)}
table.lensT td:first-child,table.lensT th:first-child{white-space:nowrap;width:7.5em}table.lensT td:nth-child(2){min-width:8.5em}
h3.lens{font-size:16.5px;margin:20px 0 6px;color:var(--acc)}
.risk h3{font-size:15.5px;margin:16px 0 4px}.risk p{margin:0 0 8px}
.app h2{font-size:17px}.app{font-size:14px}.app .body p{color:var(--ink2)}
.note{color:var(--mute);font-size:12.5px}
.empty{color:var(--mute);font-style:italic}
.disc{margin-top:36px;padding-top:12px;border-top:1px solid var(--line);font-size:12px;color:var(--mute);line-height:1.7}
@media (max-width:720px){.paper{margin:0;border:0;padding:20px 16px 36px}.top{grid-template-columns:1fr;gap:16px}h1{font-size:23px}th,td{padding:6px 4px}.bar{min-width:60px}.hide-s{display:none}}
@media print{body{background:#fff;font-size:11.5pt}.paper{margin:0;border:0;padding:0;max-width:none}h2{break-after:avoid}.ex,tr,.risk{break-inside:avoid}}
"""

SCORE_WORD = {2: "正面", 1: "偏正面", 0: "中性", -1: "偏負面", -2: "負面"}
RISK_WORD = {1: "低", 2: "偏低", 3: "中等", 4: "偏高", 5: "高"}
GROWTH = "P4_growth"


def quant_block(ticker: str, as_of: str, archs: list) -> dict | None:
    """07 量化模組：風險位置、12 個月相對報酬區間、高成長股綜合排序。只讀最近一次快照，不在這裡計算。"""
    fs = [f for f in sorted(QUANT_LIVE.glob("*.json")) if f.stem <= as_of] if QUANT_LIVE.exists() else []
    if not fs:
        return None
    S = json.loads(fs[-1].read_text())
    stale = (datetime.fromisoformat(as_of) - datetime.fromisoformat(S["as_of"])).days
    Q = {"snapshot": S["as_of"], "stale_days": stale, "n_universe": S["n_universe"], "evidence": S["evidence"],
         "family_names": S["family_names"], "covered": False}
    me = S["tickers"].get(ticker)
    if not me:
        return Q
    use_growth = GROWTH in archs
    iv = me.get("interval")
    if archs and archs[0] == GROWTH and me["type"] != GROWTH and me.get("interval_as_growth"):
        iv = me["interval_as_growth"]
    Q.update({"covered": True, "type_snapshot": me["type"], "risk": me.get("risk"), "interval": iv,
              "growth": me.get("growth") if use_growth else None})
    return Q


def _pc(x, signed=False) -> str:
    return "—" if x is None else (f"{x * 100:+.0f}%" if signed else f"{x * 100:.0f}%")


def quant_lines(Q: dict | None, arch: str) -> list:
    """給撰寫者看的白話摘要（放在 _guide，不會出現在報告）。"""
    if not Q:
        return ["尚未建立量化快照（quant/run.sh -m quant.live build）。"]
    if not Q.get("covered"):
        return [f"這檔股票不在量化模組的涵蓋範圍（美國大中小型股約 {Q['n_universe']} 檔，不含金融與不動產），沒有風險位置與排序。"]
    out = [f"快照日 {Q['snapshot']}（距分析日 {Q['stale_days']} 天）。快照日之後股價若大幅變動，股價動能與風險位置已經過時，要在正文說明。"]
    if Q["stale_days"] > 35:
        out.append("快照已超過 35 天，建議先更新：quant/run.sh -m quant.download yahoo --refresh、quant.download sec --refresh，再跑 quant.live build。")
    r, ev = Q.get("risk"), Q["evidence"]
    if r:
        lo, hi = ev["risk_quintile"]["1"], ev["risk_quintile"]["5"]
        out.append(f"風險位置：預估波動高於樣本中 {min(99, max(1, r['pctl']))}% 的股票（{RISK_WORD[r['quintile']]}，五級中第 {r['quintile']} 級；同類型中高於 {min(99, max(1, r['pctl_in_type']))}%）。"
                   f"過去一年年化波動 {_pc(r['vol12'])}。歷史上同一級的股票，{_pc(r.get('dd35_rate'))} 在一年內自高點回落 35% 以上"
                   f"（最低一級 {_pc(lo['dd35_rate'])}、最高一級 {_pc(hi['dd35_rate'])}），其後一年實現波動中位數 {_pc(r.get('fvol_median'))}。"
                   "用法：提示部位大小與下檔風險，不預測方向。")
    iv = Q.get("interval")
    if iv:
        out.append(f"未來 12 個月相對同類型中位數的報酬，八成機率落在 {_pc(iv['lo'], True)} 到 {_pc(iv['hi'], True)} 之間（歷史涵蓋率約 80%）。"
                   "區間很寬是事實，可用來說明單一公司的不確定性，不要當成目標區間。")
    g = Q.get("growth")
    if arch == GROWTH and g:
        gq, gv = ev["growth_quintile"], ev["growth_validation"]
        fam = "、".join(f"{Q['family_names'].get(k, k)} {rank_text(v)}" for k, v in g["families"].items() if v is not None)
        out.append(f"高成長股綜合排序：{g['n_peers']} 家高成長公司中{rank_text(g['pctl'])}（五級中第 {g['quintile']} 級）。分項：{fam}。"
                   + ("" if g["exact"] else "注意：快照把這家公司歸在其他類型，這個排名是把它放進高成長公司中比較的結果，估值分項只用自由現金流殖利率。"))
        me, top, bot = gq[str(g["quintile"])], gq["5"], gq["1"]
        out.append(f"歷史經驗（獨立樣本，2017–2025）：同一級的股票 {_pc(me['beat_rate'])} 在其後一年贏過同類型中位數，相對報酬中位數 {me['rel_median'] * 100:+.1f} 個百分點；"
                   f"最高一級 {_pc(top['beat_rate'])}、最低一級 {_pc(bot['beat_rate'])}。排序相關係數 {gv['ic_12m']:.2f}，{gv['years']} 年中 {gv['pos_years']} 年為正；"
                   f"但依排序建立的多空組合年化只有 {_pc(gv['ls_net_ann'])} 且統計上不顯著。用法：當作加減分，不能當結論；與質性判斷衝突時要點出來。")
        out.append("這個排序和「與同類型公司比較」那張表的八項指標評分是兩回事：前者用 26 項指標、跟全市值的高成長公司比、並只在風險與規模相近的公司間比較，"
                   "而且在沒用過的股票上驗證過；後者只跟大型股比。兩者方向不同時，以這個排序為主，並在正文說明差異來自哪些分項。")
    elif arch != GROWTH:
        out.append("這個類型沒有通過檢驗的量化排序（只有高成長型通過）。正文不要引用任何量化排序當作看多或看空的依據，只能引用風險位置與區間。")
    return out


def ex_quant(D, n) -> str:
    Q = D.get("quant") or {}
    r = Q.get("risk")
    if not Q.get("covered") or not r:
        return ""
    ev = Q["evidence"]
    lo, hi = ev["risk_quintile"]["1"], ev["risk_quintile"]["5"]
    rows = [("風險位置", f"{RISK_WORD[r['quintile']]}：預估波動高於樣本中 {min(99, max(1, r['pctl']))}% 的股票",
             f"過去一年年化波動 {_pc(r['vol12'])}" + ("" if r.get("beta") is None else f"、beta {r['beta']:.2f}")
             + ("" if r.get("mdd12") is None else f"、期間最大回撤 {_pc(r['mdd12'], True)}") + f"；在同類型公司中高於 {min(99, max(1, r['pctl_in_type']))}%"),
            ("同風險等級的歷史經驗", f"{_pc(r.get('dd35_rate'))} 在一年內自高點回落 35% 以上",
             f"其後一年實現波動中位數 {_pc(r.get('fvol_median'))}、最大回撤中位數 {_pc(r.get('mdd_median'), True)}；"
             f"風險最低一級的回落比例為 {_pc(lo['dd35_rate'])}，最高一級為 {_pc(hi['dd35_rate'])}")]
    iv = Q.get("interval")
    if iv:
        rows.append(("未來 12 個月相對同類型中位數的報酬", f"八成機率落在 {_pc(iv['lo'], True)} 至 {_pc(iv['hi'], True)} 之間",
                     "由歷史預測誤差推得；區間寬，反映單一公司的相對報酬本來就難以預測"))
    g = Q.get("growth")
    note_g = ""
    if g:
        gq, gv = ev["growth_quintile"], ev["growth_validation"]
        me, top, bot = gq[str(g["quintile"])], gq["5"], gq["1"]
        fam = "、".join(f"{Q['family_names'].get(k, k)}{rank_text(v)}" for k, v in g["families"].items() if v is not None)
        rows.append(("高成長股綜合排序" + ("" if D["arch_eff"] == GROWTH else "<span class='note'>（若視為高成長型）</span>"),
                     f"{rank_text(g['pctl'])}（{g['n_peers']} 家高成長公司）", f"分項排名：{fam}"))
        rows.append(("同排序等級的歷史經驗", f"{_pc(me['beat_rate'])} 在其後一年贏過同類型中位數",
                     f"相對報酬中位數 {me['rel_median'] * 100:+.1f} 個百分點；排序最高一級為 {_pc(top['beat_rate'])}、{top['rel_median'] * 100:+.1f} 個百分點，"
                     f"最低一級為 {_pc(bot['beat_rate'])}、{bot['rel_median'] * 100:+.1f} 個百分點"))
        note_g = (f"高成長股綜合排序由營運動能、股價動能、獲利品質、資本紀律與相對估值加權而成，並只在風險與規模相近的公司之間比較。"
                  f"在未參與模型研發的獨立樣本中，它與其後一年相對報酬的排序相關係數為 {gv['ic_12m']:.2f}，{gv['years']} 年中 {gv['pos_years']} 年為正；"
                  "但依排序建立的多空組合報酬在統計上並不顯著，宜作為輔助參考。"
                  + ("" if g["exact"] else "本公司在比較樣本中並未歸為高成長型，此排名是把它放進高成長公司中比較的結果。"))
    else:
        note_g = "除高成長型外，其他類型的量化排序都沒有通過歷史檢驗，因此這裡只提供風險資訊。"
    rv = ev["risk_validation"]
    body = "".join(f"<tr><td>{a}</td><td>{esc(b)}</td><td class='note'>{esc(c)}</td></tr>" for a, b, c in rows)
    return (f"<div class='ex'><div class='cap'>圖表 {n}：{'風險位置與量化排序' if g else '風險位置與報酬區間'}</div>"
            "<table><tr><th>項目</th><th>本公司</th><th>說明與歷史經驗</th></tr>" + body + "</table>"
            f"<div class='src'>說明：風險位置依過去波動、beta、回撤、規模與財務槓桿估計；在獨立樣本（2017–2025 年、360 檔未參與模型研發的股票）中，"
            f"它與其後一年實際波動的排序相關係數為 {rv['ic_vol']:.2f}。報酬區間實際涵蓋結果的比例約為 {_pc(ev['interval_coverage'].get('ALL'))}。{esc(note_g)}<br>"
            f"資料來源：SEC 財報（XBRL）、Yahoo Finance；資料截至 {esc(Q['snapshot'])}，比較樣本為美國大中小型股 {Q['n_universe']:,} 檔（不含金融與不動產）；本研究整理。</div></div>")


def ex_peers(D, n) -> str:
    R = D.get("rule")
    if not R:
        return ""
    stale = {x["signal"]: x["msg"] for x in (D.get("facts") or {}).get("stale", [])}
    marks, rows, notes = "①②③④", [], []
    p2 = D["arch_eff"] == "P2_distress_turn"
    for s in R["signals"]:
        p = s["pctl"]
        bar = f"<div class='bar'><b></b>{'' if p is None else f'<i style=\"left:calc({p}% - 1px)\"></i>'}</div>"
        lab = s["label"] + ("" if s["higher_better"] else "<span class='note'>（低為佳）</span>")
        if s["key"] in stale:
            mk = marks[len(notes)]
            notes.append(f"{mk} {stale[s['key']]}。")
            lab += f"<sup>{mk}</sup>"
        if p2 and s["key"] in ("acc", "ear"):
            lab += "<span class='note'>＊</span>"
        rows.append(f"<tr><td>{lab}</td><td class='num'>{fmtv(s['value'], s['fmt'])}</td><td class='num'>{fmtv(s['peer_median'], s['fmt'])}</td>"
                    f"<td class='hide-s'>{bar}</td><td class='num'>{rank_text(p)}</td></tr>")
    score, rk = score_cell(R)
    who = "比較樣本" if R.get("fallback") else "同類型"
    cap = (f"與合併樣本比較（{esc(TYPE_PLAIN.get(D['arch_eff'], ''))}同業不足 15 家，與其他家數不足的類型合併為 {R['group_n']} 家）" if R.get("fallback")
           else f"與同類型公司比較（{esc(TYPE_PLAIN.get(D['arch_eff'], ''))}，{R['group_n']} 家）")
    how = "綜合評分只採用標示＊的兩項指標。" if p2 else "綜合評分為八項指標排名的平均。"
    return (f"<div class='ex'><div class='cap'>圖表 {n}：{cap}</div>"
            f"<table><tr><th>指標</th><th class='num'>本公司</th><th class='num'>{who}中位數</th><th class='hide-s'>相對位置（右側較佳）</th><th class='num'>排名</th></tr>"
            + "".join(rows) + f"<tr><td><strong>綜合評分</strong>（−2 至 +2）</td><td class='num'><strong>{score}</strong></td><td></td><td class='hide-s'></td>"
            f"<td class='num'>{rk}</td></tr></table>"
            f"<div class='src'>說明：排名已依指標方向調整，「前 10%」代表在{who}中屬於最有利的一成。{how}{esc(reliability_text(D))}"
            + ("<br>" + esc(" ".join(notes)) if notes else "") + "<br>"
            f"資料來源：SEC 財報（XBRL）、Yahoo Finance；比較基準為 {esc(R['peers_date'])} 的美國大型股樣本；本研究整理。</div></div>")


def ex_events(D, n) -> str:
    ET = D.get("events") or []
    if not ET:
        return ""
    lenses = D.get("_active") if D.get("_active") is not None else (D.get("lenses") or [])
    if lenses:
        ev_by = {L["arch"]: {e["event"]: e for e in L["events"]} for L in lenses}
        head = "".join(f"<th class='num'>視為{esc(TYPE_PLAIN.get(L['arch'], L['arch']))}</th>" for L in lenses)
        rows = []
        for e in ET:
            cells = ""
            for L in lenses:
                x = ev_by[L["arch"]].get(e["event"]) or {}
                weak = x.get("med_type") is not None and (not x.get("consistent") or (x.get("n_type") or 0) < 100 or abs(x["med_type"]) < 0.03)
                cells += f"<td class='num'>{'—' if x.get('med_type') is None else format(x['med_type'] * 100, '+.1f') + ('†' if weak else '')}</td>"
            ma = "—" if e["med_all"] is None else f"{e['med_all'] * 100:+.1f}"
            rows.append(f"<tr><td>{esc(EVENT_PLAIN.get(e['event'], e['event']))}</td>{cells}<td class='num'>{ma}</td></tr>")
        return (f"<div class='ex'><div class='cap'>圖表 {n}：同一個財務訊號，在不同觀點下的歷史經驗</div>"
                f"<table><tr><th>訊號</th>{head}<th class='num'>所有公司</th></tr>" + "".join(rows) + "</table>"
                "<div class='src'>說明：數字為訊號出現後 12 個月、相對同期全體樣本中位數的報酬中位數（百分點），樣本期間 2014–2025 年。"
                "標示 † 的數字證據較弱（樣本少於 100、幅度小於 3 個百分點，或 2014–19 與 2020–25 兩段期間方向不一致），只能當作參考。"
                "同一訊號在不同類型的公司身上，歷史上的後續表現可以方向相反，這是需要先判斷屬性的原因。資料來源：SEC、Yahoo Finance；本研究整理。</div></div>")
    rows = []
    for e in ET:
        mt = "—" if e["med_type"] is None else f"{e['med_type'] * 100:+.1f}"
        ma = "—" if e["med_all"] is None else f"{e['med_all'] * 100:+.1f}"
        cons = "—" if e["consistent"] is None else ("一致" if e["consistent"] else "不一致")
        rows.append(f"<tr><td>{esc(EVENT_PLAIN.get(e['event'], e['event']))}</td><td class='num'>{mt}</td><td class='num'>{ma}</td><td class='num'>{e['n_type'] or '—'}</td><td class='num'>{cons}</td></tr>")
    return (f"<div class='ex'><div class='cap'>圖表 {n}：近期出現的財務訊號與歷史經驗</div>"
            "<table><tr><th>訊號</th><th class='num'>同類型公司<br>後續表現</th><th class='num'>所有公司<br>後續表現</th><th class='num'>樣本數</th><th class='num'>前後期<br>方向</th></tr>"
            + "".join(rows) + "</table><div class='src'>說明：後續表現為訊號出現後 12 個月、相對同期全體樣本中位數的報酬中位數（百分點），樣本期間 2014–2025 年；"
            "「前後期方向」比較 2014–19 與 2020–25 兩段期間是否同向，不一致者參考價值較低。資料來源：SEC、Yahoo Finance；本研究整理。</div></div>")


def primary_basis(D) -> str:
    d = D["classification"]["dims"]
    parts = []
    for k, nm in (("stage", "生命週期"), ("cycle", "景氣敏感度"), ("pricing", "定價權"), ("capital", "資本結構")):
        lab = (d.get(k) or {}).get("label")
        if lab:
            parts.append(f"{nm}：{LABEL_BY_DIM.get(k, {}).get(lab) or LABEL_NAME.get(lab, lab)}")
    return "、".join(parts)


def quant_phrase(L) -> str:
    sc, rk = score_cell(L.get("rule") or {})
    return sc if rk == "—" else f"{sc}，同類型{rk}"


def active_lenses(D: dict, J: dict | None) -> tuple:
    """(採用的觀點, 曾考慮但不採用的觀點)。研究者在 judgment.yaml 的 lens 填了 dismiss_reason 就不展開。"""
    jl = {x.get("arch"): x for x in (J or {}).get("lenses") or []}
    act, dis = [], []
    for L in D.get("lenses") or []:
        why = (jl.get(L["arch"]) or {}).get("dismiss_reason")
        if why and L["role"] != "primary":
            dis.append((L, why))
        else:
            act.append(L)
    return (act if len(act) > 1 else []), dis


def ex_lenses(D, J, n) -> str:
    lenses, _ = active_lenses(D, J)
    if len(lenses) < 2:
        return ""
    jl = {x.get("arch"): x for x in (J or {}).get("lenses") or []}
    rows = []
    for L in lenses:
        j = jl.get(L["arch"], {})
        role = {"primary": "分類程式的主要判定", "alternative": "分類資料也支持", "analyst": "研究者補充"}.get(L["role"], "")
        rows.append(f"<tr><td><strong>{esc(TYPE_PLAIN.get(L['arch'], L['arch']))}</strong><div class='note' style='white-space:normal'>{role}</div></td>"
                    f"<td class='num'>{esc(quant_phrase(L))}</td>"
                    f"<td>{inline(j.get('conclusion')) or '<span class=\"empty\">尚未撰寫</span>'}</td></tr>")
    return (f"<div class='ex'><div class='cap'>圖表 {n}：你怎麼看待這家公司，會得到不同的分析結論</div>"
            "<table class='lensT'><tr><th>視為</th><th class='num'>量化評分<br>（−2 至 +2）</th><th>此觀點下的結論</th></tr>"
            + "".join(rows) + "</table><div class='src'>說明：量化評分是公司在該類型同業中的排名，各觀點的比較對象不同，因此分數不能直接相比。"
            "標示「僅供比較」或「不採用」的類型，是因為這項評分在該類型沒有通過換樣本的檢驗，不能當作判斷依據。"
            "資料來源：SEC 財報（XBRL）、Yahoo Finance；本研究整理。</div></div>")


def render(D: dict, J: dict | None) -> str:
    J = J or {}
    C = D["classification"]
    R = D.get("rule") or {}
    arch = J.get("arch_override") or D["arch_eff"]
    tp = TYPE_PLAIN.get(arch, arch)
    out = [f"<!doctype html><html lang='zh-Hant'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
           f"<title>{esc(D['ticker'])} 個股研究</title><style>{CSS}</style></head><body><div class='paper'>"]
    out.append(f"<div class='mast'><b>個股研究</b><span>{esc(D['as_of'])}</span></div>")
    # 標頭與摘要框
    S = R.get("S_rule")
    act, dismissed = active_lenses(D, J)
    D = {**D, "_active": act}
    box = [("股價", "—" if D.get("price") is None else f"{D['price']:,.2f} 美元"), ("市值", money((R.get("raw") or {}).get("mcap"))), ("公司類型", tp)]
    qg = (D.get("quant") or {}).get("growth")
    if qg and D["arch_eff"] == GROWTH:  # 高成長型：以經獨立樣本驗證的綜合排序為主，八項指標評分為輔
        box.append(("高成長股綜合排序", f"{rank_text(qg['pctl'])}（{qg['n_peers']} 家）"))
    sc, rk = score_cell(R)
    box.append(("八項指標評分", sc if rk == "—" else f"{sc}，{rk}"))
    qr = (D.get("quant") or {}).get("risk")
    if qr:
        box.append(("風險位置", f"{RISK_WORD[qr['quintile']]}（高於 {min(99, max(1, qr['pctl']))}% 的股票）"))
    box.append(("資料截至", D["data_cutoff"]))
    if J.get("review_date"):
        box.append(("下次檢視", J["review_date"]))
    title = J.get("title") or "（研究結論尚未撰寫）"
    out.append("<div class='top'><div>")
    out.append(f"<div class='co'><strong>{esc(C.get('name') or D['ticker'])}</strong>{esc(D['ticker'])}　·　{esc(C.get('industry') or '')}</div>")
    out.append(f"<h1>{esc(title)}</h1>")
    if J.get("analyst"):
        out.append(f"<div class='note' style='margin:-8px 0 14px'>研究：{esc(J['analyst'])}</div>")
    kp = J.get("key_points") or []
    out.append("<div class='kp'>" + ("".join(f"<p>{inline(x)}</p>" for x in kp) if kp else "<p class='empty'>研究要點尚未撰寫。</p>") + "</div>")
    out.append("</div><aside class='box'><h4>基本資料</h4><dl>" + "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in box) + "</dl>"
               f"<div class='t'>{esc(tp)}：{esc(TYPE_DESC.get(arch, ''))}。"
               + (("<br>屬性不易單一歸類，亦可視為" + "、".join(TYPE_PLAIN.get(L["arch"], L["arch"]) for L in act if L["arch"] != D["arch_eff"])
                   + "，見「如何看待這家公司的屬性」。") if len(act) > 1 else "")
               + "</div></aside></div>")
    # 正文
    exhibits = {"peers": ex_peers, "quant": ex_quant, "events": ex_events, "lenses": lambda D_, n_: ex_lenses(D_, J, n_)}
    used, n = set(), [0]

    def put(key):
        if key in used or key not in exhibits:
            return ""
        h = exhibits[key](D, n[0] + 1)
        if h:
            n[0] += 1
            used.add(key)
        return h
    lenses = act
    if len(lenses) > 1:
        av = J.get("attribute_view") or {}
        jl = {x.get("arch"): x for x in J.get("lenses") or []}
        out.append("<h2>如何看待這家公司的屬性</h2>")
        out.append(f"<div class='body'>{md(av.get('intro')) if av.get('intro') else '<p class=\"empty\">尚未撰寫。</p>'}</div>")
        out.append(put("lenses"))
        for L in lenses:
            j = jl.get(L["arch"], {})
            nm = TYPE_PLAIN.get(L["arch"], L["arch"])
            out.append(f"<h3 class='lens'>若視為{esc(nm)}</h3><div class='body'>")
            why = L["support"] or ([f"分類程式的主要判定（{primary_basis(D)}）"] if L["role"] == "primary" else [])
            out.append(f"<p class='note'>成立的依據：{esc('；'.join(why))}。<br>{esc(TYPE_PLAIN.get(L['arch'], ''))}：{esc(TYPE_DESC.get(L['arch'], ''))}；此觀點下的核心問題是「{esc(L['main_question'])}」</p>")
            for k in ("premise", "findings"):
                if j.get(k):
                    out.append(md(j[k]))
            if j.get("watch"):
                out.append(f"<p><strong>此觀點下要觀察：</strong>{inline(j['watch'])}</p>")
            out.append("</div>")
        if av.get("how_to_decide"):
            out.append(f"<h3 class='lens'>如何判斷該採哪個觀點</h3><div class='body'>{md(av['how_to_decide'])}</div>")
        if dismissed:
            out.append("<div class='body'><p class='note'>曾考慮但不採用的觀點："
                       + "".join(f"{esc(TYPE_PLAIN.get(L['arch'], L['arch']))}（{inline(why)}）" for L, why in dismissed) + "</p></div>")
    for sec in J.get("sections") or []:
        if not (sec.get("heading") or sec.get("body")):
            continue
        out.append(f"<h2>{esc(sec.get('heading'))}</h2><div class='body'>{md(sec.get('body'))}</div>")
        for k in sec.get("exhibits") or []:
            out.append(put(k))
    if not J.get("sections") or not any(s.get("body") for s in J.get("sections") or []):
        out.append("<h2>量化指標</h2>")
    for k in exhibits:  # 正文沒有引用的圖表放在正文最後
        out.append(put(k))
    # 風險
    if J.get("risks"):
        out.append("<h2>主要風險</h2><div class='risk'>")
        for r in J["risks"]:
            out.append(f"<h3>{esc(r.get('title'))}</h3><p>{inline(r.get('body'))}</p>")
        out.append("</div>")
    # 觀察重點
    if J.get("monitoring"):
        out.append(f"<h2>後續觀察重點</h2><div class='ex'><div class='cap'>圖表 {n[0] + 1}：追蹤清單</div><table><tr><th>觀察項目</th><th>為何重要</th><th>需要警覺的情況</th><th class='num'>時點</th></tr>")
        n[0] += 1
        out += [f"<tr><td>{inline(m.get('item'))}</td><td>{inline(m.get('why'))}</td><td>{inline(m.get('threshold'))}</td><td class='num'>{esc(m.get('timing'))}</td></tr>" for m in J["monitoring"]]
        out.append("</table></div>")
    if J.get("view_change"):
        out.append("<h2>什麼情況下需要重新評估</h2><div class='body'><ul>" + "".join(f"<li>{inline(x)}</li>" for x in J["view_change"]) + "</ul></div>")
    if J.get("open_questions"):
        out.append("<h2>尚待釐清的問題</h2><div class='body'><ul>" + "".join(f"<li>{inline(x)}</li>" for x in J["open_questions"]) + "</ul></div>")
    # 附錄
    out.append("<div class='app'>")
    out.append("<h2>附錄一　公司類型的判定依據</h2><div class='body'>"
               f"<p>本研究先依公司的景氣敏感度、成長階段、定價能力與財務結構等面向判定公司類型，再依類型決定分析重點與比較對象。"
               f"本公司判定為{esc(TYPE_PLAIN.get(D['arch_eff'], ''))}"
               + ("，但分類資料同時支持其他看法，本報告分別分析" if len(act) > 1 else
                  ("；分類資料另指向" + "、".join(f"{TYPE_PLAIN.get(L['arch'], L['arch'])}（未採用：{inline(why)}）" for L, why in dismissed) if dismissed
                   else "，各面向的信心足夠，且近三年分類穩定，未列入備選觀點"))
               + (f"；研究人員調整為{esc(tp)}，理由：{inline(J.get('arch_override_reason'))}" if J.get("arch_override") else "")
               + "。下表為各面向的判定結果與依據，信心較低的項目以紅字標示。</p></div>")
    rows = []
    for k, v in C["dims"].items():
        if k in ("instrument", "factor"):
            continue
        conf = v.get("conf")
        cw = "—" if conf is None else ("高" if conf >= 0.8 else ("中" if conf >= 0.6 else "低"))
        lab = "、".join(LABEL_BY_DIM.get(k, {}).get(x) or LABEL_NAME.get(x, x) for x in str(v.get("label") or "—").split("、"))
        rows.append(f"<tr><td>{esc(DIM_NAME.get(k, k))}</td><td>{esc(lab)}</td><td class='num{' neg' if cw == '低' else ''}'>{cw}</td><td class='note'>{esc(v.get('why'))}</td></tr>")
    out.append("<table><tr><th>面向</th><th>判定</th><th class='num'>信心</th><th>依據</th></tr>" + "".join(rows) + "</table>")
    fc = J.get("factor_checklist") or {}
    if any((f or {}).get("note") for f in fc.values()):
        rf = D.get("red_flags")
        out.append("<h2>附錄二　分析面向檢核</h2><div class='body'><p>會計與存活檢查："
                   + ("程式偵測到下列項目，處理方式見正文與下表：" + "；".join(esc(x) for x in rf) + "。" if rf
                      else "程式未偵測到財報重編、延遲申報、更換會計師、繼續經營疑慮、現金轉換偏低或槓桿過高等紅旗。")
                   + "</p></div><table><tr><th>面向</th><th>判斷</th><th>說明</th></tr>")
        for q, f in fc.items():
            if not f.get("note"):
                continue
            sc = f.get("score")
            w = "—" if sc is None else SCORE_WORD.get(int(sc), "")
            cls = "" if sc is None or sc == 0 else (" pos" if sc > 0 else " neg")
            out.append(f"<tr><td style='white-space:nowrap'>{esc(f.get('name') or FACTOR.get(q))}</td><td class='num{cls}'>{w}</td><td>{inline(f.get('note'))}</td></tr>")
        out.append("</table>")
    src = J.get("sources") or []
    if src:
        out.append(f"<h2>附錄{'三' if any((f or {}).get('note') for f in fc.values()) else '二'}　資料來源</h2><div class='body'><ol>")
        for s_ in src:
            lab = esc(s_.get("label"))
            if s_.get("url"):
                lab = f"<a href='{esc(s_['url'])}'>{lab}</a>"
            out.append(f"<li>{lab}{'（' + esc(s_.get('date')) + '）' if s_.get('date') else ''}</li>")
        out.append("</ol></div>")
    out.append("</div>")
    out.append("<div class='disc'>本報告為研究用途，目的在整理分析重點與後續觀察方向，不構成投資建議，亦不對股價作出預測。"
               "財務資料取自 SEC 申報文件與公開市場資料，量化評分方法與歷史檢驗結果見 DecisionNote 研究文件。"
               + (f"同業比較基準建立於 {esc((D.get('rule') or {}).get('peers_date'))}，距分析日已 {D['peers_age_days']} 天，排名僅供參考。" if (D.get("peers_age_days") or 0) > 100 else "")
               + (f"風險位置與量化排序的資料截至 {esc(D['quant']['snapshot'])}，距分析日 {D['quant']['stale_days']} 天。" if (D.get("quant") or {}).get("stale_days", 0) > 35 else "")
               + f"報告產生時間：{esc(datetime.now().isoformat(timespec='minutes'))}。</div>")
    out.append("</div></body></html>")
    return "\n".join(out)


# ---------------------------------------------------------------- 主程式
def build(a) -> Path:
    import pandas as pd
    from classifier import data_sec as S
    from . import factors as F
    from . import pit
    t = a.ticker
    out = REPORTS / f"{t}_{a.date}"
    out.mkdir(parents=True, exist_ok=True)
    print(f"1/4 分類 {t}", flush=True)
    c, ctx = classify_live(t, a.refresh)
    G = c["gates"]
    gate_flags = []
    if G.get("G2_financial"):
        gate_flags.append("金融業（G2）")
    if G.get("G3_data_insufficient"):
        gate_flags.append("資料不足（G3）")
    if G.get("G4_untradable"):
        gate_flags.append("流動性不足（G4）")
    if G.get("G5_accounting_red_flag"):
        gate_flags.append("會計紅旗（G5）")
    if G.get("G1_instrument") not in (None, "stock"):
        gate_flags.append(f"非一般股票：{G.get('G1_instrument')}")
    arch = "G2" if G.get("G2_financial") else (c.get("archetype") or {}).get("id")
    dims = {k: v for k, v in c["dims"].items() if isinstance(v, dict) and ("label" in v or "labels" in v)}
    for v in dims.values():
        if "labels" in v:
            v["label"] = "、".join(v.get("labels") or []) or "—"
    C = {"name": c.get("name"), "industry": c.get("industry"), "arch": arch, "arch_why": (c.get("archetype") or {}).get("why"),
         "mode": (c.get("mode") or {}).get("id"), "mode_why": (c.get("mode") or {}).get("why"),
         "overlays_ids": [o["id"] for o in c.get("overlays") or []], "overlay_candidates": c.get("overlay_candidates") or [],
         "gate_flags": gate_flags, "dims": dims, "axes": c.get("axes") or {}}
    D = {"ticker": t, "as_of": a.date, "classification": C, "arch_eff": arch or "P5_cyclical",
         "main_question": main_question(arch or "P8_mature_value")}
    if not arch:
        D["arch_eff"] = "P8_mature_value"
        D["rule_skip"] = "分類程式沒有給出主原型（多半是資料不足），規則層不計算。"
    print("2/4 規則層（同業快照）", flush=True)
    cik = S.ticker_to_cik(t)
    freshen(t, cik, a.date, a.refresh)
    spy = pit.prices("SPY")
    D["data_cutoff"] = str(spy.index[spy.index <= pd.Timestamp(a.date)][-1].date())
    try:
        rc = pit.raw_close(t)
        D["price"] = float(rc[rc.index <= pd.Timestamp(a.date)].iloc[-1])
    except Exception:  # noqa: BLE001
        D["price"] = None
    snap = peers = None
    if arch == "G2":
        D["rule_skip"] = "金融業另立規則（06 §4.3 G2），規則層未回測，不給分。"
    elif arch and not cik:
        D["rule_skip"] = "找不到 SEC CIK（可能不是在美國申報的公司），規則層無法計算。"
    elif arch:
        peers = peers_full(a.peers)
        snap = F.snapshot(t, cik, a.date)
        if snap.get("mcap") is None or snap.get("g") is None and snap.get("ep") is None:
            D["rule_skip"] = "SEC XBRL 財報資料不足（可能用 IFRS 申報或剛上市），規則層無法計算。"
        else:
            D["rule"] = rule_layer(t, snap, arch, peers, a.peers)
            D["events"] = event_table(arch, D["rule"]["events"])
    D["facts"] = facts_block(cik, a.date, snap) if snap else {"stale": []}
    D["recent"] = recent_block(t, cik, a.date)
    D["red_flags"] = red_flags(D, ctx[0])
    D["peers_age_days"] = (pd.Timestamp(a.date) - pd.Timestamp(a.peers)).days
    D["lenses"] = []
    if arch and arch != "G2":
        pit_now = None
        if peers is not None and (peers["ticker"] == t).any():
            pit_now = peers.loc[peers["ticker"] == t, "arch"].iloc[0]
        lens = build_lenses(arch, arch_alternatives(*ctx, arch), arch_history(t), pit_now)
        old = out / "data.json"
        prev = json.loads(old.read_text()).get("lenses", []) if old.exists() else []
        for x in prev:  # 研究者先前補充的觀點，重跑時保留
            if x.get("role") != "analyst" and not any(str(z).startswith("研究者判斷") for z in x.get("support") or []):
                continue
            mine = [z for z in x.get("support") or [] if str(z).startswith("研究者判斷")] or ["研究者判斷"]
            hit = next((y for y in lens if y["arch"] == x["arch"]), None)
            if hit is None:
                lens.append({"arch": x["arch"], "role": "analyst", "support": mine})
            elif hit["role"] != "primary":
                hit["support"] += [z for z in mine if z not in hit["support"]]
        for spec in a.add_lens:
            la, _, why = spec.partition(":")
            if la not in TYPE_PLAIN or la == "G2":
                continue
            sup = f"研究者判斷：{why.strip()}" if why.strip() else "研究者判斷"
            hit = next((y for y in lens if y["arch"] == la), None)
            if hit is None:
                lens.append({"arch": la, "role": "analyst", "support": [sup]})
            elif hit["role"] != "primary" and sup not in hit["support"]:
                hit["support"].insert(0, sup)
        for x in lens:
            L = {"arch": x["arch"], "role": x["role"], "support": x["support"], "main_question": main_question(x["arch"]),
                 "reliability": reliability_row(x["arch"]), "rule": None, "events": []}
            if x["arch"] == arch:
                L["rule"], L["events"] = D.get("rule"), D.get("events") or []
            elif snap is not None and D.get("rule"):
                L["rule"] = rule_layer(t, snap, x["arch"], peers, a.peers)
                L["events"] = event_table(x["arch"], L["rule"]["events"])
            D["lenses"].append(L)
        if len(D["lenses"]) == 1:
            D["lenses"] = []
    D["reliability"] = reliability_row(D["arch_eff"]) if arch != "G2" else {"status": "未回測"}
    D["quant"] = quant_block(t, a.date, [D["arch_eff"]] + [x["arch"] for x in D["lenses"] if x["arch"] != D["arch_eff"]])
    if D["quant"] and D["quant"].get("stale_days", 0) > 35:
        print(f"提醒：量化快照是 {D['quant']['snapshot']}（{D['quant']['stale_days']} 天前），建議先更新 quant.live build", flush=True)
    (out / "data.json").write_text(json.dumps(D, ensure_ascii=False, indent=1, default=str))
    print("3/4 判讀範本", flush=True)
    jp = out / "judgment.yaml"
    if not jp.exists():
        import yaml
        jp.write_text(yaml.safe_dump(judgment_template(D), allow_unicode=True, sort_keys=False, width=200))
    sync_lenses(jp, D)
    print("4/4 報告", flush=True)
    return write_report(out)


def write_report(out: Path) -> Path:
    import yaml
    D = json.loads((out / "data.json").read_text())
    J = yaml.safe_load((out / "judgment.yaml").read_text()) if (out / "judgment.yaml").exists() else None
    p = out / "report.html"
    p.write_text(render(D, J))
    if J and J.get("title"):
        log_report(D, J)
    return p


def log_report(D: dict, J: dict) -> None:
    """reports/ledger.jsonl：每份報告一筆（同一檔同一天覆寫）。報告不做預測，但留下當時的類型、觀點與各面向判斷，日後可以檢查分析框架有沒有幫助。"""
    act, dis = active_lenses(D, J)
    jl = {x.get("arch"): x for x in J.get("lenses") or []}
    R = D.get("rule") or {}
    fc = {q: f.get("score") for q, f in (J.get("factor_checklist") or {}).items() if f.get("score") is not None}
    rec = {"ticker": D["ticker"], "as_of": D["as_of"], "data_cutoff": D.get("data_cutoff"), "price": D.get("price"),
           "type": D["arch_eff"], "type_override": J.get("arch_override"), "score_status": R.get("status"), "score": R.get("S_rule"),
           "growth_rank": ((D.get("quant") or {}).get("growth") or {}).get("pctl") if D["arch_eff"] == GROWTH else None,
           "risk_quintile": ((D.get("quant") or {}).get("risk") or {}).get("quintile"),
           "lenses": [{"type": L["arch"], "role": L["role"], "conclusion": (jl.get(L["arch"]) or {}).get("conclusion")} for L in act],
           "dismissed": [L["arch"] for L, _ in dis], "checklist": fc,
           "checklist_mean": round(sum(fc.values()) / len(fc), 2) if fc else None, "red_flags": len(D.get("red_flags") or []),
           "title": J.get("title"), "review_date": J.get("review_date"), "logged_at": datetime.now().isoformat(timespec="minutes")}
    f = REPORTS / "ledger.jsonl"
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []
    rows = [r for r in rows if not (r["ticker"] == rec["ticker"] and r["as_of"] == rec["as_of"])] + [rec]
    f.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in sorted(rows, key=lambda r: (r["as_of"], r["ticker"]))) + "\n")


def track() -> None:
    """列出每份報告之後的股價與相對大盤表現（python3 -m qmodel.analyze --track）。"""
    import yfinance as yf
    f = REPORTS / "ledger.jsonl"
    if not f.exists():
        sys.exit("還沒有任何報告紀錄")
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    start = min(r["data_cutoff"] or r["as_of"] for r in rows)
    px = yf.download(sorted({r["ticker"] for r in rows} | {"SPY"}), start=start, auto_adjust=True, progress=False)["Close"]
    print(f"{'報告日':10} {'代號':6} {'類型':22} {'檢核平均':>6} {'當時股價':>9} {'最新':>9} {'報酬':>7} {'相對大盤':>7}  觀點")
    for r in rows:
        d0 = r["data_cutoff"] or r["as_of"]
        try:
            a, b = px[r["ticker"]].dropna(), px["SPY"].dropna()
            a, b = a[a.index >= d0], b[b.index >= d0]
            ret, rel = a.iloc[-1] / a.iloc[0] - 1, a.iloc[-1] / a.iloc[0] - b.iloc[-1] / b.iloc[0]
            tail = f"{a.iloc[-1]:9.2f} {ret * 100:+6.1f}% {rel * 100:+6.1f}%"
        except Exception:  # noqa: BLE001
            tail = f"{'—':>9} {'—':>7} {'—':>7}"
        cm = "—" if r.get("checklist_mean") is None else f"{r['checklist_mean']:+.2f}"
        print(f"{r['as_of']:10} {r['ticker']:6} {r['type']:22} {cm:>6} {r['price'] or 0:9.2f} {tail}  {'／'.join(x['type'][:2] for x in r['lenses']) or '單一'}")


def to_pdf(html_path: Path) -> Path | None:
    import shutil
    import subprocess
    chrome = next((c for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                               shutil.which("google-chrome"), shutil.which("chromium")) if c and Path(c).exists()), None)
    if not chrome:
        print("找不到 Chrome，略過 PDF（可用瀏覽器開啟 report.html 後列印成 PDF）")
        return None
    pdf = html_path.with_suffix(".pdf")
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}",
                    html_path.resolve().as_uri()], check=False, capture_output=True, timeout=120)
    return pdf if pdf.exists() else None


def main():
    warnings.filterwarnings("ignore")
    a = _early_args()
    if a.track:
        return track()
    if a.render:
        dirs = sorted(REPORTS.glob(f"{a.ticker}_*")) if not a.date or not (REPORTS / f"{a.ticker}_{a.date}").exists() else [REPORTS / f"{a.ticker}_{a.date}"]
        dirs = [d for d in dirs if (d / "data.json").exists()]
        if not dirs:
            sys.exit(f"找不到 {a.ticker} 的分析資料，先跑 python3 -m qmodel.analyze {a.ticker}")
        p = write_report(dirs[-1])
    else:
        p = build(a)
    print("報告：", p)
    if a.pdf:
        q = to_pdf(p)
        if q:
            print("PDF：", q)


if __name__ == "__main__":
    main()
