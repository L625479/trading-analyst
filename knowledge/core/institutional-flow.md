---
id: core-institutional-flow
title: 機構籌碼（CFTC 期貨部位、暗池放空比例、ATS 暗池佔比）怎麼用
tier: core
status: draft
priority: 40
trigger: always
updated: 2026-12-02
expires:
source: 使用者本機工具 institutional-flow-tracker 的回測（research/institutional-flow/，資料 2006-06 ~ 2026-11）。本檔由 Claude 依回測結果整理成草稿，規則內容待使用者確認後才改成 active。
---

# 機構籌碼怎麼用（草稿，待你確認）

## 這份檔案在講什麼
每次報告都會由 `scripts/flow.py` 算出三類「籌碼」數據（變數見 `knowledge/README.md` 的機構籌碼表）：
1. **CFTC 期貨部位**（`flow.ES.*`、`flow.NQ.*`）：資產管理人（am）、避險基金／槓桿資金（lev）、交易商（dealer）在 S&P 500（ES）與 Nasdaq-100（NQ）E-mini 期貨的淨部位（佔未平倉 %）、52 週 z 值、4 週變化。週二部位、週五公布。
2. **FINRA 暗池放空比例**（`flow.dix_5d_pct`、`flow.dix_z`、`flow.<代號>.short_pct_5d`、`.short_z`）：場外成交量中放空的比例；大型股加權版本類似 DIX。當天晚上公布。
3. **FINRA ATS 暗池佔比**（`flow.<代號>.ats_share_pct`、`.ats_share_avg_pct`）：該檔股票成交金額中走暗池的比例。落後 2–4 週。

## 回測結論（研究原文：research/institutional-flow/README.md）
- 58 個「訊號 × 期間」檢定中，只有 5 個 |t| ≥ 2（Newey-West），**沒有任何一個 |t| ≥ 3**；這麼多檢定下，出現幾個 |t| > 2 本來就可能是巧合。
- **資產管理人的部位是「跟著價格走」**：過去 4 週指數報酬解釋其部位變化 t ≈ +10（ES）／+9.6（NQ）。避險基金則反向（t ≈ −8.9，ES）。所以部位是結果，不是原因。
- 較有訊號的只有：NQ 交易商淨部位 z 值（13 週 t = 2.85，控制動能後仍 2.86；但 2016–2026 子期間降到 1.37）、QQQ 暗池放空比例對 60 日 NDX 報酬（t = −2.24）、SPY 暗池佔比對 4 週報酬（t = −2.44，只有 158 週樣本）。
- 極端值（|z| > 2，13 週不重疊事件）：ES 資產管理人 z < −2 之後 13 週平均 +1.8%、勝率 57%，**低於**全樣本 +2.7%／72%；不是可靠的抄底訊號。

### R1 籌碼只當背景，不當進出場訊號
- **做什麼：** 報告的「市場狀態」可以描述籌碼現況（引用 `flow.*`），但不能只憑籌碼改變立場、曝險或價位。立場、曝險、停損仍由 core-exposure、core-position-risk 等規則決定。
- **依據的數據：** 上面的回測結論（58 個檢定 0 個強訊號、資產管理人部位跟隨價格）。

### R2 極端值要寫出來，但說明它的歷史意義有限
- **做什麼：** 任一 `flow.ES.*_z`、`flow.NQ.*_z`、`flow.dix_z` 的絕對值 ≥ 2 時，在市場狀態寫一句，並附上回測的事件結果（例如 ES 資產管理人 z < −2 後 13 週勝率 57%，低於基準 72%）。
- **依據的數據：** `flow.*_z`；research/institutional-flow/output/backtest.json 的 `extremes`。

### R3 NQ 交易商部位可當「次要佐證」
- **做什麼：** `flow.NQ.dealer_z` ≥ +1 或 ≤ −1 時，可以當作 Nasdaq-100 未來 1–3 個月方向的次要佐證（z 高 → 歷史上後續報酬較好），但只能「加強」或「減弱」其他規則已經得出的結論，不能單獨成立；並註明近 10 年效果變弱（t 1.37）。
- **依據的數據：** `flow.NQ.dealer_z`、`flow.NQ.dealer_net_pct`。

### R4 數據過期要標示
- **做什麼：** `flow` 區段的 `sources.*.stale` 為 true（或 `errors` 有 flow 的訊息）時，引用該數據要註明日期與「舊資料」，CFTC 超過 11 天、FINRA 放空超過 5 天、ATS 超過 6 週算過期。
- **依據的數據：** `flow.cftc_age_days`、`flow.shortvol_age_days`、`flow.ats_age_days`。
