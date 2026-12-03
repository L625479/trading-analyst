# trading-analyst

個人美股分析平台：Claude 依使用者在 `knowledge/` 寫的投資邏輯，解讀免費數據，產出每日兩次報告。

- 排程執行時：完全照 `prompts/RUNBOOK.md` 做。
- 使用者用繁體中文溝通；網站、報告、`prompts/RUNBOOK.md` 與腳本輸出用英文（`knowledge/` 維持使用者寫的中文）。
- `knowledge/` 是使用者的思考邏輯，只有使用者能決定內容；不要自行新增或改寫裡面的規則，除非使用者明確要求。
- 數據流程：`scripts/run.sh` → `data/latest.json`（快照）+ `data/briefing.md`（本次載入的規則）→ 報告 `reports/` → `scripts/check_report.py` 檢查引用 → `scripts/render_report.py` 產生網頁。
- 交易 skill：使用者收集的第三方 skill 放在 `.claude/skills/`（清單 `config/skills.yaml`，用法 `prompts/SKILLS.md`，全部 74 個的盤點 `docs/skills-inventory.md`）。它們不是使用者的規則，`knowledge/` 永遠優先；本機資料夾更新後用 `scripts/sync_skills.py` 重新同步。
- 測試：`python -m pytest tests -q`
