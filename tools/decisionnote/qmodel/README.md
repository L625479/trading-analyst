# qmodel｜質性綜合模型的規則層與回測

對應文件：[06_質性分析模型.md](../06_質性分析模型.md)。依賴同層的 `classifier/`（v0.3）。

## 重跑回測

在 `DecisionNote` 資料夾下執行：

```bash
export SEC_USER_AGENT="你的名字 你的email"
```

```bash
python3 -m qmodel.pit
```

```bash
./qmodel/run_all.sh
```

```bash
python3 -m qmodel.evaluate
```

```bash
python3 -m qmodel.v02c && python3 -m qmodel.v02_final
```

```bash
python3 -m qmodel.events && python3 -m qmodel.cases
```

1. `pit`：下載 SEC XBRL 原始事實（含申報日）、股價、FRED（約 10 分鐘）。
2. `run_all.sh`：完整申報清單 → 每年 4/30 時點正確分類 → 回測面板（約 30 分鐘）。
3. `evaluate`：v0.1（事前登記）對照組比較。
4. `v02c`、`v02_final`：v0.2 研發比較與最終結果。
5. `events`、`cases`：事件 × 類型矩陣；16 個案例。

需要套件：`pandas numpy yfinance requests pyyaml`。

## 檔案

| 檔案 | 用途 |
|---|---|
| `spec_v0_1.yaml` | v0.1 事前登記（凍結） |
| `spec_v0_2.yaml` | v0.2 規格與回測摘要 |
| `v02_hypotheses.md` | 看到 v0.1 結果前寫下的 v0.2 候選修正 |
| `pit.py` | 時點正確資料層：XBRL 只用 `filed <= 評分日` 的數字；單季序列；股價；FRED |
| `factors.py` | v0.1 的 12 因子規則、通用清單對照組、市值（申報股數 × 股價，已調整分割，含股數單位修復）、8-K 事件 |
| `archetype_pit.py` | 把 classifier 的資料層換成時點正確版本，每年 4/30 重新分類 |
| `backtest.py` | 面板：每季底的快照＋未來 6、12 個月超額報酬 |
| `evaluate.py` | IC、Newey-West t 值、命中率、依類型與依因子分析 |
| `v02.py`、`v02b.py`、`v02c.py` | v0.2 研發過程（百分位評分、學習權重、比較對象與可信度閘門） |
| `v02_final.py` | v0.2 最終規則層的整體、逐類型、逐年、五分組結果 |
| `events.py` | 類型專屬訊號的開發期挑選→驗證期測試；事件 × 類型矩陣 |
| `llm_layer.yaml` | 案例的判讀層分數與證據 |
| `cases.py` | 案例回測 |
| `forward.py`、`forward/` | 前瞻測試：每季評分、鎖定、12 個月後評估（見 `forward/PROTOCOL.md`） |
| `analyze.py` | 單一個股分析：分類 → 觀點偵測 → 同類型同業的規則層 → 近期申報與股價異動、最新一季數字、排雷 → 判讀範本 → HTML／PDF 報告（輸出在專案根目錄 `reports/`，紀錄在 `reports/ledger.jsonl`；`--track` 列出報告後的股價表現） |
| `.cache/` | 下載與結果（約 140MB，可刪，刪了會重新下載） |

## 2026-11-16：股數單位修復

部分公司的 XBRL 股數以千股或百萬股申報，時點市值會小一千倍或一百萬倍。`factors.py` 的 `shares_pit` 現在會用日週轉率（63 日平均成交金額 ÷ 市值）偵測並修復，無法判斷時回傳空值（規則見 06 第 12 節）。未修復的原始值可用 `factors._shares_raw` 取得。

回測面板已用修復後的資料重建。舊面板保留為 `.cache/panel_before_mcapfix.pkl`，前後比較與重跑方式：

```bash
quant/run.sh -m quant.rerun06 diff
```

`quant/rerun06.py` 從本機快取（`~/.cache/DecisionNote/`）重建面板並重跑本資料夾的評估腳本，輸出在 `quant/results/rerun06/`。類型（`archetypes.json`）沒有重分；前瞻測試第一輪已鎖定，沒有動。

## 已知限制

- 時點市值用申報的稀釋加權股數：快速增資的公司股數落後、多重股權結構只算到申報的那一類，市值可能低估數倍。

- 股票池是現有成分股，有存活者偏誤。
- 分析師預估、放空、機構持股、歷年 10-K 文字沒有時點正確的免費資料，回測中為空。
- 類型用 classifier v0.3 的時點正確分類，有已知錯誤（06 第 9.5 節）。
