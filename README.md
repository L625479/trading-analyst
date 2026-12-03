# Trading Analyst（Phase 1）

每天台北 **19:00（盤前）** 和 **23:00（盤中）**，Claude 自動：

1. 抓免費數據：Yahoo Finance（大盤、11 個產業 ETF、觀察清單、S&P 500 全成分股寬度與異動、基本面、個股新聞）、FRED（總經）、SEC EDGAR（申報）、新聞 RSS。
2. 依 `knowledge/` 裡你的個人分析 md 檔，**用程式**判斷這次要載入哪些（核心永遠載入、階段性看 trigger、單次評估看標的）。
3. 照 `prompts/RUNBOOK.md` 寫報告：每個判斷都標註〔規則〕和〔數據〕。
4. `scripts/check_report.py` 逐一比對引用是否真的存在、數值是否和快照一致，不通過不發布。
5. 發布到固定網址的報告頁，並把報告和數據快照存回這個 repo（之後做「歷史判斷回顧」用）。

報告頁：https://claude.ai/artifact/VrJxvVsxbFaYAfcgVuSg2j

## 你平常要做的事

| 想做什麼 | 改哪裡 |
|---|---|
| 寫／改投資邏輯 | `knowledge/`（格式說明見 `knowledge/README.md`，範本在 `knowledge/_templates/`） |
| 增減追蹤個股 | `config/universe.yaml` 的 `watchlist` |
| 加總經指標、新聞來源 | `config/universe.yaml` 的 `fred`、`news` |

改完 push 到 `main`，下一次排程就會用最新版本。

## 資料夾

```
knowledge/          你的個人分析（core / situational / one-off）
config/             追蹤範圍、報告網址
scripts/            抓數據、選規則、檢查引用、產生網頁
prompts/RUNBOOK.md  Claude 每次執行照著做的手冊
reports/            每次的報告（md）與 latest.html
data/               最新快照 latest.json、歷史快照 snapshots/*.json.gz、
                    網頁磚塊點開的長期走勢 history.json（scripts/history.py，存檔在 data/cache/history/）
tests/              測試（假數據）
```

## 點開看歷史走勢

報告頁上的數字磚塊（總經、VIX、10 年期殖利率、市場寬度、趨勢、估值、曝險上限…）只要有歷史資料就是按鈕：點下去會跳出走勢圖，可切換 1Y / 3Y / 5Y / 10Y / Max，滑過（或用方向鍵）讀日期和數值，灰色陰影是 NBER 衰退期，Esc 關閉。

- 資料來自 `scripts/history.py`（`run.sh` 每次跑），寫到 `data/history.json`，網頁只嵌入有磚塊會用到的序列。
- 為了不讓網頁變肥：最近一年保留每個觀測值、1–5 年前每週一點、更早每月一點（取該期間變動最大的那個點，所以 2008 年 VIX 80、2020 年 600 萬人初領失業金這種尖峰不會被抹平），每個序列最多 850 點，從 1990 年起。
- 存檔在 `data/cache/history/`：第一次抓完整歷史，之後只重抓最近兩年；來源壞掉時用存檔並標「saved copy」。FRED 的高收益／投資級利差只給最近 3 年，存檔會每次往後累積；市場寬度同理（從 S&P 500 收盤價快取算，約 14 個月起跳）。
- 要加新的序列：在 `scripts/history.py` 的 `YAHOO`／`FRED` 加一行，再在 `render_report.py` 對應的磚塊傳 `hist_attrs(...)`。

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
