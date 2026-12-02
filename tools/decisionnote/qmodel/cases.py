"""Case backtest: compute the rule-layer factors and composite at each historical date, then layer on the LLM-judged scores from llm_layer.yaml.

python3 -m qmodel.cases
Output: .cache/cases.json, and a table printed to the terminal.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import yaml

from classifier import data_sec as S
from . import factors as F
from . import pit
from .backtest import _fwd

HERE = Path(__file__).resolve().parent


CORE_MAP = {"acc": "Q1", "lev": "Q2", "g": "Q3", "roic": "Q4", "ep": "Q6", "sh": "Q7", "ear": "Q8", "mom": "Q12"}
RELIABLE = ["P1_early", "P4_growth", "P5_cyclical", "P6_quality"]
_V2 = {}


def v02_rule(m, arch, near):
    import numpy as np
    from .v02b import CORE
    if "d" not in _V2:
        _V2["d"] = pd.read_pickle(pit.CACHE / "v02_final_12m.pkl")
    d = _V2["d"]
    peers = d[(d.as_of == near) & (d.arch == arch)]
    if len(peers) < 15:
        peers = d[d.as_of == near]
    mm = dict(m)
    nde = mm.get("nd_ebitda")
    mm["nd_ebitda_c"] = None if nde is None else max(-5, min(10, nde))
    if (mm.get("ebitda") or 1) <= 0 and (mm.get("debt") or 0) > 0:
        mm["nd_ebitda_c"] = 10
    use = list(CORE) if arch in RELIABLE else (["acc", "ear"] if arch == "P2_distress_turn" else [])
    quint, zs = {}, []
    for n in CORE:
        col, sgn = CORE[n]
        x = mm.get(col)
        pv = peers[col].replace([np.inf, -np.inf], np.nan).dropna()
        if x is None or len(pv) < 10:
            continue
        pct = ((sgn * pv) < sgn * x).mean() + 0.5 * ((sgn * pv) == sgn * x).mean()
        quint[CORE_MAP[n]] = int(min(4, int(pct * 5)) - 2)
        if n in use:
            zs.append(pct - 0.5)
    S = (sum(zs) / len(zs) * 4) if zs else None
    status = "已驗證" if arch in RELIABLE or arch == "P2_distress_turn" else "規則層未通過驗證（只給中性）"
    if arch not in RELIABLE and arch != "P2_distress_turn":
        quint = {}
    return {"S": S, "quint": quint, "status": status}


def run():
    L = yaml.safe_load((HERE / "llm_layer.yaml").read_text())
    panel = pd.read_pickle(pit.CACHE / "panel.pkl")
    out = []
    spy = pit.prices("SPY")["Close"]
    for c in L["cases"]:
        t, d, arch = c["ticker"], c["date"], c["arch"]
        cik = S.ticker_to_cik(t)
        m = F.snapshot(t, cik, d)
        near = min(panel["as_of"].unique(), key=lambda x: abs((pd.Timestamp(x) - pd.Timestamp(d)).days))
        moms = panel[panel["as_of"] == near]["mom"].dropna()
        if m.get("mom") is not None and len(moms) > 50:
            m["mom_pctl"] = float((moms < m["mom"]).mean() * 100)
        arches = json.loads((pit.CACHE / "archetypes.json").read_text())
        from .backtest import arch_key
        pit_arch = (arches.get(arch_key(t, d)) or {}).get("arch")
        if pit_arch is None:
            from .archetype_pit import _one
            pit_arch = (_one(t).get(arch_key(t, d)) or {}).get("arch")
        rules_pit_S = None
        if pit_arch and pit_arch != arch:
            rules_pit_S, _ = F.composite(F.factor_scores(m, pit_arch), F.SPEC["weights"][pit_arch], pit_arch)
        fs = F.factor_scores(m, arch)
        rules_S, cov = F.composite(fs, F.SPEC["weights"][arch], arch)
        full = dict(fs)
        for k, v in (c.get("llm") or {}).items():
            full[k] = v["score"]
        w = dict(F.SPEC["weights"][arch])
        for ov in c.get("overlays", []):  # triggered overlay: Q9/Q10 get weight 10
            w[ov] = F.SPEC["overlay_weight"]
        full_S, cov2 = F.composite(full, w, arch)
        # v0.2: rule core = percentile of the 8 core signals against same-type peers on the nearest date; P2 uses accruals + earnings reaction; P3/P7/P8 have no validated rule model
        v2 = v02_rule(m, arch, near)
        f2 = {q: None for q in F.FACTORS}
        if v2["quint"]:
            f2.update(v2["quint"])
        for k, v in (c.get("llm") or {}).items():
            f2[k] = v["score"]
        xs = [v for v in f2.values() if v is not None]
        full_v02 = sum(xs) / len(xs) if xs else None
        px = pit.prices(t)["Close"]
        r = _fwd(px, d, 365)
        rs = _fwd(spy, d, 365)
        out.append({"ticker": t, "date": d, "arch": arch, "pit_arch": pit_arch, "rules_pit_S": rules_pit_S, "rules": fs, "rules_S": rules_S, "full": full, "full_S": full_S, "rule_v02": v2["S"], "rule_v02_status": v2["status"], "full_v02": full_v02, "f_v02": f2,
                    "ret12": r, "xret12": (r - rs) if r is not None and rs is not None else None,
                    "group": c.get("group"), "note": c.get("note")})
    (pit.CACHE / "cases.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    v = lambda s: "看多" if s is not None and s >= 0.5 else ("看空" if s is not None and s <= -0.5 else "中性")  # noqa: E731
    for o in out:
        x = o["xret12"]
        r2 = o["rule_v02"]
        print(f"{o['ticker']:5} {o['date']} {o['arch'][:12]:12} pit={str(o['pit_arch'])[:6]} v01規則 {o['rules_S']:+.2f} {v(o['rules_S'])} v01完整 {o['full_S']:+.2f} {v(o['full_S'])} | "
              f"v02規則 {'  —  ' if r2 is None else f'{r2:+.2f}'} {v(r2) if r2 is not None else '中性'} v02完整 {o['full_v02']:+.2f} {v(o['full_v02'])} | 12m超額 {x if x is None else f'{x:+.0%}'}")
    return out


if __name__ == "__main__":
    run()
