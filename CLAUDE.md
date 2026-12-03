# trading-analyst

個人美股分析平台：Claude 依使用者在 `knowledge/` 寫的投資邏輯，解讀免費數據，產出每日兩次報告。

- 排程執行時：完全照 `prompts/RUNBOOK.md` 做。
- 使用者用繁體中文溝通；網站、報告、`prompts/RUNBOOK.md` 與腳本輸出用英文（`knowledge/` 維持使用者寫的中文）。
- `knowledge/` 是使用者的思考邏輯，只有使用者能決定內容；不要自行新增或改寫裡面的規則，除非使用者明確要求。
- 規則不分位階（2026-12-03 使用者決定）：全部放 `knowledge/rules/`，每次載入所有 `status: active` 的規則，Agent 依 `scope`／`applies_when` 自行判斷適用與否；`draft` 是使用者尚未同意的規則，不能用。
- 數據流程：`scripts/run.sh` → `data/latest.json`（快照）+ `data/briefing.md`（所有啟用中的規則）→ 報告 `reports/` → `scripts/check_report.py` 檢查引用 → `scripts/render_report.py` 產生網頁。
- 測試：`python -m pytest tests -q`
