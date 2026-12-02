"""Add the QuantDesk model screen to this run's snapshot.

QuantDesk (the user's local ML stock screen) exports data/quantdesk/snapshot.json and scores.csv
from the Mac after its daily update (integrations/quantdesk/). This step reads them, checks how old
they are, and adds to data/latest.json:

  snap["quantdesk"]   status, validation summary, forward record, score bands, top/bottom lists,
                      rows for the watchlist and today's S&P 500 movers
  qd.* metrics        citable numbers, e.g. qd.age_days, qd.bt_ic, qd.NVDA.score, qd.NVDA.agree

The scores are a research screen with a small, unproven edge (see knowledge/core/quantdesk.md and
research/quantdesk/FINDINGS.md); nothing here changes a stance on its own.

Usage: python scripts/quantdesk.py [--snapshot data/latest.json] [--dir data/quantdesk]
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STALE_DAYS = 4           # calendar days between the score date and this run; covers a weekend + 1 missed run
TOP_N = 10
MODELS = ("ensemble", "mlp", "ridge", "ltr", "lgb", "logit")
NUM_COLS = ("rank", "n", "score", "s_ensemble", "s_mlp", "s_ridge", "s_ltr", "s_lgb", "s_logit", "s_combo",
            "agree", "rank_prev", "rank_week", "exp_rel", "p_beat", "q10", "q90",
            "g_momentum", "g_trend", "g_lowrisk", "g_reversal", "mcap")
CAVEAT = ("Research screen, not a signal: backtest rank IC about 0.02-0.03 on survivor-biased history; "
          "top-50 backtest Sharpe equal to the benchmark's; the clean forward record (from 2026-10-09) is "
          "too short to judge. Use for where to look, never for a stance or size by itself.")


def _num(v):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def load_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        rows = []
        for r in csv.DictReader(fh):
            for k in NUM_COLS:
                if k in r:
                    r[k] = _num(r[k])
            rows.append(r)
    return rows


def run_date(snap: dict) -> date:
    for k in ("generated_at_utc", "generated_at_et", "generated_at_taipei"):
        v = snap.get(k)
        if v:
            try:
                return datetime.fromisoformat(str(v)[:10]).date()
            except ValueError:
                pass
    return date.today()


def band_of(score: float | None, bands: list[dict]) -> dict | None:
    if score is None or not bands:
        return None
    i = min(int(score // 5), len(bands) - 1)
    return next((b for b in bands if b["band"] == i), None)


def compact(r: dict, bands: list[dict]) -> dict:
    b = band_of(r.get("score"), bands)
    return {
        "ticker": r["ticker"], "name": r.get("name"), "index": r.get("index"), "sector": r.get("sector"),
        "score": r.get("score"), "rank": r.get("rank"), "n": r.get("n"), "agree": r.get("agree"),
        "rank_week": r.get("rank_week"),
        "scores": {m: r.get(f"s_{m}") for m in MODELS},
        "band_exp_rel": b and b.get("exp_rel"), "band_p_beat": b and b.get("p_beat"),
        "band_q10": b and b.get("q10"), "band_q90": b and b.get("q90"),
        "next_earnings": r.get("next_earnings") or None,
    }


def build(snap: dict, qd_dir: Path) -> tuple[dict, dict]:
    sp, cp = qd_dir / "snapshot.json", qd_dir / "scores.csv"
    if not sp.exists() or not cp.exists():
        return {}, {"available": False, "reason": f"no QuantDesk export in {qd_dir.relative_to(ROOT)}"}
    meta = json.loads(sp.read_text(encoding="utf-8"))
    rows = load_rows(cp)
    by = {r["ticker"]: r for r in rows}
    bands = (meta.get("score_bands") or {}).get("bands") or []
    as_of = datetime.fromisoformat(meta["as_of"]).date()
    age = (run_date(snap) - as_of).days
    stale = age > STALE_DAYS

    val = meta.get("validation") or {}
    ens = (val.get("models") or {}).get("ensemble") or {}
    fwd = meta.get("forward_record") or {}
    ric = fwd.get("rank_ic") or {}
    top = (bands[-1] if bands else {}) or {}
    bot = (bands[0] if bands else {}) or {}
    m = {
        "qd.age_days": age, "qd.stale": int(stale), "qd.n_scored": len(rows),
        "qd.bt_ic": ens.get("rank_ic"), "qd.bt_ic_t": ens.get("ic_t"), "qd.bt_ic_3y": ens.get("ic_recent_3y"),
        "qd.fwd_ic": ric.get("ensemble", ric.get("main")), "qd.fwd_periods": fwd.get("independent_periods"),
        "qd.band_top_exp_rel": top.get("exp_rel"), "qd.band_bottom_exp_rel": bot.get("exp_rel"),
    }

    sp500 = [r for r in rows if r.get("index") == "sp500"]
    sp500.sort(key=lambda r: (-(r.get("score") or 0), r.get("rank") or 1e9))
    top_sp500 = [compact(r, bands) for r in sp500[:TOP_N]]
    bottom_sp500 = [compact(r, bands) for r in sp500[-TOP_N:][::-1]]
    agree5 = [compact(r, bands) for r in sorted(rows, key=lambda r: r.get("rank") or 1e9) if (r.get("agree") or 0) >= 5][:TOP_N]

    uni = snap.get("universe") or {}
    watch = list(uni.get("watchlist") or [])
    movers = ((snap.get("breadth") or {}).get("movers")) or {}
    mover_t = [x["ticker"] for k in ("gainers", "losers") for x in movers.get(k, [])]
    focus = list(dict.fromkeys(watch + mover_t + [r["ticker"] for r in top_sp500]))
    for t in focus:
        r = by.get(t)
        if not r:
            continue
        for k in ("score", "rank", "agree"):
            if r.get(k) is not None:
                m[f"qd.{t}.{k}"] = r[k]
        b = band_of(r.get("score"), bands)
        if b:
            m[f"qd.{t}.band_exp_rel"] = b["exp_rel"]
    m = {k: v for k, v in m.items() if v is not None}

    section = {
        "available": True, "as_of": meta.get("as_of"), "age_days": age, "stale": stale,
        "exported_at_utc": meta.get("exported_at_utc"), "horizon_days": meta.get("horizon_days"),
        "main_model": meta.get("main_model"), "target": meta.get("target"), "caveat": CAVEAT,
        "validation": {"period": val.get("period"), "trained_at": val.get("trained_at"),
                       "models": {k: {x: v.get(x) for x in ("name", "rank_ic", "ic_t", "ic_recent_3y",
                                                              "top_decile_excess_ann", "top50_backtest")}
                                  for k, v in (val.get("models") or {}).items()},
                       "nested": val.get("nested")},
        "forward_record": fwd,
        "score_bands": bands,
        "top_sp500": top_sp500, "bottom_sp500": bottom_sp500, "all_five_agree": agree5,
        "watchlist": [compact(by[t], bands) for t in watch if t in by],
        "watchlist_unscored": [t for t in watch if t not in by],
        "movers": [compact(by[t], bands) for t in dict.fromkeys(mover_t) if t in by],
    }
    return m, section


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "data" / "latest.json"))
    ap.add_argument("--dir", default=str(ROOT / "data" / "quantdesk"))
    a = ap.parse_args()
    snap_p = Path(a.snapshot)
    snap = json.loads(snap_p.read_text(encoding="utf-8"))
    metrics, section = build(snap, Path(a.dir))
    snap["quantdesk"] = section
    snap.setdefault("metrics", {}).update(metrics)
    snap_p.write_text(json.dumps(snap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if not section.get("available"):
        print(f"WARNING: QuantDesk screen unavailable: {section.get('reason')}")
    else:
        flag = "STALE" if section["stale"] else "fresh"
        print(f"QuantDesk scores as of {section['as_of']} ({section['age_days']} days old, {flag}); "
              f"{len(metrics)} qd.* metrics added")


if __name__ == "__main__":
    main()
