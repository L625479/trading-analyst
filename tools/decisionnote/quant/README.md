# quant｜量化分析模型（依類型調整參數）

對應文件：[07_量化分析模型.md](../07_量化分析模型.md)。依賴同層的 `classifier/`（v0.3，類型分類）與 `qmodel/`（時點正確資料層）。

**狀態（2026-11-16）**：第一輪 q0.1 在開發樣本無效，沒有跑保留樣本。第二輪 q0.2 凍結後已在保留樣本執行一次（`results/HOLDOUT_USED`）。**保留樣本已用掉**：之後重跑只是重現同一份凍結規格，不能再拿它驗證新模型。

## 先看這裡：資料夾與 iCloud

專案放在有 iCloud 同步的桌面。大量快取檔放在專案裡會被上傳、被「卸載到雲端」、讀取時再下載，連程式檔都可能被卸載而讀取逾時。所以：

- 所有大型快取、中間檔、虛擬環境都放在 **`~/.cache/DecisionNote/`**（可用環境變數 `DECISIONNOTE_CACHE` 改位置），不在專案裡。刪掉會重新下載與重算。
- 專案的 `quant/` 只放程式、規格、股票清單（`data/*.csv`）與結果（`results/`）。
- 執行一律透過 `quant/run.sh`：它先把 `classifier/`、`qmodel/`、`quant/` 的程式鏡像到本機快取資料夾再執行，最後把 `results/` 同步回專案。
- 06 的 `qmodel/.cache/` 原樣保留，沒有動。

## 重跑

在 `DecisionNote` 資料夾下依序執行。前五步是資料（下載約 1 小時、建面板約 40 分鐘），之後每步幾分鐘。SEC 要求請求帶聯絡資訊，先設定環境變數 `SEC_USER_AGENT`。

```bash
quant/run.sh -m quant.universe
```

```bash
quant/run.sh -m quant.download sec
```

```bash
quant/run.sh -m quant.download yahoo
```

```bash
quant/run.sh -m quant.download macro
```

```bash
quant/run.sh -m quant.features types
```

```bash
quant/run.sh -m quant.features build
```

```bash
quant/run.sh -m quant.clean
```

```bash
quant/run.sh -m quant.run_dev
```

```bash
quant/run.sh -m quant.run_dev2
```

```bash
quant/run.sh -m quant.run_holdout2
```

```bash
quant/run.sh -m quant.risk
```

```bash
quant/run.sh -m quant.interval
```

```bash
quant/run.sh -m quant.combine
```

```bash
quant/run.sh -m quant.timing
```

```bash
quant/run.sh -m quant.explain2
```

| 步驟 | 做什麼 |
|---|---|
| `universe` | 抓 S&P 400／600 成分股清單（已存在 `data/` 就不重抓），顯示樣本切分 |
| `download` | SEC XBRL 與申報清單、Yahoo 股價、FRED 與 ETF。已有的檔案會跳過 |
| `features types` | 新股票每年 4/30 的時點正確分類。舊 418 檔沿用 06 的 `archetypes.json` |
| `features build` | 月頻特徵面板（1,135 檔 × 144 個月） |
| `clean` | 資料修復報告（市值單位錯誤、CHRD）。修復本身在載入面板時自動套用 |
| `run_dev` | 第一輪 q0.1：開發樣本的八階模型 |
| `run_dev2` | 第二輪 q0.2：開發樣本的十階模型、交互作用檢定、逐類型選模型 |
| `run_holdout2` | 以 `results/q02_selection_frozen.yaml` 評估保留樣本（C1–C5） |
| `risk`、`interval` | 風險模組、80% 報酬區間（開發與保留樣本） |
| `combine` | 重建 06 規則層分數，與量化分數比較 |
| `timing` | 類型擇時的 4 個事前假說（加參數 `holdout` 或 `old dev_new holdout` 可換樣本） |
| `explain2` | P4 權重表、各類型單一訊號與訊號族的 IC（描述用） |

需要套件：`pandas numpy yfinance requests pyyaml scikit-learn`（`run.sh` 會優先用 `~/.cache/DecisionNote/venv`，沒有就用系統的 `python3`）。

## 檔案

| 檔案 | 用途 |
|---|---|
| `spec_q0_1.yaml` | **第一輪事前登記**：樣本、訊號與方向、模型階梯、超參數、選模型規則、判定標準 |
| `spec_q0_2.yaml` | **第二輪事前登記**：12 個月期間、風險配對、穩定 IC 加權、門檻；並寫明哪些設計是看過開發樣本後才決定的 |
| `DEVIATIONS.md` | 與事前登記的偏離與補充，共 11 條 |
| `universe.py` | 股票池與樣本切分（old／dev_new／holdout） |
| `download.py` | 下載到本機快取 |
| `features.py` | 月頻時點正確特徵、未來報酬與未來風險（目標） |
| `clean.py` | 資料修復：市值單位錯誤、CHRD 重組前資料 |
| `lab.py` | 衍生欄位、同月同類型百分位、訊號族、估值偏離（val_resid） |
| `models.py`、`run_dev.py`、`run_holdout.py` | q0.1 的模型階梯 L0–L5 與實驗（`run_holdout.py` 沒有執行過） |
| `q2.py` | q0.2：風險配對、模型階梯 M0–M6、穩定 IC 加權 |
| `run_dev2.py`、`run_holdout2.py` | q0.2 的開發樣本實驗、凍結與保留樣本判定 |
| `evalq.py` | IC、Newey-West、分批持有的多空組合與成本、市場環境、BH、Deflated Sharpe |
| `risk.py` | 風險模組（未來 12 個月波動與大回撤） |
| `interval.py` | 12 個月相對報酬的 80% 區間與涵蓋率 |
| `timing.py` | 類型擇時的 4 個事前假說 |
| `combine.py` | 重建 06 規則層分數（S02），與量化分數的比較與組合 |
| `explain.py`、`explain2.py` | 分數由哪些訊號驅動（q0.1／q0.2） |
| `live.py` | 個股報告用的即時快照：風險位置、報酬區間、高成長股綜合排序（輸出在 `results/live/`） |
| `score_live.py` | 每月快照的前瞻對答案：到期的快照抓實際結果，算各類型命中率、等級相關、校準，累積到 `results/live_scores/` |
| `rerun06.py` | 股數單位修復移植到 `qmodel/` 後，重建 06 的回測面板並重跑其評估腳本（輸出在 `results/rerun06/`） |
| `run.sh` | 從本機鏡像執行 |
| `data/` | S&P 500／400／600 清單（2026-11-16 存檔） |
| `results/` | 所有實驗輸出（CSV、YAML）；對照表見 07 文件第 13 節 |

## 個股報告用的即時快照

`quant/live.py` 把 07 驗證過的三樣東西算給目前的股票池（約 1,140 檔），存成 `results/live/<日期>.json`，`qmodel/analyze.py` 產生報告時只讀這個檔：

| 輸出 | 內容 | 方法 |
|---|---|---|
| 風險位置 | 預估波動在全體與同類型中的百分位、所屬五分位在保留樣本的實際結果 | 風險模組 R1，係數用「12 個月結果已知」的開發樣本估計 |
| 報酬區間 | 未來 12 個月相對同類型中位數報酬的 80% 區間 | 07 第 8.2 節；位置表與殘差分位數同樣只用結果已知的開發樣本 |
| 高成長股綜合排序 | P4 類型手冊分數＋風險配對後在 P4 同業中的百分位、五個分項的百分位 | 07 第 7.1 節，無估計參數。快照中不是 P4 的股票也會算一個「放進 P4 同業比較」的版本（估值偏離那一項不用），供報告把公司視為高成長型時使用 |

類型用最近一個 4/30 的時點分類（與回測相同的做法）。每月更新一次：

```bash
quant/run.sh -m quant.download yahoo --refresh
```

```bash
quant/run.sh -m quant.download sec --refresh
```

```bash
quant/run.sh -m quant.live build
```

```bash
quant/run.sh -m quant.live show NVDA
```

下載約 1 小時，計算約 15 分鐘。不加日期時用快取中 SPY 的最後一個交易日。更新價格後重建 07 的面板，數字不會與 2026-11-16 的結果逐位相同（還原權值會隨新的股利調整）；07 的結果檔不受影響。

## 每月快照對答案（前瞻檢驗）

`quant/score_live.py` 把 `results/live/` 裡每一份快照當成當天做的預測，期間到了就抓實際股價對答案。模型的三個輸出都是 12 個月的預測，所以 12 個月是正式結果；第一份快照（2026-11-13）在 2027-11-13 到期。

| 檢查對象 | 指標 | 對照基準（存在快照的 `evidence` 裡） |
|---|---|---|
| P4 高成長排序（只算分類為 P4 的股票） | 等級相關（排序分數 vs 12 個月相對同類型中位數報酬）、命中率、五分位的相對報酬中位數與勝率、最高減最低五分位 | 保留樣本 IC 0.094 與五分位表 |
| 「放進 P4 同業比較」的分數（非 P4 股票） | 同上，分開列。這個用法沒有驗證過，用來看它是否真的有資訊 | 無 |
| 風險位置 | 風險百分位 vs 實現波動的等級相關、跌幅 ≥ 35% 的 AUC、各風險五分位的大跌比例與實現波動中位數 | 保留樣本 0.793、0.748 與五分位表 |
| 80% 報酬區間 | 涵蓋率、落在下方與上方的比例、區間中心的等級相關、寬度 | 各類型保留樣本涵蓋率 |

以上都分「全體」與每個類型各算一次。幾個定義：

- **相對報酬**：該股報酬減同一份快照、同類型、有結果的股票的報酬中位數。起點是快照日（含）之前最後一個收盤價，終點是到期日（含）之前最後一個收盤價，用還原權值價格。
- **命中率**：排序百分位高於 50 且相對報酬為正，或低於 50 且為負的比例（剛好 50 或報酬為 0 的不算）。
- **缺結果**：股價在到期日前 7 天以上就中斷（下市、被併購、改代號）的股票不補值，記在 `n_missing`，讓存活者偏誤看得到。
- **提早看**：加 `--horizons 1,3,6,12` 會另外算 1、3、6 個月的 P4 等級相關與命中率，只供參考（分數是在 12 個月驗證的；風險與區間不做提早看）。

每月更新快照後執行（先更新股價）：

```bash
quant/run.sh -m quant.download yahoo --refresh
```

```bash
quant/run.sh -m quant.score_live status
```

```bash
quant/run.sh -m quant.score_live run
```

```bash
quant/run.sh -m quant.score_live summary
```

| 指令 | 做什麼 |
|---|---|
| `status` | 列出每份快照的到期日與狀態：已對答案、到期待算、未到期 |
| `run` | 把到期、還沒記錄的快照算完並附加到紀錄，最後印出彙總。`--snapshot 2026-11-13` 只算一份、`--rescore` 重算並取代舊紀錄、`--horizons 1,3,6,12` 加提早看 |
| `summary` | 彙總所有已對答案的快照（同一個月有多份時只用最後一份）：每月 IC 的平均、為正的比例、Newey-West t 值（期間重疊，落後期數 = 期間 − 1），以及合併所有股票的涵蓋率與五分位表 |

輸出在 `results/live_scores/`：`scorecard.csv`（累積紀錄，每列是快照 × 期間 × 範圍 × 指標，附對照基準）、`detail/<快照>_h<期間>.csv`（每檔股票的預測與實際結果）、`summary.csv`。12 個月的期間互相重疊，累積到約 24 個月的快照之前，t 值參考價值有限。

**試跑（不需資料快取）**：`python3 quant/score_live.py dry-run` 用合成資料做 24 份快照與股價（P4 分數有預測力、「放進 P4」的分數是雜訊、區間約 80%），跑完整個流程並檢查：分兩批對答案（先假裝股價只到 2025-06）、重跑不會重複附加、`--rescore` 會取代舊列、結果要找回埋入的訊號。印出 `PASS` 表示正常。輸出放在 `~/.cache/DecisionNote/quant/live_scores_dryrun/`，不進專案資料夾。

## 取得某檔股票的歷史分數

`run_dev2.scored()` 回傳含所有模型原始分數的面板；`run_dev2.eval_frame(d, samples)` 在指定樣本內做風險配對，P4 的分數是欄位 `M2n`。面板到 2025-12。
