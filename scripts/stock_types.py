"""Stock type profiles for the watchlist, from the user's DecisionNote tool (tools/decisionnote/).

For each ticker: the DecisionNote classifier (v0.3, calibrated thresholds, free SEC EDGAR + Yahoo data)
decides the stock's archetype (P1-P8), market mode and risk overlays; this script adds the archetype's
"main question", whether the 8-signal peer score may be used for that archetype, alternative archetypes
when the call is borderline, and the risk position / 12-month range / growth rank from the DecisionNote
quant snapshot (tools/decisionnote/quant/results/live/).

How the analyst uses it is written in knowledge/core/stock-typing.md.

Usage (repo root):
    python scripts/stock_types.py                      # watchlist from config/universe.yaml
    python scripts/stock_types.py NVDA KO --refresh    # these tickers, ignore the 7-day reuse
    python scripts/stock_types.py --merge data/latest.json   # also add citable metrics to the snapshot

Writes data/stock_types.json. Profiles younger than --max-age days are reused (types change with
quarterly filings, not daily), so a normal run only re-classifies new or stale tickers.
Exit code 0 even when some tickers fail; failures are listed under "errors".
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import warnings
from datetime import date, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DN = ROOT / "tools" / "decisionnote"
OUT = ROOT / "data" / "stock_types.json"

# English labels for the report and the website (the tool itself is written in Chinese).
TYPE_EN = {
    "P1_early": "Early-stage / speculative", "P2_distress_turn": "Distress / turnaround",
    "P3_deep_cyclical": "Deep cyclical", "P4_growth": "High growth", "P5_cyclical": "Cyclical",
    "P6_quality": "Quality compounder", "P7_defensive_income": "Defensive income", "P8_mature_value": "Mature value",
}
MODE_EN = {"M1_fundamental": "Fundamentals-driven", "M2_sentiment_flow": "Sentiment / flow-driven", "M3_event": "Event-driven"}
OVERLAY_EN = {"geo": "Geopolitics / export controls", "customer": "Customer concentration", "high_leverage": "High leverage",
              "crowded": "Crowded positioning", "high_beta": "High beta", "rate_sensitive": "Rate sensitive",
              "ext_driver": "External price driver", "dilutive": "Ongoing dilution", "thin_liquidity": "Thin liquidity",
              "fx_commodity": "FX / overseas revenue"}
# Same wording as qmodel/forward.py MAIN_Q (06 §4.3).
MAIN_Q_EN = {
    "P1_early": "Will the cash last until the next milestone that can change the valuation? What are that milestone's odds and value?",
    "P2_distress_turn": "Will the equity go to zero? If not, has the repair path already started, and is it credible?",
    "P3_deep_cyclical": "Where is the industry cycle? Is the supply side showing discipline (output cuts, capex cuts)?",
    "P4_growth": "How long can growth last? How much has the market already priced in?",
    "P5_cyclical": "Are orders and the cycle strengthening or weakening? Is this the early or late part of the cycle?",
    "P6_quality": "How long can excess returns last? Is the moat being eroded?",
    "P7_defensive_income": "Is the yield still attractive versus real rates? Has operating stability been broken?",
    "P8_mature_value": "Is it cheap because it is ignored, or because it is declining (value trap)?",
    "G2": "Can capital and asset quality survive the next credit cycle or deposit run?",
}
# qmodel/analyze.py SCORE_STATUS (06 §4.2) -> what the report may do with the 8-signal peer score.
STATUS_EN = {
    "usable": "Usable as supporting evidence",
    "weak": "Usable with a discount (2 of 3 samples)",
    "not_replicated": "Comparison only: describe ranks, no verdict",
    "insufficient": "Not used: too few samples",
    "failed": "Not used: failed validation",
    "financial": "Not used: financials (bank checklist)",
}
# Section of knowledge/core/stock-typing.md that holds each archetype's playbook (cite as core-stock-typing#§4.x).
PLAYBOOK_SECTION = {"P1_early": "4.1", "P2_distress_turn": "4.2", "P3_deep_cyclical": "4.3", "P4_growth": "4.4",
                    "P5_cyclical": "4.5", "P6_quality": "4.6", "P7_defensive_income": "4.7", "P8_mature_value": "4.8",
                    "G2": "4.9"}
SHORT = {"P1_early": "P1", "P2_distress_turn": "P2", "P3_deep_cyclical": "P3", "P4_growth": "P4", "P5_cyclical": "P5",
         "P6_quality": "P6", "P7_defensive_income": "P7", "P8_mature_value": "P8"}


def _tool():
    """Import the DecisionNote modules with their caches outside the repo."""
    os.environ.setdefault("DECISIONNOTE_CACHE", str(Path.home() / ".cache" / "DecisionNote"))
    os.environ.setdefault("SEC_USER_AGENT", "trading-analyst research contact@example.com")
    if str(DN) not in sys.path:
        sys.path.insert(0, str(DN))
    import quant  # noqa: F401  (redirects the classifier/qmodel caches to DECISIONNOTE_CACHE)
    from qmodel import analyze as AZ
    return AZ


def watchlist() -> list[str]:
    u = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text(encoding="utf-8")) or {}
    return [str(t).upper() for t in (u.get("watchlist") or [])]


def _r(x, n=3):
    return None if x is None else round(float(x), n)


def quant_part(Q: dict | None) -> dict:
    if not Q:
        return {"covered": False, "note": "no quant snapshot"}
    out = {"snapshot": Q["snapshot"], "stale_days": Q["stale_days"], "covered": bool(Q.get("covered"))}
    if not Q.get("covered"):
        out["note"] = "outside the quant universe (US large/mid/small caps ex financials and real estate)"
        return out
    r, iv, g = Q.get("risk") or {}, Q.get("interval") or {}, Q.get("growth")
    ev = Q["evidence"]["risk_quintile"]
    out.update({
        "risk_quintile": r.get("quintile"), "risk_pctl": r.get("pctl"), "risk_pctl_in_type": r.get("pctl_in_type"),
        "vol12": _r(r.get("vol12")), "beta": _r(r.get("beta"), 2), "mdd12": _r(r.get("mdd12")),
        "dd35_rate": _r(r.get("dd35_rate")), "dd35_rate_low": _r(ev["1"]["dd35_rate"]), "dd35_rate_high": _r(ev["5"]["dd35_rate"]),
        "interval_lo": _r(iv.get("lo")), "interval_hi": _r(iv.get("hi")),
    })
    if g:
        out["growth"] = {"pctl": g["pctl"], "quintile": g["quintile"], "n_peers": g["n_peers"], "exact": g["exact"],
                         "families": g["families"]}
    return out


def profile(AZ, ticker: str, refresh: bool) -> dict:
    c, (m, G, D, P) = AZ.classify_live(ticker, refresh)
    gates = c["gates"]
    arch = c["archetype"]["id"]
    alts = AZ.arch_alternatives(m, G, D, P, arch) if arch else {}
    lenses = AZ.build_lenses(arch, alts, []) if arch else []
    archs = [L["arch"] for L in lenses] or ([arch] if arch else [])
    Q = AZ.quant_block(ticker, date.today().isoformat(), archs)
    fin = bool(gates.get("G2_financial"))
    key = "G2" if fin and arch not in ("P2_distress_turn",) else arch
    status = "financial" if key == "G2" else AZ.SCORE_STATUS.get(arch, "failed")
    low_conf = sorted(k for k, v in (c.get("dims") or {}).items()
                      if isinstance(v, dict) and v.get("conf") is not None and v["conf"] < AZ.CONF_UNSURE)
    return {
        "ticker": ticker, "name": c.get("name"), "industry": c.get("industry"), "as_of": date.today().isoformat(),
        "type": {"id": arch, "short": SHORT.get(arch, arch), "en": TYPE_EN.get(arch, arch), "zh": AZ.TYPE_NAME.get(arch, arch)},
        "financial": fin,
        "accounting_red_flag": bool(gates.get("G5_accounting_red_flag")),
        "data_insufficient": bool(gates.get("G3_data_insufficient")),
        "instrument": gates.get("G1_instrument"),
        "mode": {"id": c["mode"]["id"], "en": MODE_EN.get(c["mode"]["id"], c["mode"]["id"])},
        "overlays": [{"id": o["id"], "en": OVERLAY_EN.get(o["id"], o["id"])} for o in c.get("overlays") or []],
        "alternatives": [{"id": L["arch"], "en": TYPE_EN.get(L["arch"], L["arch"]), "why_zh": L["support"]}
                         for L in lenses if L["role"] == "alternative"],
        "low_confidence_dims": low_conf,
        "main_question": {"en": MAIN_Q_EN.get(key, ""), "zh": AZ.main_question(key)},
        "playbook": f"core-stock-typing#§{PLAYBOOK_SECTION.get(key, '4')}",
        "peer_score_status": {"id": status, "en": STATUS_EN[status]},
        "quant": quant_part(Q),
    }


def flat_metrics(profiles: dict) -> dict:
    """Citable keys for data/latest.json metrics, e.g. 〔D:NVDA.dn_type=P4〕, 〔D:NVDA.dn_risk_q=2〕."""
    out = {}
    for t, p in profiles.items():
        out[f"{t}.dn_type"] = p["type"]["short"]
        q = p["quant"]
        if q.get("covered"):
            out[f"{t}.dn_risk_q"] = q["risk_quintile"]
            out[f"{t}.dn_risk_pctl"] = q["risk_pctl"]
            out[f"{t}.dn_dd35_rate"] = q["dd35_rate"]
            out[f"{t}.dn_range_lo"] = q["interval_lo"]
            out[f"{t}.dn_range_hi"] = q["interval_hi"]
            if q.get("growth") and p["type"]["id"] == "P4_growth":
                out[f"{t}.dn_growth_pctl"] = q["growth"]["pctl"]
    return {k: v for k, v in out.items() if v is not None}


def merge_into(snapshot: Path, doc: dict) -> int:
    snap = json.loads(snapshot.read_text(encoding="utf-8"))
    fm = flat_metrics(doc["tickers"])
    snap.setdefault("metrics", {}).update(fm)
    snap["stock_types"] = doc
    snapshot.write_text(json.dumps(snap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return len(fm)


# ---------------------------------------------------------------- website block
# Drop-in for the dashboard's watchlist cards (scripts/render_report.py stock_cards, PR #6/#7):
#     from stock_types import card_html, CARD_CSS
#     ... + card_html((snap.get("stock_types") or {}).get("tickers", {}).get(s)) + ...
# CARD_CSS uses the dashboard's colour tokens (--mute, --rule, --up, --down, --warn, --panel).
CARD_CSS = """
.dn{border-top:1px solid var(--rule);padding-top:8px;display:flex;flex-direction:column;gap:6px;font-size:14px}
.dn .row{display:flex;flex-wrap:wrap;gap:4px 6px;align-items:center}
.dn .ty{font-weight:700}
.dn .q{color:var(--mute);margin:0}
.dn .lbl{color:var(--mute);font-size:12px;min-width:92px}
.dn .meter{display:inline-flex;gap:2px}.dn .meter i{width:14px;height:8px;border-radius:2px;background:var(--rule)}
.dn .meter i.on{background:var(--warn)}.dn .meter.hi i.on{background:var(--down)}
.dn .rng{position:relative;flex:1;min-width:120px;max-width:220px;height:8px;border-radius:4px;background:var(--rule)}
.dn .rng b{position:absolute;top:0;height:8px;border-radius:4px;background:color-mix(in srgb,var(--mute) 55%,transparent)}
.dn .rng s{position:absolute;top:-3px;width:2px;height:14px;background:var(--ink)}
.dn .small{font-size:12px;color:var(--mute)}
.dn .tag{white-space:normal}
"""


def _e(x) -> str:
    import html
    return html.escape("" if x is None else str(x))


def card_html(p: dict | None) -> str:
    """One stock's DecisionNote block: type, main question, model trust, risk, 12-month range, growth rank."""
    if not p:
        return ""
    tags = [f'<span class="ty">{_e(p["type"]["short"])} {_e(p["type"]["en"])}</span>']
    if p.get("financial"):
        tags.append('<span class="tag">Financial</span>')
    if p.get("accounting_red_flag"):
        tags.append('<span class="tag down">Accounting red flag</span>')
    if p["mode"]["id"] != "M1_fundamental":
        tags.append(f'<span class="tag warn">{_e(p["mode"]["en"])}</span>')
    tags += [f'<span class="tag">{_e(o["en"])}</span>' for o in p.get("overlays", [])]
    rows = [f'<div class="row">{"".join(tags)}</div>', f'<p class="q">{_e(p["main_question"]["en"])}</p>']
    if p.get("alternatives"):
        rows.append('<div class="row"><span class="lbl">Could also be</span>'
                    + "".join(f'<span class="tag">{_e(a["en"])}</span>' for a in p["alternatives"]) + "</div>")
    st = p["peer_score_status"]
    cls = {"usable": "up", "weak": "warn"}.get(st["id"], "")
    rows.append(f'<div class="row"><span class="lbl">Peer score</span><span class="tag {cls}">{_e(st["en"])}</span></div>')
    q = p.get("quant") or {}
    if q.get("covered"):
        k = q.get("risk_quintile") or 0
        meter = "".join(f'<i class="{"on" if i <= k else ""}"></i>' for i in range(1, 6))
        dd = q.get("dd35_rate")
        rows.append(f'<div class="row"><span class="lbl">Risk position</span><span class="meter{" hi" if k >= 4 else ""}" '
                    f'role="img" aria-label="risk quintile {k} of 5">{meter}</span>'
                    + (f'<span class="small">{dd * 100:.0f}% of peers this risky fell 35%+ within a year</span>' if dd is not None else "")
                    + "</div>")
        lo, hi = q.get("interval_lo"), q.get("interval_hi")
        if lo is not None and hi is not None:
            span = 2.0  # axis -100% .. +100% vs type median
            left = max(0.0, (lo + 1) / span) * 100
            right = min(1.0, (hi + 1) / span) * 100
            rows.append(f'<div class="row"><span class="lbl">12-mo range*</span><span class="rng"><b style="left:{left:.0f}%;width:{right - left:.0f}%"></b>'
                        f'<s style="left:50%"></s></span><span class="small">{lo * 100:+.0f}% to {hi * 100:+.0f}% vs type median</span></div>')
        g = q.get("growth")
        if g and p["type"]["id"] == "P4_growth":
            rows.append(f'<div class="row"><span class="lbl">Growth rank</span><span>{g["pctl"]}th pct of {g["n_peers"]} growth stocks '
                        f'(quintile {g["quintile"]})</span></div>')
        stale = q.get("stale_days") or 0
        rows.append(f'<p class="small">*80% historical range, not a target. Quant snapshot {_e(q.get("snapshot"))}'
                    + (" (stale)" if stale > 35 else "") + f"; type as of {_e(p.get('as_of'))}.</p>")
    else:
        rows.append(f'<p class="small">No risk position: {_e(q.get("note") or "not covered")}. Type as of {_e(p.get("as_of"))}.</p>')
    return '<div class="dn">' + "".join(rows) + "</div>"


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tickers", nargs="*")
    ap.add_argument("--refresh", action="store_true", help="re-classify even if a recent profile exists, and re-download data")
    ap.add_argument("--max-age", type=int, default=7, help="reuse profiles younger than this many days (default 7)")
    ap.add_argument("--merge", type=Path, help="add citable metrics and the profiles to this snapshot (data/latest.json)")
    a = ap.parse_args(argv)
    tickers = [t.upper().replace(".", "-") for t in a.tickers] or watchlist()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    prev = old.get("tickers", {})
    today = date.today()
    AZ = None
    profiles, errors = {}, {}
    for i, t in enumerate(tickers, 1):
        p = prev.get(t)
        if p and not a.refresh and (today - date.fromisoformat(p["as_of"])).days < a.max_age:
            profiles[t] = p
            print(f"[{i}/{len(tickers)}] {t} reused ({p['as_of']}) {p['type']['short']}", file=sys.stderr)
            continue
        try:
            AZ = AZ or _tool()
            profiles[t] = profile(AZ, t, a.refresh)
            print(f"[{i}/{len(tickers)}] {t} {profiles[t]['type']['short']}", file=sys.stderr)
        except Exception as e:  # noqa: BLE001  (one bad ticker must not stop the report)
            errors[t] = f"{type(e).__name__}: {e}"
            if p:
                profiles[t] = p  # keep the last good profile; the report flags its date
            print(f"[{i}/{len(tickers)}] {t} FAILED {errors[t]}", file=sys.stderr)
    doc = {"built": datetime.now().isoformat(timespec="seconds"), "tool": "DecisionNote classifier v0.3 (calibrated) + quant q0.2 snapshot",
           "tickers": profiles, "errors": errors}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"== wrote {OUT.relative_to(ROOT)}: {len(profiles)} profiles, {len(errors)} errors", file=sys.stderr)
    if a.merge:
        n = merge_into(a.merge, doc)
        print(f"== merged {n} metrics into {a.merge}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
