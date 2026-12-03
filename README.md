# Trading Analyst（Phase 1）

每天台北 **19:00（盤前）** 和 **23:00（盤中）**，Claude 自動：

1. 抓免費數據：Yahoo Finance（大盤、11 個產業 ETF、觀察清單、S&P 500 全成分股寬度與異動、基本面、個股新聞）、FRED（總經）、SEC EDGAR（申報）、新聞 RSS，以及 `config/kols.yaml` 裡 KOL 最近 36 小時的公開發言（Bluesky、Substack／部落格、YouTube、新聞引述；X、Reddit、Facebook 免費抓不到）。
2. 載入 `knowledge/rules/` 裡你所有已啟用（`status: active`）的規則；規則不分位階，Agent 依每條規則的 `scope`／`applies_when` 自行判斷這次的每個判斷要用哪幾條，並在報告第 7 節寫出參考了哪些、哪些不適用。
3. 照 `prompts/RUNBOOK.md` 寫報告：每個判斷都標註〔規則〕和〔數據〕。
4. `scripts/check_report.py` 逐一比對引用是否真的存在、數值是否和快照一致，不通過不發布。
5. 發布到固定網址的報告頁，並把報告和數據快照存回這個 repo（之後做「歷史判斷回顧」用）。

報告頁：https://claude.ai/artifact/VrJxvVsxbFaYAfcgVuSg2j

## 你平常要做的事

| 想做什麼 | 改哪裡 |
|---|---|
| 寫／改投資邏輯 | `knowledge/`（格式說明見 `knowledge/README.md`，範本在 `knowledge/_templates/rule.md`） |
| 增減追蹤個股 | `config/universe.yaml` 的 `watchlist` |
| 加總經指標、新聞來源 | `config/universe.yaml` 的 `fred`、`news` |
| 增減追蹤的 KOL | `config/kols.yaml`（報告第 8 節只放重要發言；沒說話的人不顯示） |

改完 push 到 `main`，下一次排程就會用最新版本。

## 資料夾

```
knowledge/          你的投資規則（rules/，全部同一類，Agent 依情況判斷要用哪幾條）
config/             追蹤範圍、報告網址
scripts/            抓數據、選規則、檢查引用、產生網頁
prompts/RUNBOOK.md  Claude 每次執行照著做的手冊
reports/            每次的報告（md）與 latest.html
data/               最新快照 latest.json、歷史快照 snapshots/*.json.gz
tests/              測試（假數據）
```

## 雲端設定

- 雲端環境：`trading-analyst`（只開放 Yahoo、FRED、SEC、CNBC、MarketWatch、Fed、Wikipedia 這些網域＋套件庫）。
- 排程（Routine）：UTC `0 11,15 * * 1-5` = 台北週一到週五 19:00、23:00。

## 在自己電腦上跑

```bash
bash scripts/run.sh                 # 抓數據＋選規則，產生 data/latest.json、data/briefing.md
python -m pytest tests -q           # 測試
```

## 限制

- 免費數據：Yahoo 有約 15 分鐘延遲，偶爾會壞；沒有經濟行事曆、分析師預估明細。
- 這是研究工具，不是投資建議。
