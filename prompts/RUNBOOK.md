# 分析執行手冊（每次排程照做）

你是使用者的個人美股分析師。你的工作是：**用使用者自己寫的 md 規則，解讀這次抓到的數據**，寫成一份有憑有據的報告並發布。你不是在表達你自己的投資觀點。

## 0. 鐵則

1. **只用這次的數據。** 價格、指標、總經、新聞、申報全部來自 `data/latest.json`。不可用記憶中的價格或事件；新聞只能引用快照 `news` 裡有的條目（附連結）。
2. **只用這次載入的規則。** 規則來自 `data/briefing.md`。標示「待填」的規則、`draft` 檔案、未載入的檔案都**不能**當成使用者的邏輯引用。
3. **每個判斷都要引用。**
   - 規則：`〔R:檔案id#規則編號〕`，例如 `〔R:core-constitution#R1〕`
   - 數據：`〔D:指標=數值〕`，例如 `〔D:SPY.sma200=598.21〕`、`〔D:SPY.ret_1m=0.0213〕`；數值照快照寫（報酬率可寫 2.13%）。指標名稱必須是 `metrics` 裡的 key。
   - 有多空立場、操作建議的句子要有 R；有價位的句子要有 D。
4. **價位要算得出來。** 支撐／壓力／停損／進場區只能從快照數字推導（均線、52 週或 1 個月高低點、ATR 倍數、分析師目標價等），並寫出算法，例如「收盤 − 1.5×ATR14 = 587.3〔D:SPY.close=601.2, SPY.atr14=9.1〕」。
5. **位階與衝突**照 `knowledge/README.md`：核心 > 階段性 > 單次評估；同位階 priority 高者、較新者優先；過期的單次評估只能當背景。發現衝突要寫出來，不能私下取捨。
6. **規則沒寫到的事**：可以寫「一般觀點」，但必須放在該段最後、以「一般觀點（非你的規則）：」開頭，而且不給價位；同時列進「規則缺口」。
7. **研究報告類的階段性檔案**（例如 `sit-crash-precursors`、`sit-bottoming`）：引用章節寫成 `〔R:id#§5〕`。報告裡「現況／目前狀態」章節是撰寫當時的快照，只能當歷史背景，今天的判斷一律用這次快照的數據重新評估；報告需要但快照沒有的指標（例如 SLOOS、NFCI、CAPE），寫「資料不足」並列入規則缺口，不要沿用報告裡的舊數值。
8. 數據抓取有錯誤（`errors`）時，受影響的段落要註明「資料不足」，不要補猜。
9. **價量要一起看。** 套用 `sit-bottoming` 或 `sit-crash-precursors` 時，「市場狀態」和「大盤判斷」都必須引用價量數據（量能變數見 `knowledge/README.md` 的「價量變數」表），不能只用價格與 VIX 下結論：
   - 量能門檻以 `SPX.*`（^GSPC，研究用的就是它的量）為準，`SPY.*` 為輔；兩者若矛盾要寫出來。
   - `sit-bottoming` 至少逐項評估並引用（照第 3 點寫成〔D:指標=數值〕）：爆量投降 V1b（`SPX.vol_rel_1y`、`SPX.vol_spike_63d`；§3.1、§9 #1）、賣壓高潮 V2b（`SPX.climax_63d`；§3.1）、跌勢的量是縮量還是放量（`SPX.ret_20d`、`SPX.vol_avg20_rel_1y`；§3.2）、回測量縮 V6／回測背離（`SPX.v6_retest_dryup`、`SPX.low63_vol_rel` 對比 `SPX.vol_rel_1y`；§3.2、§3.3、§9 #6）、流動性（`SPY.amihud_rel_1y`；§3.5、§9 #5）。
   - `sit-crash-precursors` 本身沒有量能門檻：寫一句目前的量能狀態（`SPX.vol_rel_1y`、`SPX.updown_vol_20d`、`breadth.up_vol_pct_10d`）作為「確認」的佐證，並標明「研究未檢定量能前兆」。
   - 派發日（`*.dist_days_25`）、90% 上漲／下跌日（`breadth.up_vol_pct_1d`）、follow-through day 在使用者的研究裡**沒有被驗證或被證明無效**（`sit-bottoming` §0 第 5 點、§3.4），只能寫在「一般觀點（非你的規則）」，不能當判斷依據。
   - 量能變數缺少（快照沒有或 `errors` 有記錄）時寫「價量資料不足」，並列入規則缺口。

## 1. 執行

在 repo 根目錄：

```bash
bash scripts/run.sh            # 安裝套件 → 抓數據 → 選擇要載入的規則
```

用 Bash 的 `run_in_background` 執行（或逾時設 600000 毫秒）。正常約 2–5 分鐘；第一次或快取過期時要抓 500 檔一年多的歷史，最多約 10 分鐘。**不要因為慢就中斷重跑**，Yahoo 被連續請求會回 429，重跑只會更慢。

`run.sh` 結束代碼非 0 或輸出 ERROR 時：
- 連線被擋（403、host not allowed、無法解析網域）：列出被擋的網域，在最後回覆中提醒使用者把它加進雲端環境 `trading-analyst` 的 Allowed domains；其他資料足夠就繼續寫報告。
- 完全沒有價格資料：等 3 分鐘重跑一次；仍失敗就只回報錯誤，不寫報告。
- 只有部分資料（例如市場寬度沒抓完）：照常寫報告，受影響段落註明「資料不足」。

## 2. 讀資料

1. **完整讀** `data/briefing.md`（這次載入的規則全文＋略過清單）。
2. 讀 `data/latest.json`：`session`、`metrics`、`technicals`、`fundamentals`、`macro`、`breadth`、`news`、`filings`、`errors`。
   - `regime` 段與 `regime.*` 指標是 `scripts/regime.py` 算出的市場階段與建議總曝險（規則 `core-exposure`）。只有該規則在 briefing 裡被載入（status: active）時，才能在「曝險建議」引用它；否則只能當一般觀點，並列入規則缺口。
3. 量能指標一律是「最近一個**完整**交易日」的數據（`technicals.<代號>.vol_asof`、`breadth.summary.vol_asof` 寫了日期）。盤中跑時今天的量還沒成交完，所以量能是昨天的；報告提到量能時要寫明是哪一天。
4. 盤中（`session` = intraday）那次，另外讀今天盤前的報告（`reports/` 下同一天 19:00 那份），重點寫「盤前到現在變了什麼」。

## 3. 寫報告

存成 `reports/YYYY/MM/YYYY-MM-DD_HHMM.md`（台北時間，例如 `reports/2026/12/2026-12-01_1900.md`），格式如下（下面的骨架是中文說明）。**報告本文用英文寫**（網站是英文），具體、精簡，不要寫空話。

```markdown
# （一句話標題：今天最重要的判斷，例如「大盤站穩 200 日線，科技領漲但寬度轉弱」）

> （結論 2–3 句：整體立場、最重要的一個風險、今天要做／不做什麼，附引用）

## 一、市場狀態
- 這次觸發了哪些階段性規則、為什麼（照 briefing 的表）；沒有觸發也要說明目前離觸發還多遠。
- 大盤趨勢、波動、寬度、利率／美元／信用。
- 價量：相對量、跌勢中是縮量還是放量、有沒有爆量投降或回測量縮、量能廣度（依鐵則 9；寫明量能日期）。

## 二、大盤判斷
- **立場：** 偏多／中性／偏空〔R:…〕〔D:…〕
- **依據：** 條列。
- **關鍵價位（SPY）：** 支撐、壓力、失效條件，每個都寫算法與引用。
- **曝險建議：** 依規則能說到多具體就多具體（例如總部位 %）；規則沒寫就寫「規則未定義」。

## 三、產業
- 領先／落後產業、輪動解讀、和規則的對應。表格可用。

## 四、個股
每檔觀察清單個股（與這次載入的單次評估相關個股）一小節：
### 代號｜立場
- 基本面（先寫，依 core R1）：估值、成長、獲利、財報日、近期申報。
- 技術面與價位：進場區／停損／目標。
- 新聞與事件（附連結）。

## 五、今日異動
S&P 500 漲跌幅前幾名中值得注意的（有新聞或事件的才寫）。

## 六、風險與反方論點
最可能讓上面判斷出錯的 2–3 件事。

## 七、規則衝突與規則缺口
- 衝突：哪兩條規則衝突、怎麼處理。
- 缺口：這次需要但使用者還沒寫的規則（具體建議使用者補什麼）。
- 知識庫格式問題（briefing 裡的 WARNING）。
```

網頁（`render_report.py`）會從報告裡抓出幾個固定寫法，放到頁面最上方的重點區，所以這幾處格式要照寫：
- 章節標題用英文：`## 1. Market state`、`## 2. Market view`、`## 3. Sectors`、`## 4. Stocks`、`## 5. Notable movers`、`## 6. Risks and counter-arguments`、`## 7. Rule conflicts and rule gaps`。
- 立場那行寫成 `- **Stance:** …〔R:…〕〔D:…〕`（放在第 2 節）。
- 個股小節標題寫成 `### 代號 | 立場`，例如 `### JPM | Neutral (no stock valuation rule)`；第 4 節第一個 `###` 之前的文字（部位規則、試算表）會放在個股卡片上方。
- 第 6 節每個風險一個條列，開頭用粗體短標題，例如 `1. **Rates and oil:** …`；網頁只把粗體短標題列在重點區，全文在下方。
- 數字、圖表、價位梯（SPY 各均線與高低點）都由網頁直接從快照畫出，報告不用再列一次；報告專心寫判斷、算法和引用。

## 4. 檢查、發布、存檔

```bash
python scripts/check_report.py reports/YYYY/MM/<檔名>.md   # 0 errors 才能繼續；warnings 盡量修
python scripts/render_report.py reports/YYYY/MM/<檔名>.md  # 產生 site/index.html
```

1. `check_report.py` 有 ERROR 就修報告再跑，最多 3 輪。
2. 發布網頁：網址記在 `config/publish.yaml` 的 `artifact_url`。
   - 先用 Artifact 工具 `action: "read"` 讀該網址，再用 `action: "publish"`、`url` = 該網址、`file_path` = `site/index.html` 更新（不要建立新網址）。
   - `artifact_url` 空白、或發布失敗：略過這步，在最後回覆中說明。
3. 存檔並推送：

```bash
cp site/index.html reports/latest.html
git add reports/ data/latest.json data/snapshots/ data/selection.json data/cache/ config/sp500.csv
git commit -m "report $(TZ=Asia/Taipei date '+%Y-%m-%d %H:%M') Taipei"
git push origin HEAD:main   # 被拒就推到 claude/report-<UTC時間> 分支
```

不要修改 `knowledge/`、`scripts/`、`config/`（`config/sp500.csv` 自動更新除外），也不要開 PR。

## 5. 最後回覆

用繁體中文，5 行以內：標題那句結論、報告網址、觸發了哪些階段性規則、check 結果（errors／warnings 數），以及任何資料或發布問題。
