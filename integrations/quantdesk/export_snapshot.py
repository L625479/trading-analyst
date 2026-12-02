#!/usr/bin/env python3
"""Export a compact, shareable snapshot of QuantDesk's latest model scores.

QuantDesk is the user's local machine-learning stock screen (its own folder on the Mac, by default
~/QuantDesk). It cannot run in the cloud: it needs its price store and trained models in
~/.cache/trading_system and several GB of memory. So the Mac exports two small files after its
daily update, and the cloud report reads them:

  data/quantdesk/snapshot.json   model validation + forward record + score bands + metadata
  data/quantdesk/scores.csv      one row per S&P 1500 member scored that day

Left out on purpose: the user's portfolios and watchlists (config.json, the `held` flag, the
`detail` list), notes, the SEC contact address, per-stock news and fundamentals, and the
"US other" stocks (the models do not rank them: rank IC -0.02 in QuantDesk's own check).

Standard library only, so it runs with the Mac's system python3.

Usage:
  python3 integrations/quantdesk/export_snapshot.py --src ~/QuantDesk --out data/quantdesk
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
MODELS = ("ensemble", "mlp", "ridge", "ltr", "lgb", "logit")
CSV_COLS = ["ticker", "name", "index", "sector", "industry", "rank", "n", "score",
            *[f"s_{m}" for m in MODELS], "s_combo", "agree", "rank_prev", "rank_week",
            "exp_rel", "p_beat", "q10", "q90", "g_momentum", "g_trend", "g_lowrisk", "g_reversal",
            "next_earnings", "mcap"]
LIVE_KEYS = ("n_days", "n_pending", "holdout_start", "first", "last", "independent_periods",
             "rank_ic", "ic_hit", "top_decile_excess")


def r4(x):
    return None if x is None else round(float(x), 4)


def model_block(m: dict) -> dict:
    port = m.get("portfolio") or {}
    return {
        "name": m.get("name"),
        "rank_ic": r4(m.get("rank_ic")),
        "ic_t": round(float(m["ic_t"]), 2) if m.get("ic_t") is not None else None,
        "ic_hit": r4(m.get("ic_hit")),
        "ic_recent_3y": r4(m.get("ic_recent_3y")),
        "n_periods": m.get("n_periods"),
        "top_decile_excess_ann": r4(m.get("top_decile_excess_ann")),
        "bottom_decile_excess_ann": r4(m.get("bottom_decile_excess_ann")),
        "ic_by_year": {k: r4(v) for k, v in (m.get("ic_by_year") or {}).items()},
        "top50_backtest": {k: r4(port.get(k)) for k in ("top_n", "cagr", "sharpe", "max_dd", "bench_cagr",
                                                        "bench_sharpe", "beta", "alpha") if k in port},
    }


def forward_block(live: dict) -> dict:
    out = {k: live.get(k) for k in LIVE_KEYS if k in live}
    side = {}
    for key in ("stack", "stack3", "combo", "nonsp"):
        s = live.get(key) or {}
        if s:
            side[key] = {k: s.get(k) for k in ("status", "n_days", "independent_periods", "rank_ic", "gain",
                                                "top_decile_excess", "protocol") if k in s}
    out["side_records"] = side
    rp = live.get("rptg5r") or {}
    if rp:
        out["rptg5r"] = {k: rp.get(k) for k in ("status", "first", "last", "days", "latest_as_of", "latest_regime",
                                                 "latest_weights", "total", "spy_total", "max_dd", "avg_gross",
                                                 "protocol") if k in rp}
    dt = live.get("r5p1a") or {}
    if dt:
        out["r5p1a"] = {"status": dt.get("status"), "frozen": dt.get("frozen"), "protocol": dt.get("protocol"),
                        "all": {k: (dt.get("all") or {}).get(k) for k in ("trades", "win_rate", "mean_net_bps",
                                                                           "t_dayclustered", "book_total_1x")}}
    return out


def row_out(r: dict) -> dict:
    sc, g, fund = r.get("scores") or {}, r.get("groups") or {}, r.get("fund") or {}
    return {
        "ticker": r.get("ticker"), "name": r.get("name"), "index": r.get("index"),
        "sector": r.get("sector"), "industry": r.get("industry"),
        "rank": r.get("rank"), "n": r.get("n"), "score": r.get("score"),
        **{f"s_{m}": sc.get(m) for m in MODELS}, "s_combo": sc.get("combo"),
        "agree": r.get("agree"), "rank_prev": r.get("rank_prev"), "rank_week": r.get("rank_week"),
        "exp_rel": r.get("exp_rel"), "p_beat": r.get("p_beat"), "q10": r.get("q10"), "q90": r.get("q90"),
        "g_momentum": g.get("Momentum"), "g_trend": g.get("Trend"), "g_lowrisk": g.get("Low risk"),
        "g_reversal": g.get("Reversal"),
        "next_earnings": fund.get("next_earnings"), "mcap": r.get("mcap"),
    }


def export(src: Path, out: Path) -> dict:
    latest = json.loads((src / "data" / "latest.json").read_text(encoding="utf-8"))
    report = json.loads((src / "data" / "model_report.json").read_text(encoding="utf-8"))
    status_p = src / "data" / "update_status.json"
    status = json.loads(status_p.read_text(encoding="utf-8")) if status_p.exists() else {}

    members = [r for r in latest.get("rows", [])
               if r.get("index") in ("sp500", "sp400", "sp600") and not r.get("untested") and r.get("rank") is not None]
    members.sort(key=lambda r: r["rank"])
    if not members:
        raise SystemExit("QuantDesk latest.json has no ranked S&P 1500 rows")

    models = report.get("models") or {}
    nested = report.get("nested") or {}
    fc = report.get("forecast") or {}
    snap = {
        "schema": SCHEMA,
        "source": "QuantDesk (local ML stock screen on the user's Mac)",
        "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "as_of": latest.get("as_of"),                     # the score date (US session the scores use)
        "generated_at_local": latest.get("generated_at"),  # when QuantDesk built latest.json (Taipei time)
        "last_update_ok": status.get("ok"),
        "horizon_days": latest.get("horizon_days"),
        "benchmark": latest.get("benchmark"),
        "main_model": latest.get("main_model"),
        "n_scored": len(members),
        "target": "25-session return relative to the stock's own industry; judged vs the average S&P 1500 member",
        "validation": {
            "period": f'{report.get("start")}..{report.get("end")}',
            "trained_at": report.get("trained_at"),
            "universe": report.get("universe"),
            "n_features": report.get("n_features"),
            "models": {k: model_block(models[k]) for k in MODELS if k in models},
            "nested": {k: nested.get(k) for k in ("rule", "mean", "years_positive", "n_years", "years_above_003")},
            "coverage_share_by_year": {y: round(report["coverage"][y] / report["real_members"][y], 3)
                                       for y in (report.get("coverage") or {})
                                       if (report.get("real_members") or {}).get(y)},
        },
        "forward_record": forward_block(report.get("live") or {}),
        "score_bands": {
            "model": fc.get("model"), "window": f'{fc.get("start")}..{fc.get("end")}',
            "note": "what stocks in each 5-point score band did over the next 25 sessions vs the average member",
            "bands": [{"band": b["band"], "score_from": b["band"] * 5, "exp_rel": r4(b.get("exp_rel")),
                       "p_beat": r4(b.get("p_beat")), "q10": r4(b.get("q10")), "q90": r4(b.get("q90")),
                       "n": int(b.get("n") or 0)} for b in fc.get("bands", [])],
        },
    }

    out.mkdir(parents=True, exist_ok=True)
    rows = [row_out(r) for r in members]
    with (out / "scores.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if v is None else v) for k, v in r.items()})
    (out / "snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return snap


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", default=str(Path.home() / "QuantDesk"), help="QuantDesk folder")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "data" / "quantdesk"))
    a = ap.parse_args(argv)
    snap = export(Path(a.src).expanduser(), Path(a.out).expanduser())
    print(f"QuantDesk snapshot: scores as of {snap['as_of']}, {snap['n_scored']} S&P 1500 stocks -> {a.out}")


if __name__ == "__main__":
    sys.exit(main())
