# DecisionNote in trading-analyst

DecisionNote is the user's single-stock research tool (local folder `~/Desktop/DecisionNote` on their Mac). This folder is a copy of its code and research documents, imported on 2026-12-02, so the cloud report can use it. The original README (Chinese) is `README.md` next to this file.

## What the tool does

1. **Classifies a US stock into a type** (`classifier/`, v0.3, calibrated thresholds). From SEC EDGAR XBRL financials, 10-K text and Yahoo market data it labels 16 dimensions, then reduces them to one archetype (P1 early, P2 distress/turnaround, P3 deep cyclical, P4 high growth, P5 cyclical, P6 quality compounder, P7 defensive income, P8 mature value), a market mode (fundamentals / sentiment-flow / event) and up to two risk overlays (geopolitics, customer concentration, high beta, leverage...). Out-of-sample accuracy about 77–80% for the archetype.
2. **Tells the analyst how to analyse that type** (`06_質性分析模型.md`): one main question per type, an order of attack, evidence-graded readings of the same event by type (2014–2025 backtest, 418 stocks), and kill conditions.
3. **Scores the stock against same-type peers** (`qmodel/`, 8-signal rule layer). Validated only for P4 (and P2 with a discount); comparison-only for P5/P6; not used for the rest.
4. **Quant snapshot** (`quant/`, doc 07): monthly snapshot of ~1,140 US stocks with a risk position (vol quintile, valid for all types), an 80% 12-month relative-return range, and a growth rank that passed hold-out validation only for P4.
5. **Writes a full single-stock research report** (`python -m qmodel.analyze TICKER`): Chinese HTML with peer table, recent filings, price shocks, red flags and a `judgment.yaml` template for the qualitative part.

All data sources are free: SEC EDGAR, Yahoo (yfinance), FRED. No API keys. SEC asks for a contact in the User-Agent; the scripts default to a generic string, override with `SEC_USER_AGENT`.

## How this repo uses it

| Piece | File | Status |
|---|---|---|
| Watchlist type profiles (type, main question, peer-score trust, risk position, range, P4 rank) | `scripts/stock_types.py` → `data/stock_types.json` | Works now; ~15 s for 6 tickers, profiles reused for 7 days |
| Citable metrics in the snapshot (`TICKER.dn_type`, `dn_risk_q`, `dn_dd35_rate`, `dn_range_lo/hi`, `dn_growth_pctl`) | `scripts/stock_types.py --merge data/latest.json` | Works now |
| How the analyst must use it | `knowledge/core/stock-typing.md` (`core-stock-typing`, cite `#§4.4` etc.) | Active core file, loaded every run |
| Website block on each watchlist card | `stock_types.card_html()` + `CARD_CSS` | Written and previewed on the PR #6/#7 dashboard; not wired yet |
| Full deep-dive report for one ticker | `cd tools/decisionnote && python -m qmodel.analyze VRT` | Runs in the cloud env (~3 min first time, builds the peer snapshot) |

### Wiring planned after PR #6/#7 merge

These files are being rewritten by the open PRs, so they were left untouched here. After #7 merges, apply:

1. `scripts/run.sh`, after the regime step:
   `$PY scripts/stock_types.py --merge data/latest.json || echo "WARNING: stock_types.py failed; stock sections must say type data is missing"`
2. `prompts/RUNBOOK.md`, stock section: open each stock with its type and main question from `stock_types` and cite `〔R:core-stock-typing#§4.x〕〔D:TICKER.dn_type=…〕`; add `data/stock_types.json` to the `git add` line.
3. `scripts/render_report.py`, `stock_cards()`: append `card_html((snap.get("stock_types") or {}).get("tickers", {}).get(s))` after the `<dl class="kv">` block, and add `CARD_CSS` to the page `<style>`. Preview: `/mnt/project-files/trading-analyst-preview/decisionnote/`.

## What was imported and what was not

Imported (89 files, 2.2 MB, hashes in `MANIFEST.sha256`): docs 01–07, `taxonomy_spec.yaml`, the analyze-stock skill, all code in `classifier/`, `qmodel/`, `quant/`, threshold files and labelled samples, index constituent lists, the forward-test round 2026-11-16 (peer universe, locked answers), the quant snapshot `quant/results/live/2026-11-13.json`, `q02_selection_frozen.yaml`.

Not imported:

- Download caches (`classifier/.cache`, `~/.cache/DecisionNote`, ~140 MB): rebuilt on demand.
- Research outputs (`quant/results/*.csv`, `rerun06/`, `classifier/reports/` run files): reproducible, only the docs' conclusions are needed.
- Past single-stock reports (`reports/ABT, AVGO, MU, NVDA`, including 2 MB PDFs, `judgment.yaml` write-ups and `reports/ledger.jsonl`) and the forward-test write-up (`qmodel/forward/2026-11-16/judgment.yaml`, `fill_2026-11-16.py`). These are the user's own research records; ask before copying them.
- No secrets, keys or `.env` files exist in the folder.

## Keeping it in sync with the Mac

Nothing syncs automatically. The cloud runs only see this repo. When the user changes DecisionNote locally:

1. In a thread with the DecisionNote folder connected, hash the local files with the `find … | sha256sum` selection in `sync_check.sh` (or run `bash tools/decisionnote/sync_check.sh <folder>` wherever both copies are visible). It prints CHANGED / NEW / GONE against `MANIFEST.sha256`.
2. Stage the changed files, copy them here, regenerate `MANIFEST.sha256` (`find . -type f ! -name MANIFEST.sha256 ! -name .gitignore ! -name IMPORT.md ! -name sync_check.sh | sed 's|^\./||' | sort | xargs sha256sum > MANIFEST.sha256`), run `python -m pytest tests -q`, open a PR.
3. If `06_質性分析模型.md` §4.2–§5.2 or `qmodel/analyze.py` `SCORE_STATUS` changed, update `knowledge/core/stock-typing.md` and the label tables in `scripts/stock_types.py` to match.

## Upkeep the tool needs

- **Quant snapshot (monthly):** `quant/results/live/2026-11-13.json` goes stale after 35 days (2026-12-18). Rebuilding downloads ~1,140 stocks (~1 hour): on the Mac with `quant/run.sh -m quant.download yahoo --refresh`, `quant.download sec --refresh`, `quant.live build`, then re-sync; or later as a monthly cloud job.
- **Forward-test round (quarterly, mid Feb/May/Aug/Nov):** `python -m qmodel.forward round --refresh` refreshes the peer universe. First scoring against round 2026-11-16 is due 2027-11-16.
- Known gaps (from the tool's own docs): survivorship bias, no point-in-time holdings/short/analyst data, financials (G2) not backtested, 8 tickers without a CIK.
