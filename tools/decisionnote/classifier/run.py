"""分類主程式。

用法（在 DecisionNote 資料夾下執行）：
    python3 -m classifier.run AMAT KO MU            # 分類指定代號
    python3 -m classifier.run --golden              # 分類黃金樣本全部代號
    python3 -m classifier.run --golden --params calibrated
    python3 -m classifier.run AMAT --as-of 2024-06-30   # 財報資料只用該日前申報者（市場資料仍是現在的快照）

輸出：classifier/reports/ 下的 metrics_*.json、classification_*.json、classification_*.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import traceback
import warnings
from datetime import date
from pathlib import Path

import yaml

from . import data_market as DM
from . import metrics as MT
from . import reduce as RD
from . import rules as RU

HERE = Path(__file__).resolve().parent
REPORTS = HERE / "reports"
REPORTS.mkdir(exist_ok=True)


def load_params(which: str = "default") -> dict:
    p = HERE / f"params_{which}.yaml"
    if not p.exists():
        p = HERE / "params_default.yaml"
    return yaml.safe_load(p.read_text())


def golden_tickers(set_name: str = "golden") -> list[str]:
    return list(yaml.safe_load((HERE / f"{set_name}_set.yaml").read_text())["tickers"].keys())


def classify(m: dict, P: dict) -> dict:
    G, D = RU.classify_dims(m, P)
    red = RD.reduce(m, G, D, P)
    return {"ticker": m["ticker"], "name": m.get("name"), "industry": m.get("industry"), "gates": G, "dims": D, **red}


def code_line(c: dict) -> str:
    inst = c["gates"]["G1_instrument"]
    tags = []
    if c["gates"].get("G2_financial"):
        tags.append("金融業")
    if c["gates"].get("G5_accounting_red_flag"):
        tags.append("會計紅旗")
    a = c["archetype"]["id"] or "—"
    mo = c["mode"]["id"] or "—"
    ov = ", ".join(o["id"] for o in c["overlays"]) or "—"
    return f"{c['ticker']:6s} | {inst}{'/' + '/'.join(tags) if tags else ''} | {a} | {mo} | [{ov}]"


def collect(tickers, as_of=None, refresh=False):
    macro = DM.macro_weekly(refresh)
    out, errors = {}, {}
    for i, t in enumerate(tickers, 1):
        try:
            out[t] = MT.build(t, as_of, refresh, macro)
            print(f"[{i}/{len(tickers)}] {t} ok", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            errors[t] = f"{type(e).__name__}: {e}"
            print(f"[{i}/{len(tickers)}] {t} FAILED {errors[t]}", file=sys.stderr)
            traceback.print_exc(limit=2, file=sys.stderr)
    return out, errors


def flat_row(c: dict) -> dict:
    row = {"ticker": c["ticker"], "name": c.get("name"), "industry": c.get("industry"),
           "instrument": c["gates"]["G1_instrument"], "financial": c["gates"]["G2_financial"],
           "data_insufficient": c["gates"]["G3_data_insufficient"], "untradable": c["gates"]["G4_untradable"],
           "accounting_red_flag": c["gates"].get("G5_accounting_red_flag"),
           "archetype": c["archetype"]["id"], "mode": c["mode"]["id"],
           "overlays": ";".join(o["id"] for o in c["overlays"])}
    for k, v in c["dims"].items():
        if isinstance(v, dict) and ("label" in v or "labels" in v):
            row[k] = v.get("label") if "label" in v else ";".join(v.get("labels") or [])
            row[k + "_conf"] = v.get("conf")
    row["passive"] = c["dims"].get("passive")
    row["ext_driver"] = (c["dims"].get("ext_driver") or {}).get("name")
    row.update(c["axes"])
    return row


def main(argv=None):
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser()
    ap.add_argument("tickers", nargs="*")
    ap.add_argument("--golden", action="store_true")
    ap.add_argument("--set", default="golden", help="搭配 --golden：golden 或 holdout")
    ap.add_argument("--as-of")
    ap.add_argument("--params", default="default")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    tickers = [t.upper() for t in a.tickers] + (golden_tickers(a.set) if a.golden else [])
    if not tickers:
        ap.error("請給代號或 --golden")
    P = load_params(a.params)
    metrics, errors = collect(tickers, a.as_of, a.refresh)
    stamp = (a.as_of or date.today().isoformat())
    tag = a.set if a.golden and not a.tickers else "adhoc"
    (REPORTS / f"metrics_{tag}_{stamp}.json").write_text(json.dumps({"metrics": metrics, "errors": errors}, ensure_ascii=False, indent=1))
    results = {t: classify(m, P) for t, m in metrics.items()}
    (REPORTS / f"classification_{tag}_{stamp}_{a.params}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    rows = [flat_row(c) for c in results.values()]
    if rows:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(REPORTS / f"classification_{tag}_{stamp}_{a.params}.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    for c in results.values():
        print(code_line(c))
    if errors:
        print("\n失敗：", errors)


if __name__ == "__main__":
    main()
