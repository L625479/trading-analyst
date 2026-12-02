# Round 44 result: the tone of earnings press releases does not predict 25-session returns among S&P members

Protocol (written before any signal was computed, with two notes added before stage A): `round44_protocol.md`.
Code: `tools/optimize/text44.py`; tests `tests/test_text44.py`. Outputs: `research/round44/` (`counts_sp.jsonl` holds
word counts only, `stageA.json`, `frame_sp_text.parquet`, `fetch.log`).

## Decision: stage A fails; round 44 ends with no candidate

Nothing in production, the Time Machine or the forward record changed. Stage A needs every criterion, and both
signals fail on the S&P set alone, so:
* the other-US replication set was not downloaded (the rule the user approved on 2026-11-12);
* stage B (gate 1) and gate 2 were not run.

| Stage A, S&P members every 5th session, 2005-2026 (1,090 days), Newey-West t (10 lags) | DTONE (primary) | TONE |
|---|---|---|
| 1. Rank IC, needs t >= 2.24 | +0.0016 (t 0.56) **fail** | +0.0060 (t 1.16) **fail** |
| 2. Positive in 2005-2015 / 2016-2020 / 2021+ | +0.0005 / +0.0026 / +0.0028 (pass) | +0.0125 / +0.0011 / **-0.0025** **fail** |
| 3. After round 31's controls (ensemble, volatility, momentum, 1-month return, dollar volume), needs t >= 2 | +0.0024 (t 0.86) **fail** | +0.0051 (t 1.24) **fail** |
| 4. Other-US replication | not run | not run |

* **Signals:** TONE is (positive - negative) / (positive + negative) Loughran-McDonald words in each 8-K Item 2.02
  press-release exhibit. DTONE is TONE minus the same company's previous release, if that was filed within 200 days.
  Each is usable from the session after the filing and valid for 100 days.
* **Coverage:** 85% of member-days in 2005, 92-97% from 2008 on, so the failure is not missing data.
* **The data:** 117,446 S&P filings. 121 failed on the first pass (transient index or document errors); all were
  retried successfully, so no filing is left out.

## What this means

DTONE's IC is about one-fifteenth of the model's own (0.0264), and it is no larger once the usual factors are
removed. TONE's small effect sits in 2005-2015 and turns negative after 2021. Earnings-release tone, measured this
way, adds nothing to the ranking that can be found honestly. No variant (another dictionary, horizon or weighting)
will be tried on this data after seeing these results.

## Trial ledger

Two signals were tested (N = 389 -> 391); no candidate reached gate 1 (`trial_ledger_2026-10-30.md`, row 44).

## Deviations and limitations

* The protocol's frame is round 42's, built before the 244 Tiingo histories were added on 2026-11-12. Their
  presence matters for gate 1 ("positive on the Tiingo-augmented history"), which was not reached.
* Tone is measured by word counts only. Context, negation and the numbers in the release (the earnings surprise)
  are not captured.
* The download stopped twice when the Mac slept. Every failed filing was fetched again, so the record is complete.
