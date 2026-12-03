# 個人分析知識庫（knowledge/）

這個資料夾就是 Agent 的「大腦」。每次排程執行時，Agent 都會**重新讀取最新版本**，所以你隨時改、隨時生效（push 到 GitHub 的 `main` 即可）。

## 三個位階

| 位階 | 資料夾 | 什麼時候載入 | 比喻 |
|---|---|---|---|
| 核心 `core` | `core/` | **永遠載入** | 憲法：原則、框架、底線 |
| 階段性 `situational` | `situational/` | 只有當 `trigger` 條件成立時 | 法律：特定市場情境才適用的打法 |
| 單次評估 `one-off` | `one-off/` | 只有當報告涉及它的標的／產業時 | 判決書：針對一家公司、一個產業、一個事件 |

載入與否由 `scripts/select_knowledge.py` **用程式判斷**（不是讓 Claude 自己決定），所以結果可重現、可檢查。每份報告都會列出「這次載入了哪些檔案、為什麼」。

## 檔案格式

每個 md 檔開頭都要有 frontmatter（`---` 包起來的 YAML）。範本在 `_templates/`。

```yaml
---
id: sit-panic-buy          # 唯一代號，報告引用時用
title: 恐慌抄底
tier: situational          # core | situational | one-off
status: active             # active 才會被使用；draft 只列出不使用；retired 完全忽略
priority: 50               # 同位階內的優先序，數字越大越優先（預設 50）
trigger: "VIX.close > 30 or SPY.dd_52w < -0.15"   # situational 必填；core 固定 always
applies_to:                # one-off 必填其一
  tickers: [NVDA]
  sectors: [XLK]
updated: 2026-11-30        # 你最後修改的日期
expires: 2027-03-31        # 過期日（one-off 強烈建議填；過期後只能當背景，不能拿來給價位）
---
```

### 規則要有編號

內文的每條規則用 `### R1 標題`、`### R2 標題` 這樣的三級標題。報告引用時寫成 `〔R:core-constitution#R2〕`，`scripts/check_report.py` 會檢查每個引用的規則真的存在。

研究報告類的檔案（例如 `situational/crash-precursors.md`）不必改寫成 R 規則：有編號的章節（`## 5. …`、`### 7.1 …`）可以直接引用成 `〔R:sit-crash-precursors#§5〕`。

### trigger 條件能用的變數

條件用 Python 語法（`and`、`or`、`not`、`>`、`<`、`+ - * /`），變數來自每次抓的數據快照 `data/latest.json` 的 `metrics`。常用的：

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

#### 期貨變數（`scripts/futures.py`，研究：research/futures-lead/REPORT.md）

期貨只「領先開盤價」：夜盤漲跌解釋 SPY 開盤跳空的 95%，但對開盤後 1／5／20 天的方向沒有預測力；VIX 期限結構預測的是波動，不是方向。

| 變數 | 意思 |
|---|---|
| `fut.ES.move`、`fut.NQ.move`、`fut.RTY.move` | 期貨自上一個現貨收盤（16:00 ET）以來的漲跌（0.005 = 0.5%） |
| `fut.ES.implied_open`、`fut.NQ.implied_open`、`fut.RTY.implied_open` | 預估開盤價：SPY／QQQ／IWM 收盤 ×（1 + 期貨漲跌）；`fut.*.cash_close` 是用到的 ETF 收盤 |
| `fut.ES.last`、`fut.ES.ref_close` | 期貨最新價、16:00 ET 收盤時的期貨價 |
| `fut.SPY.gap`、`fut.QQQ.gap`、`fut.IWM.gap` | 今天實際開盤跳空（只有盤中執行才有） |
| `fut.ES.basis_pts`、`fut.ES.fair_pts`、`fut.ES.basis_resid_bp`、`fut.ES.days_to_expiry` | 期貨 − 指數（點）、持有成本算出的合理價差、殘差（bp，正常 ±26 bp 內）、距到期天數 |
| `fut.ES.dislocation_bp` | 收盤時期貨與指數的一日落差（bp；換月日沒有） |
| `fut.vix_ratio`、`fut.vix9d_ratio`、`fut.vix_backwardation` | VIX ÷ VIX3M（≥ 1 = 逆價差）、VIX9D ÷ VIX、是否逆價差（0/1） |
| `fut.vix_hist_rv20`、`fut.vix_hist_p10_20d` | 研究統計：今天這個 VIX/VIX3M 區間，歷史上下 20 天實現波動中位數（%）、20 天報酬第 10 百分位 |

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

1. **核心永遠最高。** 階段性或單次評估的結論若違反核心原則，報告必須照核心走，並在「規則衝突」段落寫出衝突。
2. **階段性可以「調整」核心允許調整的參數**（例如核心說「部位上限 10%，恐慌時可放寬」），但不能推翻核心。核心裡沒寫可以調整的，就不能調。
3. **單次評估提供個別公司的事實與估值**，在核心與階段性的框架內使用。
4. **同位階衝突**：`priority` 高者勝；一樣就看 `updated` 較新者。
5. **過期的單次評估**：仍會載入當背景，但不能拿來給價位或部位建議，報告會提醒你更新。
6. `draft` 狀態的檔案只會被列出「尚未啟用」，不會用來判斷，方便你邊寫邊測。
