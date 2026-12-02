# classifier｜美股類型分類程式 v0.3

把 [02 分類標準](../02_美股分類標準.md) 與 [03 精簡流程](../03_精簡流程_關鍵類型萃取.md) 寫成可執行的程式。輸入代號，輸出 16 個向度的標籤（含信心與理由）、閘門、主原型、市場模式、附加註記與 5 條軸分數。

## 快速使用

在 `DecisionNote` 資料夾下執行：

```bash
export SEC_USER_AGENT="你的名字 你的email"
```

```bash
python3 -m classifier.run AMAT KO MU --params calibrated
```

```bash
python3 -m classifier.run --golden --params calibrated
```

```bash
python3 -m classifier.calibrate --eval --params calibrated
```

```bash
python3 -m classifier.calibrate
```

- 第 1 行：SEC 要求請求帶有聯絡資訊；不設定會用通用字串，可能被 SEC 限流。
- `run`：分類，結果寫到 `reports/`（CSV、JSON）。終端機每檔印一行代碼：`代號 | 閘門 | 主原型 | 市場模式 | [附加註記]`。
- `calibrate --eval`：評估目前門檻，列出所有錯誤與規則理由。預設用校準池（golden + holdout）；加 `--set holdout2` 評估樣本外。
- `calibrate`：用校準池重新校準，輸出 `params_calibrated.yaml` 與 `reports/calibration_report.md`。校準池定義在 `calibrate.py` 的 `CALIBRATION_POOL`。

需要套件：`pandas numpy yfinance requests pyyaml`（本機皆已安裝）。

## 檔案

| 檔案 | 用途 |
|---|---|
| `data_sec.py` | SEC EDGAR：代號→CIK、XBRL 年度財報、申報清單事件、10-K 文字訊號（客戶集中、中國營收、海外營收、出口管制、backlog、繼續經營疑慮、內控缺失） |
| `data_market.py` | yfinance：基本資訊快照、日線、總體序列（SPY、10 年期殖利率、美元、原油、SOX、BTC） |
| `industry.py` | Yahoo 產業名稱 → 景氣、供應鏈階次、大宗商品先驗 |
| `metrics.py` | 原始資料 → 約 80 個指標 |
| `rules.py` | 5 道閘門與 15 個向度的判定規則（第 16 個向度標的型態即閘門 G1） |
| `reduce.py` | 主原型、市場模式、附加註記、軸分數 |
| `params_v01.yaml`、`params_v02.yaml` | 舊版門檻（凍結，供比較） |
| `params_default.yaml` | v0.3 預設門檻 |
| `params_calibrated.yaml` | v0.3 校準結果（**建議使用**） |
| `golden_set.yaml` | 校準樣本 61 檔，245 個標籤 |
| `holdout_set.yaml` | 第一份保留樣本 47 檔、130 個標籤；v0.2 檢討時已看過，v0.3 起併入校準池 |
| `holdout2_set.yaml` | 第二份保留樣本 76 檔、200 個標籤；v0.3 的樣本外測試，v0.4 起併入校準池 |
| `calibrate.py` | 評估、座標下降搜尋、10 折交叉驗證、跨折穩定度篩選 |
| `.cache/` | 下載快取（約 24MB，可刪，刪了會重新下載） |
| `reports/` | 每次執行的輸出 |

## 已知限制

1. **市場資料不是時點正確**：持股比例、放空、分析師人數、市值都是 yfinance 的「現在」快照。`--as-of` 只對 SEC 財報有效，所以還不能直接拿來回測。
2. **ADR（20-F，IFRS 申報）** 只到閘門層，尚未讀 IFRS 財報。
3. **全市場百分位尚未實作**：因子、同產業毛利率等都用絕對門檻近似（params 中標 `*` 者）。
4. **供應鏈階次只用產業先驗**，還沒用 10-K 文字驗證。
5. **10-K 文字訊號用正規表示式擷取**，表格中的數字可能漏抓或誤抓，信心一律 0.6。
6. **市場模式、附加註記、因子沒有黃金標籤**，門檻未校準。
7. **黃金與保留樣本都是 Claude 標註的**，尚未經使用者複核。
