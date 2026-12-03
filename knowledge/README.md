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

#### 機構籌碼變數（`scripts/flow.py`，研究在 `research/institutional-flow/`）

| 變數 | 意思 |
|---|---|
| `flow.ES.am_net_pct`、`flow.ES.lev_net_pct`、`flow.ES.dealer_net_pct` | S&P 500 E-mini 期貨：資產管理人／避險基金（槓桿資金）／交易商的淨部位，佔未平倉 %（NQ 同樣有 `flow.NQ.*`） |
| `flow.ES.am_z`、`lev_z`、`dealer_z` | 上面淨部位的 52 週 z 值 |
| `flow.ES.am_d4`、`lev_d4`、`dealer_d4` | 淨部位 4 週變化（百分點） |
| `flow.dix_5d_pct`、`flow.dix_z` | 50 檔大型股暗池放空比例（金額加權、5 日平均，%）及其一年 z 值 |
| `flow.SPY.short_pct_5d`、`flow.SPY.short_z` | 個別代號的暗池放空比例（%）與一年 z 值（追蹤清單：SPY、QQQ、watchlist、`config/universe.yaml` 的 `flow.extra_symbols`） |
| `flow.SPY.ats_share_pct`、`flow.SPY.ats_share_avg_pct` | 最新一週暗池（ATS）成交金額佔比（%）與 2023 年以來平均 |
| `flow.cftc_age_days`、`flow.shortvol_age_days`、`flow.ats_age_days` | 各資料距今天數（CFTC >11、FINRA 放空 >5、ATS >42 天算過期） |

完整清單：每份報告最後的「數據字典」，或跑 `python scripts/select_knowledge.py --list-metrics`。

## 衝突處理（草案，請你確認）

1. **核心永遠最高。** 階段性或單次評估的結論若違反核心原則，報告必須照核心走，並在「規則衝突」段落寫出衝突。
2. **階段性可以「調整」核心允許調整的參數**（例如核心說「部位上限 10%，恐慌時可放寬」），但不能推翻核心。核心裡沒寫可以調整的，就不能調。
3. **單次評估提供個別公司的事實與估值**，在核心與階段性的框架內使用。
4. **同位階衝突**：`priority` 高者勝；一樣就看 `updated` 較新者。
5. **過期的單次評估**：仍會載入當背景，但不能拿來給價位或部位建議，報告會提醒你更新。
6. `draft` 狀態的檔案只會被列出「尚未啟用」，不會用來判斷，方便你邊寫邊測。
