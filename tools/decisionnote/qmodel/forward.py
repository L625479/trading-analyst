"""Forward test: score the 06 model at today's date each quarter, lock the record, and check results 12 months later.

Purpose: the backtest can only check the rule layer cleanly; the judgment layer (LLM / analyst) has hindsight bias in history,
so it can only be scored on dates whose outcome is still unknown. The forward test also has no survivorship bias (the universe is the constituents on the scoring date).

Each quarter:
  python3 -m qmodel.forward round --refresh      # fresh download → classify → rule layer → pick 40 → judgment template
  (fill in forward/<date>/judgment.yaml per the 06 §4.3 playbooks; evidence must be dated on or before the scoring date)
  python3 -m qmodel.forward lock --date <date>  # validate, combine, write hashes to the ledger; locked files cannot be edited
Any time:
  python3 -m qmodel.forward status
  python3 -m qmodel.forward evaluate           # rounds at least 12 months old: fetch returns and compare rule layer vs full model
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "forward"
ROOT.mkdir(exist_ok=True)


def _early_args():
    """--refresh must set QMODEL_CACHE before importing pit."""
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["round", "lock", "status", "evaluate"])
    ap.add_argument("--date", default=None, help="scoring date (default: today)")
    ap.add_argument("--refresh", action="store_true", help="download fresh data into forward/<date>/cache")
    ap.add_argument("--per-type", type=int, default=5)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    a.date = a.date or date.today().isoformat()
    if a.cmd == "round" and a.refresh:
        cdir = ROOT / a.date / "cache"
        cdir.mkdir(parents=True, exist_ok=True)
        os.environ["QMODEL_CACHE"] = str(cdir)
    return a


TYPES = ["P1_early", "P2_distress_turn", "P3_deep_cyclical", "P4_growth", "P5_cyclical", "P6_quality",
         "P7_defensive_income", "P8_mature_value"]
RELIABLE = ["P1_early", "P4_growth", "P5_cyclical", "P6_quality"]
CORE_MAP = {"acc": "Q1", "lev": "Q2", "g": "Q3", "roic": "Q4", "ep": "Q6", "sh": "Q7", "ear": "Q8", "mom": "Q12"}
# 06 §4.3 per-type "order of attack": factors the judgment layer must answer
REQUIRED = {
    "P1_early": ["Q2", "Q8", "Q7", "Q12"],
    "P2_distress_turn": ["Q2", "Q1", "Q8", "Q3", "Q7"],
    "P3_deep_cyclical": ["Q5", "Q3", "Q2", "Q6", "Q7"],
    "P4_growth": ["Q3", "Q8", "Q6", "Q4", "Q11"],
    "P5_cyclical": ["Q3", "Q5", "Q11", "Q6", "Q7"],
    "P6_quality": ["Q4", "Q3", "Q7", "Q6"],
    "P7_defensive_income": ["Q11", "Q6", "Q3", "Q4", "Q7", "Q9"],
    "P8_mature_value": ["Q3", "Q6", "Q7", "Q8"],
}
MAIN_Q = {
    "P1_early": "Will the cash last until the next milestone that can change the valuation? What are that milestone's odds of success and its value?",
    "P2_distress_turn": "Will the equity go to zero? If not, has the repair path already started, and is it credible?",
    "P3_deep_cyclical": "Where is the industry cycle? Is the supply side showing discipline (output cuts, capex cuts)?",
    "P4_growth": "How long can growth last? How much has the market already priced in?",
    "P5_cyclical": "Are orders and the cycle strengthening or weakening? Is this the early or late part of the cycle?",
    "P6_quality": "How long can excess returns last? Is the moat being eroded?",
    "P7_defensive_income": "Is the yield still attractive versus real rates? Has operating stability been broken?",
    "P8_mature_value": "Is it cheap because it is ignored, or because it is declining (value trap)?",
}
OVERLAY_FACTOR = {"geo": "Q9", "customer": "Q10"}


# ---------------------------------------------------------------- round
def fetch_sp500(dst: Path):
    import csv
    import html
    import re
    import requests
    h = requests.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
                     headers={"User-Agent": "Mozilla/5.0 research"}, timeout=60).text
    tb = h[h.find('id="constituents"'):]
    tb = tb[:tb.find("</table>")]
    out = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", tb, re.S)[1:]:
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
        if len(cells) >= 4:
            out.append(cells[:4])
    if len(out) < 450:
        raise RuntimeError(f"S&P 500 list parse looks wrong ({len(out)} rows)")
    with open(dst, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Symbol", "Security", "Sector", "SubIndustry"])
        w.writerows(out)


def download(universe, pit, F, S):
    for x in ("DFII10", "DGS10", "INDPRO", "BAA10Y"):
        pit.fred(x)
    pit.prices("SPY")
    for i, t in enumerate(universe):
        try:
            cik = S.ticker_to_cik(t)
            if cik:
                pit.raw_facts(cik)
                F.filings_full(cik)
                S.submissions(cik, refresh=True)
            pit.prices(t)
            pit.raw_close(t)
            F.splits(t)
        except Exception as e:  # noqa: BLE001
            print("ERR download", t, e, file=sys.stderr)
        if i % 50 == 0:
            print("download", i, len(universe), flush=True)


def _snap(args):
    t, d = args
    from classifier import data_sec as S
    from . import factors as F
    try:
        cik = S.ticker_to_cik(t)
        return F.snapshot(t, cik, d) if cik else None
    except Exception as e:  # noqa: BLE001
        return {"ticker": t, "as_of": d, "err": str(e)[:150]}


def cmd_round(a):
    import numpy as np
    import pandas as pd
    import yaml
    from classifier import data_sec as S
    from . import archetype_pit as A
    from . import factors as F
    from . import pit
    from .v02b import CORE, prep
    from .v02c import core_score
    from concurrent.futures import ProcessPoolExecutor

    d = a.date
    out = ROOT / d
    out.mkdir(parents=True, exist_ok=True)
    if (out / "LOCKED").exists() and not a.force:
        sys.exit(f"{d} is already locked; use a new date or pass --force")
    if a.refresh:
        print("cache:", pit.CACHE)
        fetch_sp500(pit.CACHE / "sp500.csv")
    universe = [t for t, _ in pit.universe()]
    if a.refresh:
        download(universe, pit, F, S)
    # data cutoff = last SPY trading day
    spy = pit.prices("SPY")
    cutoff = str(spy.index[spy.index <= pd.Timestamp(d)][-1].date())
    print("classify", len(universe), "as of", d, flush=True)
    arch = A.classify_many(universe, d)
    print("snapshot", flush=True)
    with ProcessPoolExecutor(6) as ex:
        rows = [r for r in ex.map(_snap, [(t, d) for t in universe], chunksize=4) if r]
    U = pd.DataFrame(rows)
    U["arch"] = U["ticker"].map(lambda t: (arch.get(t) or {}).get("arch"))
    U["mode"] = U["ticker"].map(lambda t: (arch.get(t) or {}).get("mode"))
    U["overlays"] = U["ticker"].map(lambda t: (arch.get(t) or {}).get("overlays") or [])
    U["arch_why"] = U["ticker"].map(lambda t: (arch.get(t) or {}).get("why"))
    U = U[U["arch"].notna()].copy()
    U["mom_pctl"] = U["mom"].rank(pct=True) * 100
    P = prep(U)
    P["S_type"], cov = core_score(P, ["as_of", "_grp"])
    P["core_cov"] = cov
    p2 = P[["z_acc", "z_ear"]].mean(axis=1) * 4
    P["S_rule"] = np.where(P["arch"].isin(RELIABLE), P["S_type"], np.where(P["arch"] == "P2_distress_turn", p2, np.nan))
    P.loc[P["arch"].isin(RELIABLE) & (P["core_cov"] < 5), "S_rule"] = np.nan
    for n, q in CORE_MAP.items():
        z = P.get("z_" + n)
        P["rq_" + q] = np.floor((z + 0.5).clip(0, 0.9999) * 5) - 2 if z is not None else np.nan
    keep = ["ticker", "as_of", "arch", "arch_why", "mode", "overlays", "mcap", "S_rule", "core_cov"] + [c for c in P.columns if c.startswith("rq_")] + \
           ["g", "g_accel", "dm", "m_ttm", "margin_avg", "ep", "fcf_yield", "div_yield", "evs", "ev_norm_ebit", "nd_ebitda", "accruals",
            "roic_5y_xgw", "sh_chg", "ear", "mom", "mom_pctl", "runway_m", "tips", "tips_6m", "ip_accel"]
    P[[c for c in keep if c in P.columns]].to_pickle(out / "universe.pkl")
    P[[c for c in keep if c in P.columns]].to_csv(out / "universe.csv", index=False)
    # pick 40: random within type (fixed seed, recorded) to avoid cherry-picking
    seed = int(d.replace("-", ""))
    rng = random.Random(seed)
    picks = []
    for t in TYPES:
        pool = sorted(P[(P["arch"] == t) & (P["core_cov"] >= 6)]["ticker"].tolist())
        k = min(a.per_type, len(pool))
        picks += [(x, t) for x in rng.sample(pool, k)]
        print(f"{t}: pool {len(pool)}, picked {k}")
    sel = P.set_index("ticker").loc[[x for x, _ in picks]]
    # judgment-layer template
    tmpl = {"round": d, "data_cutoff": cutoff, "model": "06 v0.2", "rules": [
        "Evidence must be public on or before the scoring date (data_cutoff); every score needs evidence, evidence date and source",
        "score is an integer -2..+2; if undecidable leave null and explain in reason",
        "For the 8 core factors you may write keep_rule: true to accept the rule-layer quintile score",
        "Lock within 14 days of the scoring date (lock); anything later is flagged 'late lock'",
        "Write down both the 'mainstream view' and the 'counter-evidence' to reduce narrative bias"], "stocks": []}
    for t, row in sel.iterrows():
        req = list(REQUIRED[row["arch"]])
        for ov in row["overlays"] or []:
            if ov in OVERLAY_FACTOR and OVERLAY_FACTOR[ov] not in req:
                req.append(OVERLAY_FACTOR[ov])
        rule = {q: (None if pd.isna(row.get("rq_" + q)) else int(row["rq_" + q])) for q in CORE_MAP.values()}
        tmpl["stocks"].append({
            "ticker": t, "arch": row["arch"], "arch_why": row["arch_why"], "overlays": row["overlays"],
            "main_question": MAIN_Q[row["arch"]],
            "rule_layer": {"S": None if pd.isna(row["S_rule"]) else round(float(row["S_rule"]), 2),
                           "status": "validated" if row["arch"] in RELIABLE + ["P2_distress_turn"] else "not validated (neutral)",
                           "quintiles": rule},
            "judgment": {q: {"score": None, "keep_rule": False, "evidence": "", "evidence_date": "", "source": ""} for q in req},
            "consensus_view": "", "counter_evidence": "", "kill_criteria": "", "review_date": "",
            "arch_override": None, "arch_override_reason": "",
        })
    jp = out / "judgment.yaml"
    if jp.exists() and not a.force:
        print("judgment.yaml already exists, not overwritten (pass --force to overwrite)")
    else:
        jp.write_text(yaml.safe_dump(tmpl, allow_unicode=True, sort_keys=False, width=200))
    manifest = {"round": d, "data_cutoff": cutoff, "created": datetime.now().isoformat(timespec="seconds"),
                "cache": str(pit.CACHE), "refreshed": a.refresh, "universe": len(universe), "classified": int(len(P)),
                "seed": seed, "per_type": a.per_type, "picks": picks,
                "type_counts": P["arch"].value_counts().to_dict(), "spec": "qmodel/spec_v0_2.yaml"}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(f"done: {out}  (fill in judgment.yaml, then run lock)")


# ---------------------------------------------------------------- lock
def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def combine(stock: dict) -> dict:
    arch = stock.get("arch_override") or stock["arch"]
    validated = arch in RELIABLE + ["P2_distress_turn"]
    f = {f"Q{i}": None for i in range(1, 13)}
    if validated:
        f.update({q: v for q, v in stock["rule_layer"]["quintiles"].items()})
    used = []
    for q, j in (stock.get("judgment") or {}).items():
        if j.get("keep_rule"):
            used.append(q)
            continue
        if j.get("score") is not None:
            f[q] = int(j["score"])
            used.append(q)
    xs = [v for v in f.values() if v is not None]
    full = sum(xs) / len(xs) if xs else None
    js = [int(j["score"]) for j in (stock.get("judgment") or {}).values() if j.get("score") is not None]
    rule = stock["rule_layer"]["S"] if validated else None
    v = lambda s: None if s is None else ("看多" if s >= 0.5 else ("看空" if s <= -0.5 else "中性"))  # noqa: E731
    return {"ticker": stock["ticker"], "arch": arch, "validated": validated, "rule_S": rule, "rule_call": v(rule) or "中性",
            "judg_S": sum(js) / len(js) if js else None, "full_S": full, "full_call": v(full),
            "confidence": "中" if validated else "低", "n_judged": len(used), "factors": f}


def cmd_lock(a):
    import yaml
    d = a.date
    out = ROOT / d
    jp = out / "judgment.yaml"
    if (out / "LOCKED").exists() and not a.force:
        sys.exit(f"{d} is already locked")
    J = yaml.safe_load(jp.read_text())
    cutoff = J["data_cutoff"]
    problems = []
    for s in J["stocks"]:
        for q, j in s["judgment"].items():
            if j.get("keep_rule"):
                continue
            if j.get("score") is None:
                if not j.get("reason"):
                    problems.append(f"{s['ticker']} {q}: no score and no reason")
                continue
            if int(j["score"]) not in (-2, -1, 0, 1, 2):
                problems.append(f"{s['ticker']} {q}: score out of range")
            if not j.get("evidence") or not j.get("evidence_date"):
                problems.append(f"{s['ticker']} {q}: missing evidence or date")
            elif str(j["evidence_date"])[:10] > cutoff:
                problems.append(f"{s['ticker']} {q}: evidence date {j['evidence_date']} is after the scoring date {cutoff}")
    if problems and not a.force:
        print("\n".join(problems))
        sys.exit(f"{len(problems)} problems; fix them before locking (or pass --force to lock anyway and record the problems)")
    res = [combine(s) for s in J["stocks"]]
    (out / "final.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    late = (date.today() - date.fromisoformat(d)).days > 14
    rec = {"round": d, "locked_at": datetime.now().isoformat(timespec="seconds"), "late_lock": late,
           "problems": problems, "sha256_judgment": _sha(jp), "sha256_final": _sha(out / "final.json"),
           "sha256_universe": _sha(out / "universe.pkl")}
    (out / "LOCKED").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    led = ROOT / "ledger.jsonl"
    with open(led, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    for r in res:
        print(f"{r['ticker']:6} {r['arch'][:12]:12} rules {r['rule_call']:3} full {r['full_call'] or '—'} ({'' if r['full_S'] is None else round(r['full_S'], 2)})")
    print("locked; hashes appended to forward/ledger.jsonl" + ("  ⚠ late lock" if late else ""))


# ---------------------------------------------------------------- status / evaluate
def cmd_status(a):
    for p in sorted(x for x in ROOT.iterdir() if x.is_dir()):
        st = "locked" if (p / "LOCKED").exists() else ("awaiting judgment" if (p / "judgment.yaml").exists() else "incomplete")
        due = (date.fromisoformat(p.name) + timedelta(days=365)).isoformat()
        ok = "can evaluate" if date.today().isoformat() >= due else f"can evaluate after {due}"
        if (p / "LOCKED").exists():
            rec = json.loads((p / "LOCKED").read_text())
            if _sha(p / "judgment.yaml") != rec["sha256_judgment"]:
                st += " ⚠ judgment.yaml was modified after locking"
        print(p.name, st, ok)


def _fwd_ret(ticker, d0, d1):
    import yfinance as yf
    h = yf.Ticker(ticker).history(start=d0, end=(date.fromisoformat(d1) + timedelta(days=7)).isoformat(), auto_adjust=True)["Close"]
    if h.empty:
        return None
    h.index = h.index.tz_localize(None)
    a = h[h.index >= d0]
    b = h[h.index <= d1]
    return None if a.empty or b.empty else float(b.iloc[-1] / a.iloc[0] - 1)


def cmd_evaluate(a):
    import numpy as np
    import pandas as pd
    rows = []
    for p in sorted(x for x in ROOT.iterdir() if x.is_dir() and (x / "LOCKED").exists()):
        d0 = p.name
        d1 = (date.fromisoformat(d0) + timedelta(days=365)).isoformat()
        if date.today().isoformat() < d1:
            continue
        U = pd.read_pickle(p / "universe.pkl")
        rc = p / "returns.csv"
        if rc.exists():
            R = pd.read_csv(rc)
        else:
            spy = _fwd_ret("SPY", d0, d1)
            R = pd.DataFrame([{"ticker": t, "ret": _fwd_ret(t, d0, d1)} for t in U["ticker"]])
            R["xret"] = R["ret"] - spy  # stocks missing returns (delisted/acquired) are kept as NaN and listed separately
            R.to_csv(rc, index=False)
        U = U.merge(R, on="ticker", how="left")
        U["rel"] = U["xret"] - U["xret"].median()
        fin = pd.DataFrame(json.loads((p / "final.json").read_text())).merge(U[["ticker", "rel"]], on="ticker", how="left")
        for _, r in fin.iterrows():
            rows.append({"round": d0, **{k: r[k] for k in ("ticker", "arch", "validated", "rule_S", "judg_S", "full_S", "rel")}})
        # rule layer across the whole universe (true out-of-sample)
        g = U[["S_rule", "rel"]].dropna()
        print(f"{d0} universe rule-layer IC {g.S_rule.rank().corr(g.rel.rank()):.3f} (n={len(g)}); missing returns {int(U.ret.isna().sum())}")
    if not rows:
        print("no round is 12 months old yet")
        return
    D = pd.DataFrame(rows)

    def hit(col):
        g = D[[col, "rel"]].dropna()
        b, s = g[g[col] >= 0.5], g[g[col] <= -0.5]
        n = len(b) + len(s)
        return n, (((b.rel > 0).sum() + (s.rel < 0).sum()) / n) if n else np.nan

    rep = ["# Forward test report", "", f"Updated: {date.today()}", "", "| Model | Calls | Hit rate | IC |", "|---|--:|--:|--:|"]
    for col, name in (("rule_S", "Rule layer"), ("judg_S", "Judgment layer only"), ("full_S", "Full model")):
        n, h = hit(col)
        g = D[[col, "rel"]].dropna()
        ic = g[col].rank().corr(g.rel.rank()) if len(g) > 5 else np.nan
        rep.append(f"| {name} | {n} | {h:.1%} | {ic:.3f} |")
    rep += ["", "Judgment-layer value = full model − rule layer. Fewer than 100 calls is not enough to draw conclusions.", ""]
    (ROOT / "report.md").write_text("\n".join(rep))
    D.to_csv(ROOT / "evaluated.csv", index=False)
    print("\n".join(rep))


if __name__ == "__main__":
    args = _early_args()
    {"round": cmd_round, "lock": cmd_lock, "status": cmd_status, "evaluate": cmd_evaluate}[args.cmd](args)
