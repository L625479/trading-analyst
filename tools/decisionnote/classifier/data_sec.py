"""SEC EDGAR 資料抓取：代號→CIK、XBRL 年度財報序列、申報清單、最新 10-K 文字訊號。

所有結果快取在 classifier/.cache/。SEC 要求 User-Agent 含聯絡資訊，
請以環境變數 SEC_USER_AGENT 設定，例如 "YourName your@email.com"。
"""
from __future__ import annotations

import html as htmllib
import json
import os
import re
import time
from datetime import date, datetime
from pathlib import Path

import requests

CACHE = Path(__file__).resolve().parent / ".cache"
CACHE.mkdir(exist_ok=True)
UA = os.environ.get("SEC_USER_AGENT", "DecisionNote-research contact@example.com")
_last = [0.0]


def _get(url: str, as_json: bool = True):
    for attempt in range(5):
        wait = 0.12 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip, deflate"}, timeout=90)
        _last[0] = time.time()
        if r.status_code == 200:
            return r.json() if as_json else r.text
        if r.status_code in (429, 500, 502, 503):
            time.sleep(2 * (attempt + 1))
            continue
        r.raise_for_status()
    r.raise_for_status()


def _cached(name: str, builder, refresh: bool = False):
    p = CACHE / name
    if p.exists() and not refresh:
        return json.loads(p.read_text())
    obj = builder()
    p.write_text(json.dumps(obj, ensure_ascii=False))
    return obj


# ---------------------------------------------------------------- ticker map
# 代號對應到新成立、尚無 10-K 的控股公司時，改用營運主體的 CIK（2026-11 發現 XOM 對應到 ExxonMobil Holdings Corp）
CIK_OVERRIDES = {"XOM": 34088}


def ticker_to_cik(ticker: str, refresh: bool = False) -> int | None:
    if ticker.upper() in CIK_OVERRIDES:
        return CIK_OVERRIDES[ticker.upper()]
    m = _cached("company_tickers.json", lambda: _get("https://www.sec.gov/files/company_tickers.json"), refresh)
    t = ticker.upper().replace(".", "-")
    for row in m.values():
        if row["ticker"].upper() == t:
            return int(row["cik_str"])
    return None


# ---------------------------------------------------------------- submissions
def submissions(cik: int, refresh: bool = False) -> dict:
    def build():
        d = _get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
        r = d["filings"]["recent"]
        rows = [
            {"form": r["form"][i], "date": r["filingDate"][i], "items": r.get("items", [""] * len(r["form"]))[i],
             "acc": r["accessionNumber"][i], "doc": r["primaryDocument"][i]}
            for i in range(len(r["form"]))
        ]
        return {"cik": cik, "name": d.get("name"), "sic": d.get("sic"), "sicDescription": d.get("sicDescription"),
                "fiscalYearEnd": d.get("fiscalYearEnd"), "filings": rows}
    return _cached(f"sub_{cik}.json", build, refresh)


# ---------------------------------------------------------------- XBRL facts
DURATION = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet", "SalesRevenueServicesNet"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfServices"],
    "gross_profit": ["GrossProfit"],
    "op_income": ["OperatingIncomeLoss"],
    "pretax": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "icf": ["NetCashProvidedByUsedInInvestingActivities", "NetCashProvidedByUsedInInvestingActivitiesContinuingOperations"],
    "fin_cf": ["NetCashProvidedByUsedInFinancingActivities", "NetCashProvidedByUsedInFinancingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "dna": ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
            "DepreciationAndAmortization", "Depreciation"],
    "interest": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt", "InterestAndDebtExpense"],
    "dividends": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock", "PaymentsOfOrdinaryDividends",
                  "DividendsCommonStockCash", "DividendsCommonStock"],
    "amortization": ["AmortizationOfIntangibleAssets", "AmortizationOfAcquisitionCostsAndIntangibleAssets"],
    # 減損分散在多個標籤，metrics.py 取 max(合併標籤, 商譽+無形資產, 其他資產減損)，避免重複計算
    "impairment": ["GoodwillAndIntangibleAssetImpairment"],
    "imp_goodwill": ["GoodwillImpairmentLoss"],
    "imp_intangible": ["ImpairmentOfIntangibleAssetsExcludingGoodwill", "ImpairmentOfIntangibleAssetsIndefinitelivedExcludingGoodwill",
                       "ImpairmentOfIntangibleAssetsFinitelived"],
    "imp_other": ["AssetImpairmentCharges", "ImpairmentOfLongLivedAssetsHeldForUse"],
    "buyback": ["PaymentsForRepurchaseOfCommonStock"],
    "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "shares_diluted": ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
                       "WeightedAverageNumberOfSharesOutstandingBasic"],
}
INSTANT = {
    "assets": ["Assets"],
    "assets_current": ["AssetsCurrent"],
    "liabilities": ["Liabilities"],
    "liabilities_current": ["LiabilitiesCurrent"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "retained": ["RetainedEarningsAccumulatedDeficit"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "st_inv": ["ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent", "MarketableSecuritiesCurrent",
               "DebtSecuritiesCurrent", "AvailableForSaleSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecurities"],
    "goodwill": ["Goodwill"],
    "intangibles": ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"],
    "ppe": ["PublicUtilitiesPropertyPlantAndEquipmentNet", "PropertyPlantAndEquipmentNet",
            "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization"],
    "receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
    "ltd": ["LongTermDebt", "DebtLongtermAndShorttermCombinedAmount", "LongTermNotesAndLoans", "LongTermNotesPayable"],
    "ltd_noncurrent": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
    "ltd_current": ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    "st_borrow": ["ShortTermBorrowings", "CommercialPaper"],
    "op_lease": ["OperatingLeaseLiability"],
    "rpo": ["RevenueRemainingPerformanceObligation"],
}


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _pick(facts: dict, tags: list[str], instant: bool, as_of: str) -> dict[str, float]:
    """回傳 {期末日: 值}，同一期末日取最晚（但不晚於 as_of）申報的數字；多個 tag 依優先序補位。"""
    out: dict[str, tuple[str, float]] = {}
    for tag in tags:
        node = facts.get(tag)
        if not node:
            continue
        units = node["units"].get("USD") or node["units"].get("shares")
        if not units:
            continue
        cand: dict[str, tuple[str, float]] = {}
        for f in units:
            if not str(f.get("form", "")).startswith("10-K") or f.get("filed", "9999") > as_of:
                continue
            if instant:
                if "start" in f:
                    continue
            else:
                if "start" not in f or not (340 <= _days(f["start"], f["end"]) <= 390):
                    continue
            prev = cand.get(f["end"])
            if prev is None or f["filed"] > prev[0]:
                cand[f["end"]] = (f["filed"], float(f["val"]))
        for end, v in cand.items():
            out.setdefault(end, v)  # 優先序較高的 tag 先放，後面的不覆蓋
    return {k: v[1] for k, v in out.items()}


def annual_facts(cik: int, as_of: str | None = None, refresh: bool = False) -> dict:
    """年度財報序列：{'fy_ends': [...], 'series': {concept: {end: val}}}，只保留年度期末日。"""
    as_of = as_of or date.today().isoformat()

    def build():
        try:
            d = _get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
        except requests.HTTPError:
            return {"fy_ends": [], "series": {}, "taxonomy": None}
        facts = d.get("facts", {}).get("us-gaap")
        if not facts:
            return {"fy_ends": [], "series": {}, "taxonomy": ",".join(d.get("facts", {}).keys())}
        series = {k: _pick(facts, v, False, as_of) for k, v in DURATION.items()}
        ends = set()
        for k in ("revenue", "op_income", "ocf", "net_income"):
            ends |= set(series[k].keys())
        fy_ends = sorted(ends)
        inst = {k: _pick(facts, v, True, as_of) for k, v in INSTANT.items()}
        for k, vals in inst.items():
            mapped = {}
            for e in fy_ends:
                best = None
                for ie, v in vals.items():
                    dd = abs(_days(ie, e))
                    if dd <= 7 and (best is None or dd < best[0]):
                        best = (dd, v)
                if best:
                    mapped[e] = best[1]
            series[k] = mapped
        return {"fy_ends": fy_ends, "series": series, "taxonomy": "us-gaap"}

    return _cached(f"facts_{cik}_{as_of}.json", build, refresh)


# ---------------------------------------------------------------- 10-K text signals
_PCT = re.compile(r"(\d{1,2}(?:\.\d+)?)\s?%")
_NEG_CUST = re.compile(r"\bno (?:single |one |individual |other )?customers?\b|none of (?:our|its) customers|less than 10\s?%", re.I)
_GC = re.compile(r"substantial doubt (?:about|regarding|as to|on) (?:the company'?s|our|its) ability to continue as a going concern", re.I)
_HYPO = re.compile(r"\b(could|may|might|would|if|unless|whether)\b", re.I)
_MW = re.compile(r"(?:disclosure controls and procedures|internal control over financial reporting) (?:were|was) not effective", re.I)
_N = r"(\d{1,2}(?:\.\d+)?)\s?%"
_CUST_PATTERNS = [
    # "Customer A accounted for 13%"、"our largest customer ... accounted for approximately 21%"
    re.compile(r"(?:one|two|three|a single|our largest|its largest|largest|customer [a-z])\b[^.%]{0,40}customers?\b(?![^.%]{0,30}(?:located|outside|in the))[^.%]{0,100}?(?:accounted|represented|comprised) for (?:approximately |about |roughly |over |more than )?" + _N, re.I),
    re.compile(r"customer [a-z]\b[^.%]{0,60}?" + _N, re.I),
    re.compile(r"\b(?:apple|amazon|microsoft|walmart|samsung|tsmc|taiwan semiconductor|intel|alphabet|google|meta|dell|hp inc|the us government|us government)\b[^.%]{0,80}?(?:accounted for|represented) (?:approximately |about )?" + _N, re.I),
    re.compile(_N + r" of (?:our |its |the company's )?(?:total |net |consolidated )?(?:revenue|revenues|net sales|sales)[^.%]{0,40}?(?:from|to|attributable to|derived from) (?:one|two|three|a single|our largest|its largest|one of our)[^.%]{0,20}customers?", re.I),
]
_GOV_PATTERN = re.compile(_N + r" of (?:our |its )?[^.%]{0,40}?(?:sales|revenue|revenues)[^.%]{0,30}?(?:from|were from|to|with) (?:the )?(?:us government|us federal government|federal government)", re.I)
_CHINA_PATTERNS = [
    re.compile(r"\b(?:china|greater china|mainland china|prc)\b[^.%$]{0,40}?" + _N + r"(?= of (?:our |its |total |net )*(?:revenue|revenues|net sales|sales))", re.I),
    re.compile(_N + r" of (?:our |its |total |net |consolidated )*(?:revenue|revenues|net sales|sales)[^.%]{0,50}?\b(?:china|greater china|mainland china|prc)\b", re.I),
]
_CHINA_PATTERNS.append(re.compile(r"\b(?:china|greater china|mainland china)\b(?: \(?including hong kong\)?)?\s*\$?\s*[\d,]+(?:\.\d+)?\s+(\d{1,2})\s?%", re.I))
_FOREIGN_PATTERNS = [
    re.compile(_N + r" of (?:our |its |total |net |consolidated )*(?:revenue|revenues|net sales|sales)[^.%]{0,60}?(?:outside (?:of )?the (?:united states|us)|international|non-us|foreign)", re.I),
    re.compile(r"(?:outside (?:of )?the (?:united states|us)|international (?:revenue|sales|operations)|non-us)[^.%]{0,50}?(?:accounted for|represented|comprised|were|was) (?:approximately |about )?" + _N, re.I),
]
_BACKLOG = re.compile(r"backlog[^.]{0,200}?\$\s?([\d,]+(?:\.\d+)?)\s?(billion|million)", re.I)


def _sentences(text: str):
    for s in re.split(r"(?<=[.;])\s+", text):
        if 20 < len(s) < 1500:
            yield s


def _max_pct(s: str) -> float:
    vals = [float(x) for x in _PCT.findall(s)]
    vals = [v for v in vals if 0 < v < 100]
    return max(vals) if vals else 0.0


def tenk_signals(cik: int, as_of: str | None = None, refresh: bool = False) -> dict:
    as_of = as_of or date.today().isoformat()
    sub = submissions(cik)
    tenks = [f for f in sub["filings"] if f["form"] in ("10-K", "10-KT") and f["date"] <= as_of]
    if not tenks:
        return {"available": False}
    f = max(tenks, key=lambda x: x["date"])

    def build():
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{f['acc'].replace('-', '')}/{f['doc']}"
        raw = _get(url, as_json=False)
        raw = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", raw)
        raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
        text = htmllib.unescape(re.sub(r"<[^>]+>", " ", raw))
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"\bU\.S\.(?=\s|,|-)", "US", text)
        text = re.sub(r"\b(Inc|Corp|Co|Ltd|No|approx)\.", r"\1", text)
        cust, china, foreign = 0.0, 0.0, 0.0
        for s in _sentences(text):
            low = s.lower()
            has_rev = any(w in low for w in ("revenue", "net sales", "sales", "net revenues"))
            if not has_rev or "%" not in s:
                continue
            if "customer" in low and "receivable" not in low and not _NEG_CUST.search(s):
                for rx in _CUST_PATTERNS:
                    for mm in rx.finditer(s):
                        v = float(mm.group(1))
                        if 0 < v < 100:
                            cust = max(cust, v)
            for mm in _GOV_PATTERN.finditer(s):
                v = float(mm.group(1))
                if 0 < v < 100:
                    cust = max(cust, v)
            for rx in _CHINA_PATTERNS:
                for mm in rx.finditer(s):
                    v = float(mm.group(1))
                    if 0 < v < 100:
                        china = max(china, v)
            for rx in _FOREIGN_PATTERNS:
                for mm in rx.finditer(s):
                    v = float(mm.group(1))
                    if 0 < v < 100:
                        foreign = max(foreign, v)
        gc = 0
        for m in _GC.finditer(text):
            if not _HYPO.search(text[max(0, m.start() - 90): m.start()]):
                gc += 1
        backlog = 0.0
        for m in _BACKLOG.finditer(text):
            v = float(m.group(1).replace(",", "")) * (1e9 if m.group(2).lower() == "billion" else 1e6)
            backlog = max(backlog, v)
        low = text.lower()
        return {
            "available": True, "filing_date": f["date"], "accession": f["acc"], "text_len": len(text),
            "customer_max_pct": cust, "china_max_pct": china, "foreign_max_pct": foreign,
            "export_control_mentions": low.count("export control") + low.count("entity list"),
            "going_concern": gc > 0, "material_weakness": bool(_MW.search(text)),
            "vie": low.count("variable interest entit") >= 3 and ("prc" in low or "people's republic of china" in low),
            "backlog_usd": backlog,
        }

    return _cached(f"tenk_{cik}_{f['acc']}.json", build, refresh)


def filing_events(cik: int, as_of: str | None = None) -> dict:
    """從申報清單推出事件訊號：財報日（8-K 2.02）、更換會計師（4.01）、不可依賴前期財報（4.02）、
    重組（2.05）、延遲申報（NT 10-K）、待決併購（目標公司申報的委託書與要約文件）、外國發行人（20-F）。"""
    as_of = as_of or date.today().isoformat()
    sub = submissions(cik)
    d_as_of = date.fromisoformat(as_of)

    def within(d, days):
        return 0 <= (d_as_of - date.fromisoformat(d)).days <= days

    rows = [r for r in sub["filings"] if r["date"] <= as_of]
    items = lambda r: set((r.get("items") or "").split(","))
    return {
        "earnings_dates": sorted(r["date"] for r in rows if r["form"] == "8-K" and "2.02" in items(r) and within(r["date"], 760)),
        "auditor_change_3y": any(r["form"] == "8-K" and "4.01" in items(r) and within(r["date"], 1095) for r in rows),
        "non_reliance_3y": any(r["form"] == "8-K" and "4.02" in items(r) and within(r["date"], 1095) for r in rows),
        "restructuring_2y": any(r["form"] == "8-K" and "2.05" in items(r) and within(r["date"], 730) for r in rows),
        "nt10k_3y": any(r["form"] in ("NT 10-K", "NT 10-Q") and within(r["date"], 1095) for r in rows),
        "pending_mna_target": any(r["form"] in ("PREM14A", "DEFM14A", "SC 14D9", "SC TO-T", "SC 13E3") and within(r["date"], 180) for r in rows),
        "files_20f": any(r["form"] in ("20-F", "40-F") and within(r["date"], 800) for r in rows),
        "files_10k": any(r["form"] == "10-K" and within(r["date"], 800) for r in rows),
    }
