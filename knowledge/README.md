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

完整清單：每份報告最後的「數據字典」，或跑 `python scripts/select_knowledge.py --list-metrics`。

## 衝突處理（草案，請你確認）

1. **核心永遠最高。** 階段性或單次評估的結論若違反核心原則，報告必須照核心走，並在「規則衝突」段落寫出衝突。
2. **階段性可以「調整」核心允許調整的參數**（例如核心說「部位上限 10%，恐慌時可放寬」），但不能推翻核心。核心裡沒寫可以調整的，就不能調。
3. **單次評估提供個別公司的事實與估值**，在核心與階段性的框架內使用。
4. **同位階衝突**：`priority` 高者勝；一樣就看 `updated` 較新者。
5. **過期的單次評估**：仍會載入當背景，但不能拿來給價位或部位建議，報告會提醒你更新。
6. `draft` 狀態的檔案只會被列出「尚未啟用」，不會用來判斷，方便你邊寫邊測。
