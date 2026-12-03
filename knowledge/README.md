# 個人分析知識庫（knowledge/）

這個資料夾就是 Agent 的「大腦」。每次排程執行時，Agent 都會**重新讀取最新版本**，所以你隨時改、隨時生效（push 到 GitHub 的 `main` 即可）。

## 所有規則都是同一類

規則不分位階，全部放在 `rules/`。每次做決策時：

1. **所有 `status: active` 的規則都會整份載入**（`scripts/select_knowledge.py` 寫進 `data/briefing.md`）。
2. **Agent 自己判斷**這次的每個判斷要用哪幾條：靠每條規則開頭的 `scope`（管哪一類判斷）與 `applies_when`（一句話：什麼時候有用）。例如判斷總經與大盤階段時，不需要看單一個股估值的規則。
3. 報告第 7 節會寫出「這次參考了哪些規則、為什麼；哪些判定不適用、為什麼」，讓你檢查 Agent 的判斷。
4. 每個判斷仍然要引用「哪條規則＋哪筆數據」，`scripts/check_report.py` 會檢查。

`status` 決定規則能不能用：

| status | 意思 |
|---|---|
| `active` | 你同意的規則，會載入、可以引用 |
| `draft` | 寫好但你還沒同意，只列出名稱，**不會被使用**，方便你邊寫邊測 |
| `retired` | 停用，完全忽略 |

## 檔案格式

每個 md 檔開頭都要有 frontmatter（`---` 包起來的 YAML）。範本在 `_templates/rule.md`。

```yaml
---
id: sit-panic-buy          # 唯一代號，報告引用時用；寫好之後不要改（舊報告和程式靠它）
title: 恐慌抄底
status: active             # active / draft / retired
scope: [market, exposure]  # 管哪一類判斷（見下表），可多選
applies_when: 市場恐慌（VIX > 30 或跌深 15%）時，決定是否分批抄底。
# 以下可不填
condition: "VIX.close > 30 or SPY.dd_52w < -0.15"   # 你自己的適用條件，每次算出成立與否，給 Agent 參考
tickers: [NVDA]            # 只跟特定個股有關時
sectors: [XLK]             # 只跟特定產業有關時
priority: 50               # 衝突時數字大的優先（預設 50）
updated: 2026-11-30        # 你最後修改的日期
expires: 2027-03-31        # 過期日；過期後只能當背景，不能拿來給價位或部位
---
```

### scope：規則管哪一類判斷

| scope | 意思 | 例子 |
|---|---|---|
| `all` | 所有判斷都適用 | 引用方式、基本面先於技術面 |
| `macro` | 總經與景氣 | 失業率、信用利差、殖利率曲線 |
| `market` | 大盤方向、趨勢、估值、崩跌風險 | 大跌前兆、打底、AFV 估值 |
| `exposure` | 總持股比例 | 市場階段 → 曝險上限 |
| `sector` | 產業輪動 | |
| `stock` | 單一個股的立場、估值、進出 | 個股評估、選股分數 |
| `position` | 單一部位大小、停損 | ATR 停損、部位上限 |
| `flow` | 籌碼（機構部位、暗池） | CFTC、FINRA |
| `volatility` | 波動率與 VIX 結構 | VIX ÷ VIX3M |

`id` 有些還帶著舊的 `core-`／`sit-`／`one-` 開頭，那只是代號，不代表位階；為了不讓舊報告的引用失效，先保留不改。

### 規則要有編號

內文的每條規則用 `### R1 標題`、`### R2 標題` 這樣的三級標題。報告引用時寫成 `〔R:core-constitution#R2〕`，`scripts/check_report.py` 會檢查每個引用的規則真的存在。

研究報告類的檔案（例如 `rules/crash-precursors.md`）不必改寫成 R 規則：有編號的章節（`## 5. …`、`### 7.1 …`）可以直接引用成 `〔R:sit-crash-precursors#§5〕`。

### condition 能用的變數

條件用 Python 語法（`and`、`or`、`not`、`>`、`<`、`+ - * /`），變數來自每次抓的數據快照 `data/latest.json` 的 `metrics`。這些變數在報告裡也用 `〔D:變數=值〕` 引用。常用的：

| 變數 | 意思 |
|---|---|
| `SPY.close`、`QQQ.close`、`XLK.close`… | 收盤價（盤中跑時是最新價） |
| `SPY.ret_1d`、`ret_5d`、`ret_1m`、`ret_3m`、`ret_ytd` | 報酬率（0.05 = 5%） |
| `SPY.sma50`、`sma200`、`SPY.dist_sma200` | 均線、離 200 日線距離（-0.03 = 低於 3%） |
| `SPY.rsi14`、`SPY.atr14_pct` | RSI(14)、ATR(14) 佔價格比 |
| `SPY.dd_52w` | 距 52 週高點的回撤（-0.15 = 跌了 15%） |
| `VIX.close`、`TNX.close`（10 年殖利率×10）、`DXY.close` | 恐慌指數、殖利率、美元 |
| `macro.T10Y2Y`、`macro.BAMLH0A0HYM2`、`macro.UNRATE`… | FRED 總經數據最新值 |
| `macro.CPI_YOY`、`macro.UNRATE_CHG_3M` | 衍生指標：CPI 年增、失業率 3 個月變化 |
| `breadth.pct_above_200d`、`breadth.pct_above_50d` | S&P 500 成分股站上均線的比例（0–1） |

#### 價量變數

量能一律用「最近一個完整交易日」（盤中跑時今天的量還沒成交完，會改用前一天）。「相對量」= 當日量 ÷ 前一年（252 日）成交量中位數，和 `sit-bottoming` 研究的定義相同。指數本身的量用 `SPX.*`（^GSPC），ETF 用 `SPY.*`、`QQQ.*`…；`VIX`、`TNX`、`DXY` 沒有成交量，期貨（`ES`、`NQ`、`OIL`、`GOLD`）換月會讓量失真，所以不算。

| 變數 | 意思 | 研究對應 |
|---|---|---|
| `SPX.vol_rel_1y`、`SPX.vol_rel_50d` | 相對量（÷一年中位數／÷50 日中位數） | 爆量 V1b ≥2、V1 ≥2（打底 §3.1） |
| `SPX.vol_ratio_20d` | 當日量 ÷ 前 20 日平均量 | — |
| `SPX.vol_avg10_rel_1y`、`SPX.vol_avg20_rel_1y` | 近 10／20 日平均相對量 | V6 量縮 ≤0.9；縮量深跌 <1（§3.2） |
| `SPX.ret_20d` | 近 20 日報酬 | §3.2 的「20 日跌 ≥8%」 |
| `SPX.vol_max_rel_63d`、`SPX.vol_spike_63d`、`SPX.vol_spike_days_ago` | 近 63 日最大相對量、≥2 倍爆量天數、最近一次爆量是幾天前（沒有爆量就沒有這個變數） | §3.1、§11 |
| `SPX.climax_today`、`SPX.climax_63d` | 賣壓高潮（單日跌 ≥2% 且相對量 ≥1.8）：今天是否（0/1）、近 63 日次數 | V2b（§3.1） |
| `SPX.low63_days_ago`、`SPX.low63_vol_rel` | 63 日收盤低點是幾天前、那天的相對量 | 回測背離：新低時的量 < 前低的 80%（§3.3） |
| `SPX.v6_retest_dryup` | 1 = 價格在 63 日低點 3% 內＋10 日平均相對量 ≤0.9＋近 63 日有 ≥2 倍爆量 | V6（§3.2、§9 #6） |
| `SPY.amihud_rel_1y` | Amihud 價格衝擊（\|報酬\|÷成交金額，20 日平均）÷ 一年中位數 | 流動性枯竭 ≥1.5（§3.5、§9 #5） |
| `SPY.updown_vol_20d`、`SPY.obv_net_20d` | 近 20 日上漲日量 ÷ 下跌日量；(上漲量−下跌量)÷總量（−1~1，等同 OBV 的方向） | — |
| `SPY.dist_days_25` | 近 25 日「派發日」（跌 ≥0.2% 且量大於前一天）天數 | 研究未檢定 |
| `breadth.up_vol_pct_1d`、`breadth.up_vol_pct_10d` | S&P 500 成分股成交量中，上漲股票佔的比例（1 日／10 日） | ≥0.9／≤0.1 = 90% 日；研究顯示跌深時 90% 下跌日無效（§6.1，研究用產業代理） |
| `breadth.agg_vol_rel_1y`、`breadth.agg_vol_avg20_rel_1y` | 成分股總成交量的相對量（當日／20 日平均） | 全市場版的爆量檢查 |
| `breadth.median_vol_rel_50d`、`breadth.pct_vol_spike` | 成分股相對量（÷50 日中位數）的中位數、相對量 ≥2 的個股比例 | 爆量是否擴散到多數個股 |

每檔 ETF、產業、觀察清單個股都有同一組 `*.vol_*` 變數（例如 `XLK.vol_rel_1y`、`JPM.updown_vol_20d`）。

完整清單：每份報告最後的「數據字典」，或跑 `python scripts/select_knowledge.py --list-metrics`。

## 衝突處理（草案，請你確認）

1. **寫明「不可被其他規則調整」的，就不能被改**（例如 `core-constitution` R1、R6）。
2. **規則可以調整另一條規則的參數**，但只限對方寫明「可以調整」的範圍，而且要寫出明確的條件、數值、範圍與結束條件（`core-position-risk` R5 的格式）。
3. **其他衝突**：`priority` 高者勝（基本原則是 100）；一樣就看 `updated` 較新者。
4. **過期的規則**（過了 `expires`）：仍會載入當背景，但不能拿來給價位或部位建議，報告會提醒你更新。
5. `draft` 狀態的檔案只會被列出「尚未啟用」，不會用來判斷。
6. 規則衝突一律寫在報告第 7 節，不能私下決定。
