# Trading skills: what to use where

The user collected these skills (third-party, from their `trading-skill-packages` folder). They add
frameworks and extra market readings to the report. **They are not the user's rules**: `knowledge/` decides
every stance, exposure and position size; a skill can only support, question or add detail. RUNBOOK hard
rule 11 has the citation rules. The full 74-skill inventory, with why the others are not wired in, is
`docs/skills-inventory.md`.

Files: `.claude/skills/<name>/SKILL.md` (the Skill tool loads these), wiring in `config/skills.yaml`,
runner `scripts/run_skills.py` (called by `run.sh`), outputs in `data/latest.json` → `skills` and
`skill.*` metrics, full JSON in `data/skills/<name>.json`.

## By report section

| Report section | Skill | Mode | Use it for | Cite |
|---|---|---|---|---|
| 1. Market state | `macro-regime-detector` | auto | 1–2 year cross-asset regime: concentration vs broadening (RSP/SPY), curve, credit (HYG/LQD), size (IWM/SPY), stock-bond, cyclical vs defensive (XLY/XLP) | `skill.macro_regime.*` |
| 1. Market state | `uptrend-analyzer` | auto | Share of all US stocks in an uptrend and its trend; complements `breadth.pct_above_200d` (S&P 500 only) | `skill.uptrend.*` |
| 1. Market state | `market-breadth-analyzer` | auto | 0–100 breadth health score. Blocked until `tradermonty.github.io` is an allowed host | `skill.breadth_score.*` |
| 3. Sectors | `sector-analyst` | auto | Sector uptrend ranking, cyclical vs defensive, cycle-phase estimate; compare with the ETF returns in the snapshot | `skill.sector.*` |
| 4. Stocks | `us-stock-analysis` | method | Checklist for the fundamentals paragraph (business quality, growth, margins, balance sheet, valuation vs peers, risks), filled from `fundamentals`/`filings` | `〔S:us-stock-analysis〕` |
| 5. Movers, 6. Risks | `market-news-analyst` | method | Rank the snapshot's `news` by likely market impact and check the actual price reaction in the snapshot | `〔S:market-news-analyst〕` |
| Publish | `data-quality-checker` | check | Before publishing: weekday/date, unit and scale mistakes in the report | not cited |

`auto` skills run every time and their numbers are `skill.<key>.*` metrics; their string values (e.g.
`skill.macro_regime.regime=contraction`) are cited the same way. `method` skills have no script: use the
framework in SKILL.md and its `references/`, with snapshot data only.

## How to weigh them against the user's rules

1. **Rule first, skill second.** Write the rule-based judgment, then add the skill reading as support or as
   a counter-signal, e.g. "The uptrend ratio agrees: 15.3% of US stocks are in an uptrend〔D:skill.uptrend.ratio=0.1529〕〔S:uptrend-analyzer〕."
2. **Disagreement is a finding.** If a skill points the other way from a loaded rule, keep the rule's call,
   mention the skill's view in section 6 (risks) and log the conflict in section 7.
3. **Exposure numbers from skills are never used.** `uptrend-analyzer`, `market-breadth-analyzer` and others
   print exposure bands ("Defensive 30–60%"). They are left out of the metrics on purpose; `core-exposure`
   (`regime.exposure`) is the only exposure cap.
4. **Regime words differ.** `macro-regime-detector`'s regimes (Concentration / Broadening / Contraction /
   Inflationary / Transitional, 1–2 year horizon) are not the user's market phases in `core-exposure`
   (Expansion / Late / Correction / Bear / Recovery). Never map one onto the other; quote each by its own name.
5. **Third-party data.** The uptrend and sector CSVs come from a public GitHub dataset (TraderMonty), not
   point-in-time and not survivorship-free. Give the data date (`skills.items.<name>.as_of`) when citing.
6. **No web search.** Some SKILL.md files tell Claude to WebSearch or to read chart images. In a scheduled run
   ignore those steps (hard rule 1); use only snapshot data.

## Known conflicts with the user's knowledge base

| Skill (not wired) | Conflict |
|---|---|
| `ftd-detector`, `ibd-distribution-day-monitor`, `market-top-detector` | Built on follow-through days and distribution days, which `sit-bottoming` (§0 point 5, §3.4) found unvalidated. RUNBOOK hard rule 9 allows them only as "General view (not your rule)". |
| `exposure-coach`, `stanley-druckenmiller-investment` | Produce their own exposure ceiling or allocation; `core-exposure` already defines exposure. |
| `position-sizer` | Its own sizing method; `core-position-risk` defines size and stops. |
| `technical-analyst` | Technical stance from charts; core R1 limits technicals to entry/exit levels. |
| `market-environment-analysis`, `scenario-analyzer`, `us-market-bubble-detector` | Need WebSearch or data the snapshot lacks (put/call, margin debt, IPO counts). |

## Re-sync when the user's folder changes

The cloud run can't see the user's Mac. After the local folder changes, a thread with access to it (or the
user on their Mac) runs:

```bash
python scripts/sync_skills.py ~/Desktop/trading-skill-packages          # dry run: what changed, new skills
python scripts/sync_skills.py ~/Desktop/trading-skill-packages --apply  # copy the wired-in ones
python -m pytest tests -q
```

and commits `.claude/skills/`. New skills are listed as "not wired"; add them to `config/skills.yaml` and this
file to use them.
