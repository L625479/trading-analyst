"""Render a report (markdown) + the snapshot into the HTML page that is published.

Usage: python scripts/render_report.py reports/2026/11/2026-11-30_1900.md
Writes site/index.html (the page body; the publisher wraps it in <html>/<head>).
Citations 〔R:…〕〔D:…〕 become small chips; the header carries the key figures and a
sector chart drawn from data/latest.json, so the numbers on top are never typed by hand.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
CITE = re.compile(r"〔([RD]):([^〕]+)〕")

CSS = """
/* VOICE work: a twice-daily desk note for one investor
   IDEA a transit-authority status board: market lines, each with a state and its evidence
   PICTURE sector board: horizontal 1-month return bars with 200-day breadth beside them
   COLOUR deep green #00463c first band, white, lime-white #e6f5c8, coral #ff6f59 for losses
   TYPE Inter Tight 700 + Inter
   LAYOUT finding across the top, figure row, sector board full width; report text below in one column */
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#0d1714);--ink:light-dark(#0f1a17,#e8efec);--mute:light-dark(#53625d,#9fb0aa);--rule:light-dark(#dde5e2,#24332e);--head:#00463c;--headink:#ffffff;--lime:#e6f5c8;--up:light-dark(#0b7a5c,#5fd3a8);--down:light-dark(#d2452f,#ff8a76);--chipr:light-dark(#e8f1ee,#173029);--chipd:light-dark(#f3f0e4,#2b2a1c);--panel:light-dark(#f6f9f8,#121f1b)}
:root[data-theme=light]{color-scheme:light}
:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{background:var(--bg);color:var(--ink);font:16px/1.6 Inter,system-ui,sans-serif;overflow-x:clip;margin:0}
.band{padding-block:clamp(24px,4vw,56px);padding-left:max(5vw,16px,env(safe-area-inset-left,0px));padding-right:max(5vw,16px,env(safe-area-inset-right,0px))}
.wrap{max-width:1180px;margin:0 auto}
.top{background:var(--head);color:var(--headink);margin-top:calc(-1*env(safe-area-inset-top,0px));padding-top:calc(env(safe-area-inset-top,0px) + clamp(24px,4vw,48px))}
.meta{color:var(--lime);font-size:14px;margin:0 0 10px}
h1{font:700 clamp(28px,4.4vw,46px)/1.08 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em;margin:0 0 14px;max-width:24em}
.finding{font-size:18px;line-height:1.5;max-width:46em;margin:0;color:#f2f7f5}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(9.5em,1fr));gap:0;margin-top:28px;border-top:1px solid rgba(255,255,255,.25)}
.fig1{padding:14px 14px 4px 0}
.fig1 b{display:block;font:700 clamp(22px,2.6vw,30px)/1.1 'Inter Tight',Inter,sans-serif;white-space:nowrap;font-variant-numeric:tabular-nums}
.fig1 span{font-size:13px;color:var(--lime)}
.fig1 i{font-style:normal;font-size:14px;white-space:nowrap}
.fig1 .u{color:#9ff0c9}.fig1 .d{color:#ffb4a6}
h2{font:700 clamp(22px,2.6vw,28px)/1.2 'Inter Tight',Inter,sans-serif;letter-spacing:-.01em;margin:40px 0 12px}
h3{font:700 19px/1.3 'Inter Tight',Inter,sans-serif;margin:28px 0 8px}
.board{display:grid;grid-template-columns:minmax(0,1fr);gap:2px;margin-top:8px}
.row{display:grid;grid-template-columns:minmax(7.5em,11em) minmax(0,1fr) 4.8em 6.4em;align-items:center;gap:10px;font-size:14px;padding:5px 0;border-bottom:1px solid var(--rule)}
.row.h{color:var(--mute);font-size:13px;border-bottom:1px solid var(--ink)}
.track{position:relative;height:16px}
.track .mid{position:absolute;left:50%;top:-4px;bottom:-4px;border-left:1px solid var(--mute)}
.bar{position:absolute;top:2px;height:12px}
.bar.u{background:var(--up)}.bar.d{background:var(--down)}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.u2{color:var(--up)}.d2{color:var(--down)}
.body{max-width:780px}
.body p,.body li{max-width:70ch}
.body table,.tbl{border-collapse:collapse;font-size:14px;width:100%}
.body th,.body td,.tbl th,.tbl td{border-bottom:1px solid var(--rule);padding:7px 8px;text-align:left;vertical-align:top}
.body th,.tbl th{border-bottom:1px solid var(--ink);font-weight:600}
.scroll{overflow-x:auto}
blockquote{margin:16px 0;padding:12px 16px;background:var(--panel);border-left:3px solid var(--head)}
.c{display:inline;font-size:12.5px;line-height:1.4;padding:1px 6px;border-radius:4px;margin:0 2px;overflow-wrap:anywhere;box-decoration-break:clone;-webkit-box-decoration-break:clone;vertical-align:1px;font-variant-numeric:tabular-nums}
.c.r{background:var(--chipr);color:var(--ink)}
.c.d{background:var(--chipd);color:var(--ink)}
.note{color:var(--mute);font-size:14px}
details{margin-top:14px;border-top:1px solid var(--rule);padding-top:10px}
summary{cursor:pointer;font-weight:600}
code{font-size:13.5px;overflow-wrap:anywhere}
.err{color:var(--down)}
@media(max-width:600px){.row{grid-template-columns:minmax(6em,8em) minmax(0,1fr) 4.2em;font-size:13px}.row .b2{display:none}table{font-size:13px}th,td{padding:6px 4px}}
"""


def pct(x, nd=1, sign=True):
    if x is None:
        return "–"
    return f"{x * 100:+.{nd}f}%" if sign else f"{x * 100:.{nd}f}%"


def chips(text: str) -> str:
    def rep(m):
        kind, body = m.group(1), m.group(2)
        cls = "r" if kind == "R" else "d"
        label = ("規則 " if kind == "R" else "數據 ") + body
        return f'<span class="c {cls}" title="{html.escape(label)}">{html.escape(body)}</span>'
    return CITE.sub(rep, text)


def figures(snap):
    t = snap["technicals"]
    m = snap["metrics"]
    spec = [("SPY", "S&P 500 (SPY)", "{:,.2f}", "ret_1d"), ("QQQ", "Nasdaq 100 (QQQ)", "{:,.2f}", "ret_1d"),
            ("ES", "S&P 期貨", "{:,.0f}", "ret_1d"), ("VIX", "VIX", "{:.2f}", "ret_1d"),
            ("TNX", "10 年殖利率", "{:.2f}%", None), ("DXY", "美元指數", "{:.2f}", "ret_1d")]
    out = []
    for key, label, fmt, chg in spec:
        d = t.get(key)
        if not d or d.get("close") is None:
            continue
        val = d["close"] / 10 if key == "TNX" else d["close"]
        if key == "TNX" and d.get("prev_close"):
            diff = (d["close"] - d["prev_close"]) * 10
            ch = f'<i class="{"u" if diff >= 0 else "d"}">{diff:+.0f} bp</i>'
        else:
            r = d.get(chg) if chg else None
            ch = f'<i class="{"u" if (r or 0) >= 0 else "d"}">{pct(r, 2)}</i>' if r is not None else ""
        out.append(f'<div class="fig1"><span>{label}</span><b>{fmt.format(val)}</b>{ch}</div>')
    if m.get("breadth.pct_above_200d") is not None:
        out.append(f'<div class="fig1"><span>S&P 500 站上 200 日線</span><b>{pct(m["breadth.pct_above_200d"], 0, False)}</b>'
                   f'<i>50 日線 {pct(m.get("breadth.pct_above_50d"), 0, False)}</i></div>')
    return "".join(out)


def sector_board(snap):
    t = snap["technicals"]
    names = snap["universe"]["sectors"]
    rows = [(s, names[s], t[s].get("ret_1m"), t[s].get("dist_sma200")) for s in names if s in t]
    rows = [r for r in rows if r[2] is not None]
    if not rows:
        return ""
    rows.sort(key=lambda r: r[2], reverse=True)
    span = max(abs(r[2]) for r in rows) or 1
    out = ['<div class="row h"><span>產業</span><span>近 1 個月報酬</span><span class="num">1 個月</span>'
           '<span class="num b2">離 200 日線</span></div>']
    for sym, name, r1m, d200 in rows:
        w = abs(r1m) / span * 50
        left = 50 if r1m >= 0 else 50 - w
        cls = "u" if r1m >= 0 else "d"
        out.append(f'<div class="row"><span><b>{html.escape(sym)}</b> {html.escape(name)}</span>'
                   f'<span class="track"><span class="mid"></span><span class="bar {cls}" style="left:{left:.2f}%;width:{w:.2f}%"></span></span>'
                   f'<span class="num {cls}2">{pct(r1m)}</span>'
                   f'<span class="num b2 {"u" if (d200 or 0) >= 0 else "d"}2">{pct(d200)}</span></div>')
    return '<div class="board">' + "".join(out) + "</div>"


def selection_table(sel):
    rows = []
    for r in sel["decisions"]:
        state = "使用" if r["use"] else ("僅背景" if r["load"] else "未載入")
        rows.append(f"<tr><td>{html.escape(r['tier'])}</td><td><code>{html.escape(r['id'])}</code></td>"
                    f"<td>{html.escape(str(r['title']))}</td><td>{state}</td><td>{html.escape(r['reason'])}</td></tr>")
    probs = "".join(f'<li class="err">{html.escape(p)}</li>' for p in sel.get("problems", []))
    return ('<div class="scroll"><table class="tbl"><thead><tr><th>位階</th><th>id</th><th>標題</th><th>狀態</th><th>原因</th>'
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>" + (f"<ul>{probs}</ul>" if probs else ""))


def render(report_md: str, snap: dict, sel: dict) -> str:
    lines = report_md.strip().splitlines()
    title = "每日市場判斷"
    if lines and lines[0].startswith("# "):
        title = lines.pop(0)[2:].strip()
    finding = ""
    for i, ln in enumerate(lines):
        if ln.startswith("> "):
            finding = ln[2:].strip()
            lines.pop(i)
            break
        if ln.strip():
            break
    body = markdown.markdown(chips("\n".join(lines)), extensions=["tables", "sane_lists"])
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    session = {"pre-open": "盤前", "intraday": "盤中", "after-close": "盤後", "weekend": "週末"}.get(snap["session"], snap["session"])
    errs = snap.get("errors") or []
    err_html = ("<details><summary>資料抓取問題（%d）</summary><ul>%s</ul></details>"
                % (len(errs), "".join(f'<li class="err">{html.escape(e)}</li>' for e in errs))) if errs else ""
    metrics = "".join(f"<tr><td><code>{html.escape(k)}</code></td><td class='num'>{html.escape(str(v))}</td></tr>"
                      for k, v in sorted(snap["metrics"].items()))
    return f"""<title>Trading Analyst</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>{CSS}</style>
<header class="band top"><div class="wrap">
<p class="meta">台北 {snap['generated_at_taipei']}｜美東 {snap['generated_at_et']}｜{session}</p>
<h1>{html.escape(title)}</h1>
<p class="finding">{chips(html.escape(finding))}</p>
<div class="figs">{figures(snap)}</div>
</div></header>
<section class="band"><div class="wrap">
<h2>產業：近一個月誰領先、誰落後</h2>
{sector_board(snap)}
<p class="note">長條為近 21 個交易日報酬；右欄為收盤價相對 200 日均線的距離。數據來源 Yahoo Finance。</p>
</div></section>
<main class="band" style="padding-top:0"><div class="wrap body">
{body}
<h2>這次用了哪些個人分析</h2>
{selection_table(sel)}
<p class="note">灰底小標是引用：<span class="c r">檔案#規則</span> 是你的 md 規則，<span class="c d">數據=數值</span> 是這次快照的數據。每個引用都經過 <code>check_report.py</code> 比對。</p>
{err_html}
<details><summary>數據字典（{len(snap['metrics'])} 項）</summary><div class="scroll"><table class="tbl"><tbody>{metrics}</tbody></table></div></details>
<p class="note">研究工具，非投資建議。數據為免費來源，可能延遲或有誤。</p>
</div></main>
"""


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    report = Path(sys.argv[1]).read_text(encoding="utf-8")
    snap = json.loads((ROOT / "data" / "latest.json").read_text(encoding="utf-8"))
    sel = json.loads((ROOT / "data" / "selection.json").read_text(encoding="utf-8"))
    (ROOT / "site").mkdir(exist_ok=True)
    out = ROOT / "site" / "index.html"
    out.write_text(render(report, snap, sel), encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
