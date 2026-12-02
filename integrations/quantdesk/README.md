# QuantDesk integration

QuantDesk is the user's local machine-learning stock screen (`~/QuantDesk` on their Mac). It ranks ~1,500
S&P 1500 stocks every trading day by how likely each is to beat the average member over the next 25 sessions.
What it is and how far its results can be trusted: [`research/quantdesk/FINDINGS.md`](../../research/quantdesk/FINDINGS.md).
How the analyst may use it: RUNBOOK hard rule 11 and the draft rule `knowledge/core/quantdesk.md`.

## Data flow

```
Mac, Tue–Sat 06:30 Taipei     QuantDesk update (its own launchd job) → ~/QuantDesk/data/latest.json, model_report.json
Mac, after that               integrations/quantdesk/sync_mac.sh → export_snapshot.py → git push to main:
                                data/quantdesk/snapshot.json  (validation, forward record, score bands; ~14 KB)
                                data/quantdesk/scores.csv     (one row per S&P 1500 member; ~300 KB)
Cloud, 18:37 / 22:37 Taipei   scripts/run.sh → scripts/quantdesk.py → data/latest.json: `quantdesk` + qd.* metrics
                              → report (hard rule 11) → render_report.py "Model screen (QuantDesk)" section
```

QuantDesk itself cannot run in the cloud: it needs its price store and trained models in `~/.cache/trading_system`
(outside the QuantDesk folder), 5–6 GB of memory for the weekly retrain, and ~1,500 Yahoo histories a day.

## Does a change on the Mac reach this project?

Not by itself. The cloud report only sees what is committed to this repo.
* **Daily scores:** reach the report once `sync_mac.sh` runs on the Mac (install below). Until then the snapshot
  in the repo is the one exported on 2026-12-02 (scores as of 2026-11-30), and `scripts/quantdesk.py` marks it stale
  after 4 days so the report stops using it.
* **QuantDesk code, models or research changes:** not copied automatically. Ask Claude in a thread connected to the
  Mac ("re-sync QuantDesk") to re-read the folder and update `research/quantdesk/` and this integration.
  If the export format changes (`latest.json` row fields or `model_report.json` keys), `export_snapshot.py` needs the
  same change.

## Install the daily sync on the Mac (one time)

```bash
git clone https://github.com/L625479/trading-analyst.git ~/trading-analyst   # needs GitHub login, e.g. `gh auth login`
bash ~/trading-analyst/integrations/quantdesk/sync_mac.sh                      # test once: should print "pushed …"
sed -e "s#__REPO__#$HOME/trading-analyst#g" -e "s#__HOME__#$HOME#g" \
  ~/trading-analyst/integrations/quantdesk/com.tradinganalyst.quantdesk-sync.plist \
  > ~/Library/LaunchAgents/com.tradinganalyst.quantdesk-sync.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.tradinganalyst.quantdesk-sync.plist
```

The job runs Tue–Sat at 07:15, 09:30 and 15:30 Taipei time, skips while QuantDesk is mid-update, and commits only
when the scores changed. Log: `~/Library/Logs/quantdesk-sync.log`. Remove with
`launchctl bootout gui/$(id -u)/com.tradinganalyst.quantdesk-sync`.

macOS blocks background jobs from Desktop/Documents folders, so keep the clone in the home folder (as QuantDesk does).

## What was imported and what was left out

| Imported | Where |
|---|---|
| Daily scores for S&P 1500 members (score, rank, 5 model scores, agreement, band history, next earnings) | `data/quantdesk/scores.csv` |
| Model validation, nested test, forward-record status, score-band history, paper records | `data/quantdesk/snapshot.json` |
| Digest of the models and 51 research rounds | `research/quantdesk/FINDINGS.md` |
| 42 key validation records (paths shortened, nothing else changed) | `research/quantdesk/validation/` |

| Left out | Why |
|---|---|
| Portfolios, watchlists, `held` flags, chart notes (`config.json`, `data/notes.json`) | Personal |
| `sec_contact` email in `config.json` | Personal |
| Price store, trained models (`~/.cache/trading_system`, outside the folder) | Not reachable, and too large |
| `research/` (8 GB), `data/forward_ledger/` (235 MB), `data/published*`, `data/rankings/`, logs | Size; the snapshot carries the summary |
| `essays/` (188 MB), `sessions/`, `swing/site/`, `web/` | Not needed by the report |
| `trading/` and `tools/` code | Cannot run without the price store; would drift from the Mac copy |
| "US other" stocks (~3,900 non-S&P names) | QuantDesk's own check: the models do not rank them (IC −0.02) |
| Day-trade watch list (R5P1-A trigger prices) | Unvalidated day-trading hypothesis; summary stats only |
| Tiingo key | Never read or copied |
