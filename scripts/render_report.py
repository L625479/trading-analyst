"""Render a report (markdown) + the snapshot into the dashboard page that is published.

Usage: python scripts/render_report.py reports/2026/12/2026-12-02_1900.md
Writes site/index.html (the page body; the publisher wraps it in <html>/<head>).

Everything you see at the top (figures, verdict tiles, price ladder, charts, sector board,
stock cards) is drawn from data/latest.json, so no number on the page is typed by hand.
The report's own words (headline, conclusion, stance, risks, per-stock analysis) are lifted
from the markdown with their citations 〔R:…〕〔D:…〕 kept as chips. Nothing in the report is
dropped: every section is in "Full analysis" (per-stock sections live in the stock cards).

Optional inputs, used when present (they arrive with the exposure and valuation rules):
  snap["regime"] + regime.* metrics       phase, exposure cap, AFV z, macro pressure
  research/exposure-regime/output/exposure_history.csv   monthly exposure cap history
  data/cache/regime/afv_monthly.csv or research/*/afv_monthly.csv   AFV valuation history
  snap["flow"] + series.flow + flow.* metrics   institutional positioning / dark-pool flow (scripts/flow.py)
"""
from __future__ import annotations

import csv
import html
import json
import re
import sys
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
CITE = re.compile(r"〔([RD]):([^〕]+)〕")

SECTOR_EN = {"XLK": "Technology", "XLC": "Communication", "XLY": "Discretionary", "XLP": "Staples",
             "XLF": "Financials", "XLV": "Health care", "XLI": "Industrials", "XLE": "Energy",
             "XLB": "Materials", "XLU": "Utilities", "XLRE": "Real estate", "SMH": "Semiconductors"}
PHASE_EN = {"EXPANSION": "Expansion", "LATE": "Late cycle", "CORRECTION": "Correction", "BEAR": "Bear market",
            "RECOVERY": "Recovery"}
PHASE_BY_CODE = {1: "EXPANSION", 2: "LATE", 3: "CORRECTION", 4: "BEAR", 5: "RECOVERY"}
PRESSURE_EN = {"curve_inv12": "Yield curve inverted in last 12m", "fed_hike": "Fed funds +1pp in 12m",
               "cpi_accel": "CPI inflation accelerating", "oil_spike": "Oil up >40% y/y",
               "permits_fall": "Building permits falling", "sloos_tight": "Banks tightening credit"}
MACRO_EN = {"DGS10": ("10-year Treasury", "%"), "DGS2": ("2-year Treasury", "%"), "DGS3MO": ("3-month bill", "%"),
            "T10Y2Y": ("10y minus 2y", "pp"), "T10Y3M": ("10y minus 3m", "pp"), "DFF": ("Fed funds rate", "%"),
            "CPIAUCSL": ("CPI inflation, y/y", "yoy"), "UNRATE": ("Unemployment rate", "pt"),
            "ICSA": ("Initial jobless claims", "int"), "BAMLH0A0HYM2": ("High-yield spread", "%"),
            "BAMLC0A0CM": ("Investment-grade spread", "%"), "NFCI": ("Financial conditions (NFCI)", "num")}
SESSION_EN = {"pre-open": "Pre-open", "intraday": "Intraday", "after-close": "After close", "weekend": "Weekend"}

CSS = """
/* VOICE work: a twice-daily desk sheet for one investor, read in thirty seconds
   IDEA a trading desk's morning sheet: verdict boxes, a price ladder, a wall of small charts, the notes underneath
   PICTURE one year of SPY against its 50- and 200-day lines, with the price ladder beside it
   COLOUR deep green #00463c head band, white ground, green #0b7a5c / blue #2b6cb0 / orange #c8641a series, coral for losses
   TYPE Inter Tight 700 + Inter
   LAYOUT head band with finding and figures; verdict tiles; main chart + call/ladder; chart wall; sectors + movers; stock cards; folded analysis. Phone: one column in that order */
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#0d1714);--ink:light-dark(#0f1a17,#e8efec);--mute:light-dark(#53625d,#9fb0aa);--rule:light-dark(#dde5e2,#24332e);--panel:light-dark(#f4f8f6,#13201c);--head:#00463c;--lime:#e6f5c8;--up:light-dark(#0b7a5c,#5fd3a8);--down:light-dark(#d2452f,#ff8a76);--warn:light-dark(#a86200,#f0b45c);--s1:light-dark(#0b7a5c,#2fae80);--s2:light-dark(#2b6cb0,#5b9be0);--s3:light-dark(#c8641a,#d47e30);--chipr:light-dark(#e3efe9,#173029);--chipd:light-dark(#f3efe0,#2b2a1c);--bandA:light-dark(#e3f1ea,#16302a);--bandB:light-dark(#fbeedd,#3a2a14);--bandC:light-dark(#fbe3de,#3d1f1a)}
:root[data-theme=light]{color-scheme:light}
:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip;margin:0}
.band{padding-block:clamp(22px,3vw,40px);padding-left:max(5vw,16px,env(safe-area-inset-left,0px));padding-right:max(5vw,16px,env(safe-area-inset-right,0px))}
.wrap{max-width:1240px;margin:0 auto}
.top{background:var(--head);color:#fff;margin-top:calc(-1*env(safe-area-inset-top,0px));padding-top:calc(env(safe-area-inset-top,0px) + clamp(22px,3vw,40px))}
.meta{display:flex;flex-wrap:wrap;gap:6px 16px;align-items:center;color:var(--lime);font-size:14px;margin:0 0 10px}
.meta button{margin-left:auto;font:inherit;color:#fff;background:transparent;border:1px solid rgba(255,255,255,.45);border-radius:6px;padding:4px 10px;cursor:pointer}
.meta button:hover{background:rgba(255,255,255,.12)}
h1{font:700 clamp(28px,4vw,44px)/1.08 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em;margin:0 0 12px;max-width:26em}
.finding{font-size:17px;line-height:1.5;max-width:60em;margin:0;color:#f2f7f5}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(8.5em,1fr));margin-top:22px;border-top:1px solid rgba(255,255,255,.25)}
.fig1{padding:12px 12px 2px 0}
.fig1 b{display:block;font:700 clamp(20px,2.3vw,27px)/1.15 'Inter Tight',Inter,sans-serif;white-space:nowrap;font-variant-numeric:tabular-nums}
.fig1 span{font-size:13px;color:var(--lime)}
.fig1 i{font-style:normal;font-size:14px;white-space:nowrap}
.fig1 .u{color:#9ff0c9}.fig1 .d{color:#ffb4a6}
h2{font:700 clamp(21px,2.2vw,26px)/1.2 'Inter Tight',Inter,sans-serif;letter-spacing:-.01em;margin:0 0 4px}
h3{font:700 17px/1.3 'Inter Tight',Inter,sans-serif;margin:0}
.sub{color:var(--mute);font-size:14px;margin:0 0 14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,10.5em),1fr));gap:12px}
.tile{background:var(--panel);border:1px solid var(--rule);border-radius:10px;padding:14px 16px;display:flex;flex-direction:column;gap:4px}
.tile .k{font-size:14px;color:var(--mute)}
.tile .v{font:700 clamp(26px,2.8vw,34px)/1.05 'Inter Tight',Inter,sans-serif;font-variant-numeric:tabular-nums;white-space:nowrap}
.tile .s{font-size:14px}
.tile .n{font-size:13px;color:var(--mute);margin-top:auto}
.tag{display:inline-block;font-size:13px;font-weight:600;padding:1px 8px;border-radius:999px;background:var(--rule);color:var(--ink);white-space:nowrap}
.tag.up{background:color-mix(in srgb,var(--up) 18%,transparent);color:var(--up)}
.tag.down{background:color-mix(in srgb,var(--down) 18%,transparent);color:var(--down)}
.tag.warn{background:color-mix(in srgb,var(--warn) 20%,transparent);color:var(--warn)}
.gauge{position:relative;height:10px;border-radius:5px;background:var(--rule);margin:6px 0 2px;overflow:hidden}
.gauge i{position:absolute;left:0;top:0;bottom:0;background:var(--s1);border-radius:5px}
.dots{display:flex;gap:4px;margin:6px 0 2px}
.dots i{width:16px;height:10px;border-radius:3px;background:var(--rule)}
.dots i.on{background:var(--warn)}
.u2{color:var(--up)}.d2{color:var(--down)}
.main{display:grid;grid-template-columns:minmax(0,1fr);gap:20px;margin-top:24px}
@media(min-width:960px){.main{grid-template-columns:minmax(0,1.75fr) minmax(0,1fr)}}
.card{border:1px solid var(--rule);border-radius:10px;padding:16px;background:var(--bg)}
.card.grow{display:flex;flex-direction:column}
.card.grow .fig{flex:1 1 auto;min-height:300px}
.fig{position:relative;height:300px;touch-action:pan-y}
.fig.sm{height:190px}
.fig>svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
svg text{font:13px Inter,system-ui,sans-serif;fill:var(--mute);paint-order:stroke;stroke:var(--bg);stroke-width:3px}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;color:var(--mute);margin:0 0 6px}
.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;vertical-align:4px;margin-right:6px}
.tip{position:absolute;pointer-events:none;background:var(--bg);border:1px solid var(--rule);border-radius:8px;padding:6px 9px;font-size:13px;line-height:1.4;box-shadow:0 2px 8px rgba(0,0,0,.12);white-space:nowrap;z-index:2;font-variant-numeric:tabular-nums}
.tip b{font-weight:600}
.call p{margin:0 0 10px}
.call ol{margin:6px 0 0;padding-left:20px}
.call li{margin:0 0 4px}
.ladder{margin-top:14px;font-size:14px;font-variant-numeric:tabular-nums}
.lad{display:grid;grid-template-columns:minmax(0,1fr) auto 4.6em;gap:10px;padding:5px 8px;border-bottom:1px solid var(--rule);align-items:center}
.lad.px{background:var(--head);color:#fff;border-radius:6px;font-weight:600}
.lad .p{text-align:right;white-space:nowrap}
.lad .q{text-align:right;color:var(--mute);white-space:nowrap}
.lad.px .q{color:var(--lime)}
.wall{display:grid;grid-template-columns:minmax(0,1fr);gap:16px}
@media(min-width:700px){.wall{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(min-width:1100px){.wall.w3{grid-template-columns:repeat(3,minmax(0,1fr))}}
.cap{font-size:13px;color:var(--mute);margin:8px 0 0}
.board{display:grid;gap:0}
.row{display:grid;grid-template-columns:minmax(7.5em,10em) minmax(0,1fr) 4.4em 4.4em 4.6em;align-items:center;gap:10px;font-size:14px;padding:5px 0;border-bottom:1px solid var(--rule)}
.row.h{color:var(--mute);font-size:13px;border-bottom:1px solid var(--ink)}
.track{position:relative;height:14px}
.track .mid{position:absolute;left:50%;top:-3px;bottom:-3px;border-left:1px solid var(--mute)}
.bar{position:absolute;top:1px;height:12px;border-radius:2px}
.bar.u{background:var(--up)}.bar.d{background:var(--down)}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.two{display:grid;grid-template-columns:minmax(0,1fr);gap:28px}
@media(min-width:960px){.two{grid-template-columns:minmax(0,1.6fr) minmax(0,1fr)}}
.mv{display:grid;grid-template-columns:3.6em minmax(0,1fr) 4.4em;gap:8px;font-size:14px;padding:4px 0;border-bottom:1px solid var(--rule);align-items:center}
.mv span:nth-child(2){overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--mute)}
.mvcols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,15em),1fr));gap:18px}
.stocks{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}
.stk{display:flex;flex-direction:column;gap:8px}
.stk .hd{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap}
.stk .nm{color:var(--mute);font-size:13px}
.stk .px{font:700 22px/1.1 'Inter Tight',Inter,sans-serif;font-variant-numeric:tabular-nums}
.spark{position:relative;height:64px}
.spark>svg{position:absolute;inset:0;width:100%;height:100%}
.kv{display:grid;grid-template-columns:1fr auto;gap:2px 12px;font-size:14px;margin:0}
.kv dt{color:var(--mute)}
.kv dd{margin:0;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
details{border-top:1px solid var(--rule)}
details>summary{cursor:pointer;font-weight:600;padding:10px 0;list-style-position:inside}
details[open]>summary{margin-bottom:4px}
.stk details{font-size:15px}
.body{max-width:860px}
.body p,.body li{max-width:75ch}
.body table,.tbl{border-collapse:collapse;font-size:14px;width:100%}
.body th,.body td,.tbl th,.tbl td{border-bottom:1px solid var(--rule);padding:6px 8px;text-align:left;vertical-align:top}
.body th,.tbl th{border-bottom:1px solid var(--ink);font-weight:600}
.scroll{overflow-x:auto}
.tbl th.num,.tbl td.num{text-align:right}
blockquote{margin:14px 0;padding:10px 14px;background:var(--panel);border-left:3px solid var(--head)}
.c{display:inline;font-size:12.5px;line-height:1.4;padding:1px 5px;border-radius:4px;margin:0 2px;overflow-wrap:anywhere;box-decoration-break:clone;-webkit-box-decoration-break:clone;vertical-align:1px;font-variant-numeric:tabular-nums;background:var(--chipr);color:var(--ink)}
.c.d{background:var(--chipd)}
.top .c{background:rgba(255,255,255,.16);color:#e9f3ef;cursor:pointer;font-size:0;padding:0 7px;line-height:1}
.top .c::before{content:attr(data-k);font-size:11px;font-weight:600;vertical-align:2px}
.top .c.open{font-size:12.5px;padding:1px 5px}
.top .c.open::before{content:none}
body.nocite .c{display:none}
.pills{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 6px}
.pill{font-size:13px;padding:4px 10px;border-radius:999px;border:1px solid var(--rule)}
.pill.use{background:var(--chipr);border-color:transparent;font-weight:600}
.pill.bg{background:var(--chipd);border-color:transparent}
.pill.off{color:var(--mute)}
.note{color:var(--mute);font-size:14px}
code{font-size:13.5px;overflow-wrap:anywhere}
.err{color:var(--down)}
.tools{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.tools button{font:inherit;font-size:14px;color:var(--ink);background:var(--panel);border:1px solid var(--rule);border-radius:6px;padding:4px 10px;cursor:pointer}
.macs{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13em),1fr));gap:0 18px}
.mac{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:0 10px;padding:8px 0;border-bottom:1px solid var(--rule);font-size:14px}
.mac .k{color:var(--mute)}
.mac b{font:700 18px/1.2 'Inter Tight',Inter,sans-serif;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.mac .s{grid-column:2;text-align:right;color:var(--mute);font-size:13px;white-space:nowrap}
.mac .n{grid-column:1;grid-row:2;font-size:13px;color:var(--mute)}
.mac .tag{font-size:12px;font-weight:500;padding:0 6px}
.empty{display:flex;align-items:center;justify-content:center;height:100%;color:var(--mute);font-size:14px;text-align:center;padding:0 16px}
@media(max-width:600px){.row{grid-template-columns:minmax(6.5em,8em) minmax(0,1fr) 4.2em 4.4em;font-size:13px}.row .b2{display:none}table{font-size:13px}th,td{padding:6px 4px}.fig{height:240px}}
"""

JS = r"""
{
const D = JSON.parse(document.getElementById('page-data').textContent);
const NS = 'http://www.w3.org/2000/svg';
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const FMT = {
  num: x => x.toLocaleString('en-US', {maximumFractionDigits: 2, minimumFractionDigits: 2}),
  int: x => Math.round(x).toLocaleString('en-US'),
  pct0: x => (x * 100).toFixed(0) + '%',
  pct1: x => (x * 100).toFixed(1) + '%',
  yld: x => x.toFixed(2) + '%',
  z: x => (x >= 0 ? '+' : '') + x.toFixed(2),
};
function niceStep(span, n) {
  const raw = span / Math.max(n, 1), p = 10 ** Math.floor(Math.log10(raw)), f = raw / p;
  return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p;
}
function dlabel(s, monthly) {
  const [y, m] = s.split('-');
  return monthly ? y : MON[+m - 1] + (m === '01' ? ' ' + y.slice(2) : '');
}
function chart(box, c) {
  const n = c.d.length;
  const tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true;
  const draw = () => {
    const W = box.clientWidth, H = box.clientHeight;
    if (!W || !H) return;
    const fy = FMT[c.fmt || 'num'];
    const vals = [];
    c.s.forEach(s => s.v.forEach(v => { if (v != null) vals.push(v); }));
    (c.refs || []).forEach(r => vals.push(r.y));
    if (c.zero) vals.push(0);
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (c.min != null) lo = Math.min(lo, c.min);
    if (c.max != null) hi = Math.max(hi, c.max);
    if (hi === lo) { hi += 1; lo -= 1; }
    const step = niceStep(hi - lo, H < 220 ? 3 : 5);
    lo = c.floor0 ? Math.min(0, Math.floor(lo / step) * step) : Math.floor(lo / step) * step;
    hi = Math.ceil(hi / step) * step;
    const fa = (c.fmt || 'num') === 'num' && step >= 1 ? FMT.int : (c.fmt === 'yld' ? (x => x.toFixed(step < 0.1 ? 2 : 1) + '%') : fy);
    const tw = Math.max(...[lo, hi].map(v => fa(v).length)) * 7.4 + 8;
    const L = tw, R = 10, T = 10, B = 24, pw = W - L - R, ph = H - T - B;
    const X = i => L + (n < 2 ? pw / 2 : i / (n - 1) * pw);
    const Y = v => T + (hi - v) / (hi - lo) * ph;
    let g = '';
    (c.bands || []).forEach(b => {
      g += `<rect x="${X(b.a) - (b.a ? pw / (n - 1) / 2 : 0)}" y="${T}" width="${Math.max(1, X(b.b) - X(b.a) + pw / Math.max(n - 1, 1))}" height="${ph}" fill="var(--band${b.c})"/>`;
    });
    for (let v = lo; v <= hi + step / 2; v += step) {
      g += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--rule)"/>`;
      g += `<text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${esc(fa(v))}</text>`;
    }
    const monthly = c.monthly, minGap = monthly ? 56 : 52;
    let lastX = -1e9;
    for (let i = 0; i < n; i++) {
      const cur = c.d[i], prev = i ? c.d[i - 1] : null;
      const brk = monthly ? (!prev || cur.slice(0, 4) !== prev.slice(0, 4)) : (!prev || cur.slice(5, 7) !== prev.slice(5, 7));
      if (!brk || !prev) continue;
      if (monthly && (+cur.slice(0, 4)) % (W < 520 ? 10 : 5) !== 0) continue;
      const x = X(i);
      if (x - lastX < minGap || x > W - R - 16) continue;
      lastX = x;
      g += `<line x1="${x}" x2="${x}" y1="${T + ph}" y2="${T + ph + 4}" stroke="var(--mute)"/>`;
      g += `<text x="${x}" y="${H - 6}" text-anchor="middle">${esc(dlabel(cur, monthly))}</text>`;
    }
    (c.refs || []).forEach(r => {
      if (r.y < lo || r.y > hi) return;
      g += `<line x1="${L}" x2="${W - R}" y1="${Y(r.y)}" y2="${Y(r.y)}" stroke="var(--mute)" stroke-dasharray="4 4"/>`;
      g += `<text x="${W - R}" y="${Y(r.y) - 5}" text-anchor="end">${esc(r.label)}</text>`;
    });
    c.s.forEach(s => {
      let p = '', on = false, first = null, last = null;
      s.v.forEach((v, i) => {
        if (v == null) { on = false; return; }
        const x = X(i), y = Y(v);
        if (!on) { p += `M${x},${y}`; on = true; if (first == null) first = i; }
        else p += c.step ? `H${x}V${y}` : `L${x},${y}`;
        last = i;
      });
      if (!p) return;
      if (s.area) g += `<path d="${p}L${X(last)},${Y(0)}L${X(first)},${Y(0)}Z" fill="var(--${s.col})" opacity=".16"/>`;
      g += `<path d="${p}" fill="none" stroke="var(--${s.col})" stroke-width="${s.w || 2}" stroke-linejoin="round"/>`;
    });
    g += `<line class="xh" x1="0" x2="0" y1="${T}" y2="${T + ph}" stroke="var(--mute)" visibility="hidden"/>`;
    c.s.forEach((s, k) => { g += `<circle class="dot${k}" r="4" fill="var(--${s.col})" stroke="var(--bg)" stroke-width="2" visibility="hidden"/>`; });
    const svg = box.querySelector('svg') || box.appendChild(document.createElementNS(NS, 'svg'));
    svg.innerHTML = g;
    if (!tip.isConnected) box.appendChild(tip);
    box.onpointerleave = () => { tip.hidden = true; svg.querySelectorAll('.xh,circle').forEach(e => e.setAttribute('visibility', 'hidden')); };
    box.onpointermove = ev => {
      const r = box.getBoundingClientRect(), mx = ev.clientX - r.left;
      const i = Math.max(0, Math.min(n - 1, Math.round((mx - L) / pw * (n - 1))));
      const x = X(i), xh = svg.querySelector('.xh');
      xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible');
      let rows = `<b>${esc(c.d[i])}</b>`;
      c.s.forEach((s, k) => {
        const v = s.v[i], dot = svg.querySelector('.dot' + k);
        if (v == null) { dot.setAttribute('visibility', 'hidden'); return; }
        dot.setAttribute('cx', x); dot.setAttribute('cy', Y(v)); dot.setAttribute('visibility', 'visible');
        rows += `<br><span style="color:var(--${s.col})">●</span> ${esc(s.name)} ${esc(FMT[s.fmt || c.fmt || 'num'](v))}`;
      });
      if (c.extra) rows += `<br>${esc(c.extra[i] || '')}`;
      tip.innerHTML = rows; tip.hidden = false;
      const tw2 = tip.offsetWidth;
      tip.style.left = Math.min(Math.max(0, x + 12 + tw2 > W ? x - tw2 - 12 : x + 12), Math.max(0, W - tw2)) + 'px';
      tip.style.top = T + 'px';
    };
  };
  const ro = new ResizeObserver(draw); ro.observe(box);
}
function spark(box, c) {
  const draw = () => {
    const W = box.clientWidth, H = box.clientHeight, v = c.v.filter(x => x != null);
    if (!W || v.length < 2) return;
    const all = v.concat((c.ma || []).filter(x => x != null));
    const lo = Math.min(...all), hi = Math.max(...all), n = c.v.length;
    const X = i => 2 + i / (n - 1) * (W - 4), Y = y => 4 + (hi - y) / ((hi - lo) || 1) * (H - 8);
    const path = arr => { let p = '', on = false; arr.forEach((y, i) => { if (y == null) { on = false; return; } p += (on ? 'L' : 'M') + X(i) + ',' + Y(y); on = true; }); return p; };
    const col = v[v.length - 1] >= v[0] ? 'up' : 'down';
    let g = c.ma ? `<path d="${path(c.ma)}" fill="none" stroke="var(--s3)" stroke-width="1.5" stroke-dasharray="3 3"/>` : '';
    g += `<path d="${path(c.v)}" fill="none" stroke="var(--${col})" stroke-width="2"/>`;
    const svg = box.querySelector('svg') || box.appendChild(document.createElementNS(NS, 'svg'));
    svg.innerHTML = g;
  };
  const ro2 = new ResizeObserver(draw); ro2.observe(box);
}
document.querySelectorAll('[data-chart]').forEach(el => {
  const c = D.charts[el.dataset.chart];
  if (c) { try { chart(el, c); } catch (e) { el.innerHTML = '<div class="empty">Chart failed to draw</div>'; } }
});
document.querySelectorAll('[data-spark]').forEach(el => {
  const c = D.sparks[el.dataset.spark];
  if (c) { try { spark(el, c); } catch (e) {} }
});
document.querySelectorAll('.top .c').forEach(c => { c.tabIndex = 0; c.setAttribute('role', 'button'); c.onclick = () => c.classList.toggle('open'); c.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); c.classList.toggle('open'); } }; });
const cb = document.getElementById('cite-toggle');
const setCite = on => { document.body.classList.toggle('nocite', !on); cb.textContent = on ? 'Hide citations' : 'Show citations'; cb.setAttribute('aria-pressed', String(!on)); };
let citeOn = true;
try { citeOn = localStorage.getItem('ta-cite') !== 'off'; } catch (e) {}
setCite(citeOn);
cb.onclick = () => { citeOn = !citeOn; setCite(citeOn); try { localStorage.setItem('ta-cite', citeOn ? 'on' : 'off'); } catch (e) {} };
const xb = document.getElementById('expand-all');
if (xb) xb.onclick = () => {
  const ds = [...document.querySelectorAll('#analysis details')], open = !ds.every(d => d.open);
  ds.forEach(d => { d.open = open; }); xb.textContent = open ? 'Collapse all' : 'Expand all';
};
}
"""


# ---------------------------------------------------------------- helpers
def esc(x) -> str:
    return html.escape(str(x))


def pct(x, nd=1, sign=True):
    if x is None:
        return "–"
    return f"{x * 100:+.{nd}f}%" if sign else f"{x * 100:.{nd}f}%"


def num(x, nd=2):
    return "–" if x is None else f"{x:,.{nd}f}"


def ud(x):
    return "u2" if (x or 0) >= 0 else "d2"


def chips(text: str) -> str:
    def rep(m):
        kind, body = m.group(1), m.group(2)
        label = ("Rule " if kind == "R" else "Data ") + body
        return (f'<span class="c {"r" if kind == "R" else "d"}" data-k="{"rule" if kind == "R" else "data"}" '
                f'title="{html.escape(label)}">{html.escape(body)}</span>')
    return CITE.sub(rep, text)


def md(text: str) -> str:
    out = markdown.markdown(chips(text), extensions=["tables", "sane_lists"])
    out = re.sub(r"<table>", '<div class="scroll"><table>', out).replace("</table>", "</table></div>")
    return out.replace("<a href=", '<a target="_blank" rel="noopener" href=')


def inline(text: str) -> str:
    """One markdown line -> HTML without the surrounding <p>."""
    out = md(text).strip()
    return re.sub(r"^<p>(.*)</p>$", r"\1", out, flags=re.S)


def plain(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", CITE.sub("", text))).strip()


# ---------------------------------------------------------------- report parsing
STANCE_RE = re.compile(r"\*\*\s*(?:Stance|立場)\s*[:：]?\s*\*\*\s*[:：]?\s*(.+)")
STOCK_HEAD = re.compile(r"^###\s+([A-Za-z0-9.\-]+)\s*[|｜]\s*(.+)$", re.M)


def parse_report(report_md: str) -> dict:
    lines = report_md.strip().splitlines()
    title = "Daily market read"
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
    sections, head, buf = [], None, []
    for ln in lines:
        if ln.startswith("## "):
            if head is not None or "".join(buf).strip():
                sections.append([head, "\n".join(buf).strip()])
            head, buf = ln[3:].strip(), []
        else:
            buf.append(ln)
    if head is not None or "".join(buf).strip():
        sections.append([head, "\n".join(buf).strip()])
    rep = {"title": title, "finding": finding, "sections": [], "stance": None, "risks": [], "stocks": {}, "stocks_intro": None}
    for head, body in sections:
        h = (head or "").lower()
        kind = "other"
        if STOCK_HEAD.search(body):
            kind = "stocks"
        elif STANCE_RE.search(body):
            kind = "view"
        elif "risk" in h or "風險" in h:
            kind = "risks"
        rep["sections"].append({"head": head or "Notes", "body": body, "kind": kind})
        if kind == "view" and rep["stance"] is None:
            rep["stance"] = STANCE_RE.search(body).group(1).strip()
        if kind == "risks":
            for item in re.findall(r"^(?:\d+[.)]|[-*])\s+(.+)$", body, re.M):
                m = re.match(r"\*\*(.+?)\*\*", item)
                t = plain(m.group(1)) if m else plain(re.split(r"(?<=[.。])\s", item)[0])
                rep["risks"].append(t.rstrip(":：. "))
        if kind == "stocks":
            parts = STOCK_HEAD.split(body)
            rep["stocks_intro"] = parts[0].strip()
            for i in range(1, len(parts) - 2, 3):
                rep["stocks"][parts[i].upper()] = {"stance": parts[i + 1].strip(), "body": parts[i + 2].strip()}
    return rep


def stance_class(text: str | None) -> str:
    t = (text or "").lower()
    if re.search(r"bear|偏空|看空|defensive|減碼|sell|reduce|trim", t):
        return "down" if re.search(r"bear|偏空|看空|sell", t) else "warn"
    if re.search(r"bull|偏多|看多|加碼|buy|add", t):
        return "up"
    return ""


# ---------------------------------------------------------------- top of page
def figures(snap):
    t, m = snap["technicals"], snap["metrics"]
    spec = [("SPY", "S&P 500 (SPY)", "{:,.2f}"), ("QQQ", "Nasdaq 100 (QQQ)", "{:,.2f}"), ("ES", "S&P futures", "{:,.0f}"),
            ("VIX", "VIX", "{:.2f}"), ("TNX", "10-year yield", "{:.2f}%"), ("DXY", "Dollar index", "{:.2f}"),
            ("OIL", "WTI oil", "{:.2f}")]
    out = []
    for key, label, fmt in spec:
        d = t.get(key)
        if not d or d.get("close") is None:
            continue
        if key == "TNX" and d.get("prev_close"):  # ^TNX is quoted in percent (4.93 = 4.93%)
            diff = (d["close"] - d["prev_close"]) * 100
            ch = f'<i class="{"u" if diff >= 0 else "d"}">{diff:+.0f} bp</i>'
        else:
            r = d.get("ret_1d")
            ch = f'<i class="{"u" if (r or 0) >= 0 else "d"}">{pct(r, 2)}</i>' if r is not None else ""
        out.append(f'<div class="fig1"><span>{label}</span><b>{fmt.format(d["close"])}</b>{ch}</div>')
    if m.get("breadth.pct_above_200d") is not None:
        out.append(f'<div class="fig1"><span>S&amp;P 500 above 200-day</span><b>{pct(m["breadth.pct_above_200d"], 0, False)}</b>'
                   f'<i>50-day {pct(m.get("breadth.pct_above_50d"), 0, False)}</i></div>')
    return "".join(out)


def tile(k, v, s="", n="", extra=""):
    return f'<div class="tile"><span class="k">{k}</span><span class="v">{v}</span>{extra}<span class="s">{s}</span><span class="n">{n}</span></div>'


def verdict_tiles(snap):
    m, reg = snap["metrics"], snap.get("regime") or {}
    tiles = []
    exp = m.get("regime.exposure")
    if exp is not None:
        phase = reg.get("phase") or PHASE_BY_CODE.get(m.get("regime.phase_code"), "")
        mon = m.get("regime.monthly_exposure")
        tiles.append(tile("Total stock exposure cap", pct(exp, 0, False),
                          f'<span class="tag {"up" if exp >= 1 else "warn" if exp > 0 else "down"}">{esc(PHASE_EN.get(phase, phase.title()))}</span>',
                          "core-exposure" + (f" · month-end rule reads {pct(mon, 0, False)}" if mon is not None and mon != exp else ""),
                          f'<div class="gauge"><i style="width:{max(0, min(1, exp)) * 100:.0f}%"></i></div>'))
    else:
        tiles.append(tile("Total stock exposure cap", "–", "Exposure rule not in this run", "Needs the core-exposure rule and scripts/regime.py"))
    g = m.get("regime.gspc_vs_sma200")
    d200 = g if g is not None else m.get("SPY.dist_sma200")
    if d200 is not None:
        ok = m.get("regime.trend_ok")
        label = ("Trend intact" if ok else "Trend broken") if ok is not None else ("Above 200-day" if d200 >= 0 else "Below 200-day")
        cls = "up" if (ok if ok is not None else d200 >= 0) else "down"
        src = "S&amp;P 500 index" if g is not None else "SPY"
        tiles.append(tile(f"Trend: {src} vs 200-day", f'<span class="{ud(d200)}">{pct(d200, 2)}</span>',
                          f'<span class="tag {cls}">{label}</span>', f"200-day {num(m.get('regime.gspc_sma200') if g is not None else m.get('SPY.sma200'))}"))
    z = m.get("regime.afv_z")
    if z is not None:
        band = "Very expensive" if m.get("regime.val_very_hi") else "Expensive" if m.get("regime.val_hi") else "Not expensive"
        cls = "down" if m.get("regime.val_very_hi") else "warn" if m.get("regime.val_hi") else "up"
        cape = m.get("regime.cape")
        tiles.append(tile("Valuation (AFV z-score)", f"{z:+.2f}", f'<span class="tag {cls}">{band}</span>',
                          "Lower = more expensive" + (f" · CAPE {cape:.1f}" if cape else "")))
    else:
        tiles.append(tile("Valuation (AFV z-score)", "–", "Valuation model not in this run", "Needs the valuation research (AFV)"))
    keys = [k for k in PRESSURE_EN if f"regime.p_{k}" in m]
    if keys:
        lit = [k for k in keys if m.get(f"regime.p_{k}")]
        dots = '<div class="dots">' + "".join(f'<i class="{"on" if k in lit else ""}" title="{esc(PRESSURE_EN[k])}"></i>' for k in keys) + "</div>"
        tiles.append(tile("Crash-precursor pressure", f"{len(lit)} of {len(keys)}", "; ".join(PRESSURE_EN[k] for k in lit) or "No macro pressure signal lit",
                          "Macro pressure leg of sit-crash-precursors", dots))
    vix = snap["technicals"].get("VIX") or {}
    if vix.get("close") is not None:
        v = vix["close"]
        tiles.append(tile("Volatility (VIX)", f"{v:.2f}", f'<span class="tag {"up" if v < 20 else "warn" if v < 30 else "down"}">'
                          f'{"Calm, under 20" if v < 20 else "Elevated, 20–30" if v < 30 else "Stress, over 30"}</span>',
                          f"Day {pct(vix.get('ret_1d'))} · 1-month high {num(vix.get('high_1m'))}"))
    b = m.get("breadth.pct_above_200d")
    if b is not None:
        tiles.append(tile("Breadth: above 200-day", pct(b, 0, False), f"50-day {pct(m.get('breadth.pct_above_50d'), 0, False)}",
                          f"Equal weight vs SPY, 1 month {pct(m.get('derived.rsp_minus_spy_1m'))}" if m.get("derived.rsp_minus_spy_1m") is not None else "S&amp;P 500 members",
                          f'<div class="gauge"><i style="width:{b * 100:.0f}%;background:var(--s2)"></i></div>'))
    return '<div class="tiles">' + "".join(tiles) + "</div>"


def ladder(snap):
    t = snap["technicals"].get("SPY") or {}
    c = t.get("close")
    if c is None:
        return ""
    lv = [("52-week high", t.get("high_52w")), ("1-month high", t.get("high_1m")), ("50-day average", t.get("sma50")),
          ("20-day average", t.get("sma20")), ("200-day average", t.get("sma200")), ("1-month low", t.get("low_1m")),
          ("52-week low", t.get("low_52w"))]
    if t.get("atr14"):
        lv.append(("Close − 1.5 × ATR14", c - 1.5 * t["atr14"]))
    rows = sorted([(n, v) for n, v in lv if v is not None] + [("SPY last close", c)], key=lambda r: -r[1])
    out = []
    for n, v in rows:
        if n == "SPY last close":
            out.append(f'<div class="lad px"><span>{n}</span><span class="p">{v:,.2f}</span><span class="q">{t.get("date", "")[5:]}</span></div>')
        else:
            out.append(f'<div class="lad"><span>{n}</span><span class="p">{v:,.2f}</span><span class="q">{(v / c - 1) * 100:+.1f}%</span></div>')
    return ('<div class="ladder"><h3>SPY price ladder</h3><p class="sub" style="margin:2px 0 6px">Levels from the snapshot, '
            'sorted by price; right column is the distance from the last close. The report decides which ones matter.</p>'
            + "".join(out) + "</div>")


# ---------------------------------------------------------------- chart data
def _read_csv(paths):
    for p in paths:
        if p.exists():
            try:
                with p.open(encoding="utf-8") as f:
                    return list(csv.DictReader(f)), p
            except Exception:  # noqa: BLE001
                continue
    return None, None


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def chart_data(snap, root: Path) -> tuple[dict, dict, list]:
    ser, m = snap.get("series") or {}, snap["metrics"]
    charts, sparks, cards = {}, {}, []

    def add(key, title, sub, big=False, legend=None, note=""):
        cards.append({"key": key, "title": title, "sub": sub, "big": big, "legend": legend or [], "note": note})

    spy = ser.get("SPY")
    if spy and spy.get("d"):
        charts["spy"] = {"d": spy["d"], "fmt": "num", "s": [
            {"name": "SPY", "col": "s1", "v": spy["close"], "w": 2.5},
            {"name": "50-day", "col": "s2", "v": spy.get("sma50", [])},
            {"name": "200-day", "col": "s3", "v": spy.get("sma200", [])}]}
        d = m.get("SPY.dist_sma200")
        title = (f"SPY is {abs(d) * 100:.1f}% {'above' if d >= 0 else 'below'} its 200-day average" if d is not None
                 else "SPY over the past year")
        add("spy", title, f"Daily close with 50- and 200-day averages, last {len(spy['d'])} sessions", big=True,
            legend=[("s1", "SPY close"), ("s2", "50-day"), ("s3", "200-day")])
        if spy.get("dd"):
            charts["dd"] = {"d": spy["d"], "fmt": "pct1", "zero": True, "s": [{"name": "Drawdown", "col": "down", "v": spy["dd"], "area": True}]}
            dd = [x for x in spy["dd"] if x is not None]
            add("dd", f"{abs(dd[-1]) * 100:.1f}% below the 52-week closing high", f"Deepest in this window: {min(dd) * 100:.1f}%")
    vix = ser.get("VIX")
    if vix and vix.get("d"):
        charts["vix"] = {"d": vix["d"], "fmt": "num", "min": 10, "refs": [{"y": 20, "label": "20"}, {"y": 30, "label": "30"}],
                         "s": [{"name": "VIX", "col": "s2", "v": vix["close"]}]}
        vv = [x for x in vix["close"] if x is not None]
        add("vix", f"VIX {vv[-1]:.1f}; one-year range {min(vv):.1f}–{max(vv):.1f}", "Dashed lines at 20 and 30")
    br = ser.get("breadth")
    if br and br.get("d"):
        charts["breadth"] = {"d": br["d"], "fmt": "pct0", "min": 0, "max": 1, "refs": [{"y": 0.5, "label": "50%"}], "s": [
            {"name": "Above 200-day", "col": "s1", "v": br["above200"]}, {"name": "Above 50-day", "col": "s2", "v": br["above50"]}]}
        a = [x for x in br["above200"] if x is not None]
        add("breadth", f"{a[-1] * 100:.0f}% of S&P 500 members are above their 200-day" if a else "Market breadth",
            "Share of members above their 50- and 200-day averages", legend=[("s1", "Above 200-day"), ("s2", "Above 50-day")])
    tnx = ser.get("TNX")
    if tnx and tnx.get("d"):
        charts["tnx"] = {"d": tnx["d"], "fmt": "yld", "s": [{"name": "10-year", "col": "s3", "v": tnx["close"]}]}
        tv = [x for x in tnx["close"] if x is not None]
        chg = (tv[-1] - tv[-22]) * 100 if len(tv) > 22 else None
        add("tnx", f"10-year yield {tv[-1]:.2f}%" + (f", {chg:+.0f} bp in a month" if chg is not None else ""), "Yahoo ^TNX, daily close")

    rows, _ = _read_csv([root / "research" / "exposure-regime" / "output" / "exposure_history.csv"])
    if rows:
        rows = [r for r in rows if r.get("date", "") >= "2005"]
        d = [r["date"][:7] for r in rows]
        ex = [_f(r.get("exposure")) for r in rows]
        ph = [r.get("phase", "") for r in rows]
        reg = snap.get("regime") or {}
        if m.get("regime.exposure") is not None and reg.get("as_of_price"):
            d.append(reg["as_of_price"][:10] + " (today)")
            ex.append(m["regime.exposure"])
            ph.append(reg.get("phase", ""))
        charts["exposure"] = {"d": d, "fmt": "pct0", "min": 0, "max": 1, "step": True, "monthly": True,
                              "extra": [PHASE_EN.get(p, p) for p in ph],
                              "s": [{"name": "Exposure cap", "col": "s1", "v": ex, "area": True}]}
        add("exposure", f"Exposure cap {pct(ex[-1], 0, False)} now ({PHASE_EN.get(ph[-1], ph[-1])}); the same rule since 2005",
            "Month-end backtest of core-exposure (research) plus today's daily reading; hover for the phase")

    rows, src = _read_csv([root / "data" / "cache" / "regime" / "afv_monthly.csv",
                           root / "research" / "valuation" / "output" / "afv_monthly.csv",
                           root / "research" / "exposure-regime" / "data" / "afv_monthly.csv"])
    if rows:
        key = "month" if "month" in rows[0] else next(iter(rows[0]))
        rows = [r for r in rows if r.get(key, "") >= "1990" and _f(r.get("z")) is not None]
        if rows:
            z = [_f(r["z"]) for r in rows]
            charts["afv"] = {"d": [r[key][:7] for r in rows], "fmt": "z", "zero": True, "monthly": True,
                             "refs": [{"y": 0, "label": "30-year norm"}], "s": [{"name": "AFV z", "col": "s2", "v": z}]}
            add("afv", f"Valuation z-score {z[-1]:+.2f} ({rows[-1][key][:7]}); below zero is expensive",
                "Monthly AFV score from the valuation model (lower = more expensive)", note=str(src.relative_to(root)))

    for name in (snap.get("universe") or {}).get("watchlist", []):
        s = ser.get(name)
        if s and s.get("close"):
            sparks[name] = {"v": s["close"], "ma": s.get("sma200")}
    return charts, sparks, cards


def chart_cards(cards):
    def one(c, cls=""):
        leg = "".join(f'<span><i style="background:var(--{col})"></i>{esc(lbl)}</span>' for col, lbl in c["legend"])
        return (f'<div class="card {cls}"><h3>{esc(c["title"])}</h3><p class="sub" style="margin:2px 0 8px">{esc(c["sub"])}</p>'
                + (f'<div class="legend">{leg}</div>' if leg else "")
                + f'<div class="fig{"" if c["big"] else " sm"}" data-chart="{c["key"]}" role="img" aria-label="{esc(c["title"])}"></div>'
                + (f'<p class="cap">Source: <code>{esc(c["note"])}</code></p>' if c["note"] else "") + "</div>")
    big = [c for c in cards if c["big"]]
    rest = [c for c in cards if not c["big"]]
    big_html = one(big[0], "grow") if big else ""
    return (big_html if big else '<div class="card"><div class="fig"><div class="empty">No price history in this snapshot '
            '(it arrives with the next data fetch)</div></div></div>'), "".join(one(c) for c in rest), len(rest)


def macro_strip(snap):
    """Rates, credit and economy from snap["macro"], each with its data date and source."""
    mac = snap.get("macro") or {}
    out = []
    for sid, d in mac.items():
        if not isinstance(d, dict) or d.get("value") is None:
            continue
        label, kind = MACRO_EN.get(sid, (d.get("label") or sid, "num"))
        v, p = d["value"], d.get("prev")
        if kind == "yoy":
            if d.get("yoy") is None:
                continue
            val, chg = pct(d["yoy"], 1, False), ""
        elif kind == "int":
            val = f"{v:,.0f}"
            chg = f"{(v - p):+,.0f}" if p is not None else ""
        else:
            val = f"{v:.2f}{'%' if kind in ('%', 'pt') else ''}"
            if p is None:
                chg = ""
            elif kind in ("%", "pp"):
                chg = f"{(v - p) * 100:+.0f} bp"
            else:
                chg = f"{v - p:+.2f}{' pt' if kind == 'pt' else ''}"
        src = d.get("source") or "FRED"
        tags = f'<span class="tag">{esc(src)}</span>'
        if d.get("stale"):
            tags += ' <span class="tag warn">old copy</span>'
        out.append(f'<div class="mac"><span class="k">{esc(label)}</span><b>{val}</b>'
                   f'<span class="s">{esc(chg)}{" vs prior" if chg else ""}</span>'
                   f'<span class="n">as of {esc(str(d.get("date", ""))[:10])} {tags}</span></div>')
    if not out:
        return ('<p class="note">No macro data this run (FRED and its fallbacks were unreachable); '
                'the report marks the affected parts as data insufficient.</p>')
    return '<div class="macs">' + "".join(out) + "</div>"


# ---------------------------------------------------------------- institutional flow (scripts/flow.py)
FLOW_GROUP = {"am": ("Asset managers", "s1"), "lev": ("Hedge funds", "s3"), "dealer": ("Dealers", "s2")}
FLOW_MKT = {"ES": "S&P 500 futures", "NQ": "Nasdaq-100 futures"}


def _ztag(z):
    if z is None:
        return ""
    a = abs(z)
    lab = "Extreme" if a >= 2 else "Elevated" if a >= 1 and z > 0 else "Low" if a >= 1 else "Normal"
    return f'<span class="tag {"warn" if a >= 2 else ""}">{lab}, z {z:+.2f}</span>'


def flow_section(snap, charts) -> str:
    """CFTC futures positioning + FINRA dark-pool flow. Adds its charts to `charts`; returns the section HTML."""
    fl = snap.get("flow")
    if not fl:
        return ""
    ser = (snap.get("series") or {}).get("flow") or {}
    m, src, cf = snap["metrics"], fl.get("sources") or {}, fl.get("cftc") or {}
    tiles = []
    for code, g in (("ES", "am"), ("ES", "lev"), ("NQ", "dealer")):
        row = cf.get(code)
        if not row or row.get(f"{g}_net") is None:
            continue
        d4 = row.get(f"{g}_d4")
        tiles.append(tile(f"{FLOW_MKT[code]}: {FLOW_GROUP[g][0].lower()} net", f"{row[f'{g}_net']:+.1f}%", _ztag(row.get(f"{g}_z")),
                          f"% of open interest · 4-week change {d4:+.1f} pp" if d4 is not None else "% of open interest"))
    if m.get("flow.dix_5d_pct") is not None:
        tiles.append(tile("Dark-pool short ratio (large caps, 5-day)", f"{m['flow.dix_5d_pct']:.1f}%", _ztag(m.get("flow.dix_z")),
                          "Short share of off-exchange volume, dollar-weighted (DIX-style)"))
    cards = []
    for code in ("ES", "NQ"):
        c = ser.get(f"cftc_{code}")
        if c and c.get("d"):
            key = f"flow_{code}"
            charts[key] = {"d": c["d"], "fmt": "yld", "zero": True,
                           "s": [{"name": FLOW_GROUP[g][0], "col": FLOW_GROUP[g][1], "v": c[g]} for g in FLOW_GROUP]}
            leg = "".join(f'<span><i style="background:var(--{col})"></i>{lbl}</span>' for lbl, col in FLOW_GROUP.values())
            cards.append(f'<div class="card"><h3>{FLOW_MKT[code]}: net positions by trader group</h3>'
                         f'<p class="sub" style="margin:2px 0 8px">Net long as % of open interest, weekly over the past 3 years (CFTC, as of Tuesday)</p>'
                         f'<div class="legend">{leg}</div><div class="fig sm" data-chart="{key}" role="img" aria-label="{FLOW_MKT[code]} positioning"></div></div>')
    dx = ser.get("dix")
    if dx and dx.get("d"):
        charts["flow_dix"] = {"d": dx["d"], "fmt": "yld", "s": [{"name": "Short ratio (5-day)", "col": "s2", "v": dx["dix_5d"]}]}
        cards.append('<div class="card"><h3>Dark-pool short ratio, large caps</h3><p class="sub" style="margin:2px 0 8px">'
                     '5-day average of short volume ÷ off-exchange volume, 50 large caps (FINRA)</p>'
                     '<div class="fig sm" data-chart="flow_dix" role="img" aria-label="Dark-pool short ratio"></div></div>')
    rows = []
    for r in fl.get("symbols") or []:
        z = r.get("short_z")
        share, avg = r.get("ats_share"), r.get("ats_share_avg")
        rows.append(f"<tr><td><b>{esc(r['symbol'])}</b></td><td class='num'>{num(r.get('short_5d'), 1)}%</td>"
                    f"<td class='num'>{'' if z is None else f'{z:+.2f}'}</td>"
                    f"<td class='num'>{'–' if share is None else f'{share:.1f}%'}</td><td class='num'>{'–' if avg is None else f'{avg:.1f}%'}</td></tr>")
    table = ("<div class='scroll'><table class='tbl'><thead><tr><th>Symbol</th><th class='num'>Short ratio 5d</th><th class='num'>z, 1y</th>"
             "<th class='num'>Dark pool</th><th class='num'>Avg</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>") if rows else ""
    names = {"cftc": "CFTC positions", "shortvol": "FINRA short volume", "ats": "FINRA ATS (dark-pool share)"}
    srcs = " · ".join(f"{names.get(k, k)} {esc(v.get('as_of', ''))}" + (' <span class="tag warn">old copy</span>' if v.get("stale") else "")
                      for k, v in src.items())
    bt = fl.get("backtest") or {}
    passing = "".join(f"<li>{esc(p['signal'])}, {esc(p['market'])}, {esc(p['horizon'])}: t {p['t']:+.2f}</li>" for p in bt.get("passing", []))
    bt_html = (f'<details><summary>What the backtest says these are worth ({bt.get("weak_or_strong", 0)} of {bt.get("tests", 0)} tests '
               f'weakly predictive, {bt.get("strong", 0)} strong)</summary><div class="body"><p>Tests with |t| ≥ 2 (Newey-West):</p>'
               f'<ul>{passing}</ul><p>Asset managers\' positioning is explained by the prior 4 weeks\' index return (t ≈ 10): it follows price. '
               f'With this many tests a few |t| &gt; 2 results are expected by chance. Source: <code>{esc(bt.get("source", ""))}</code>.</p></div></details>') if bt else ""
    return (f'<section class="band" style="padding-top:0"><div class="wrap">'
            f'<h2>Institutional positioning and dark-pool flow</h2>'
            f'<p class="sub">Who is long or short index futures, and how much off-exchange volume is short. Context, not a timing signal: '
            f'in the backtest none of these led the market reliably. Data: {srcs}.</p>'
            f'<div class="tiles">{"".join(tiles)}</div>'
            f'<div class="wall{" w3" if len(cards) == 3 else ""}" style="margin-top:16px">{"".join(cards)}</div>'
            f'<h3 style="margin-top:20px">Short ratio and dark-pool share by symbol</h3>'
            f'<p class="sub">Short ratio = short volume ÷ off-exchange volume (FINRA, high by construction because market makers short to fill buys). '
            f'Dark pool = ATS dollar volume ÷ all dollar volume in the latest published week; Avg = its average since 2023.</p>'
            f'{table}{bt_html}</div></section>')


# ---------------------------------------------------------------- lower sections
def sector_board(snap):
    t = snap["technicals"]
    names = snap["universe"]["sectors"]
    rows = [(s, SECTOR_EN.get(s, names[s]), t[s].get("ret_1m"), t[s].get("ret_1d"), t[s].get("dist_sma200")) for s in names if s in t]
    rows = [r for r in rows if r[2] is not None]
    if not rows:
        return '<p class="note">No sector data in this snapshot.</p>'
    rows.sort(key=lambda r: r[2], reverse=True)
    span = max(abs(r[2]) for r in rows) or 1
    out = ['<div class="row h"><span>Sector</span><span>1-month return</span><span class="num">1M</span>'
           '<span class="num">1D</span><span class="num b2">vs 200d</span></div>']
    for sym, name, r1m, r1d, d200 in rows:
        w = abs(r1m) / span * 50
        left = 50 if r1m >= 0 else 50 - w
        cls = "u" if r1m >= 0 else "d"
        out.append(f'<div class="row"><span><b>{esc(sym)}</b> {esc(name)}</span>'
                   f'<span class="track"><span class="mid"></span><span class="bar {cls}" style="left:{left:.2f}%;width:{w:.2f}%"></span></span>'
                   f'<span class="num {cls}2">{pct(r1m)}</span><span class="num {ud(r1d)}">{pct(r1d)}</span>'
                   f'<span class="num b2 {ud(d200)}">{pct(d200)}</span></div>')
    return '<div class="board">' + "".join(out) + "</div>"


def movers(snap):
    mv = ((snap.get("breadth") or {}).get("movers")) or {}
    if not mv:
        return '<p class="note">No S&amp;P 500 scan in this snapshot.</p>'

    def col(title, rows):
        r = "".join(f'<div class="mv"><b>{esc(x["ticker"])}</b><span title="{esc(x.get("name") or "")}">{esc(x.get("name") or "")}</span>'
                    f'<span class="num {ud(x.get("ret_1d"))}">{pct(x.get("ret_1d"))}</span></div>' for x in rows[:8])
        return f'<div><h3 style="margin-bottom:6px">{title}</h3>{r}</div>'
    return '<div class="mvcols">' + col("Top gainers", mv.get("gainers", [])) + col("Top losers", mv.get("losers", [])) + "</div>"


def stock_cards(snap, rep, sparks):
    t, f = snap["technicals"], snap.get("fundamentals") or {}
    names = list(dict.fromkeys(list(rep["stocks"]) + list((snap.get("universe") or {}).get("watchlist", []))))
    out = []
    for s in names:
        d, fu, r = t.get(s) or {}, f.get(s) or {}, rep["stocks"].get(s)
        if not d and not r:
            continue
        stance = r["stance"] if r else "Not covered in this report"
        c = d.get("close")
        tgt = fu.get("target_mean")
        kv = [("1 month", f'<span class="{ud(d.get("ret_1m"))}">{pct(d.get("ret_1m"))}</span>'),
              ("vs 200-day", f'<span class="{ud(d.get("dist_sma200"))}">{pct(d.get("dist_sma200"))}</span>'),
              ("ATR14 (% of price)", pct(d.get("atr14_pct"), 1, False)),
              ("Forward P/E", num(fu.get("pe_fwd"), 1))]
        if tgt and c:
            kv.append(("Analyst mean target", f"{tgt:,.2f} ({(tgt / c - 1) * 100:+.0f}%)"))
        if fu.get("next_earnings"):
            kv.append(("Next earnings", esc(str(fu["next_earnings"])[:10])))
        body = (f"<details><summary>Analysis and levels</summary>{md(r['body'])}</details>" if r and r["body"]
                else '<p class="note">The report has no section for this stock.</p>')
        out.append(
            f'<div class="card stk"><div class="hd"><div><h3>{esc(s)}</h3><span class="nm">{esc(fu.get("name") or "")}</span></div>'
            f'<div style="text-align:right"><span class="px">{num(c)}</span><br><span class="{ud(d.get("ret_1d"))}">{pct(d.get("ret_1d"), 2)}</span></div></div>'
            f'<div><span class="tag {stance_class(stance)}">{inline(stance)}</span></div>'
            + (f'<div class="spark" data-spark="{esc(s)}" role="img" aria-label="{esc(s)} six-month price"></div>' if s in sparks else "")
            + '<dl class="kv">' + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in kv) + "</dl>" + body + "</div>")
    return '<div class="stocks">' + "".join(out) + "</div>" if out else '<p class="note">No watchlist stocks in this run.</p>'


def en_reason(r: str) -> str:
    r = r.replace("核心原則，永遠載入", "core rule, always loaded").replace("草稿（status: draft），不使用", "draft, not used")
    return r.replace("未觸發：", "not triggered: ").replace("觸發：", "triggered: ").replace("（", " (").replace("）", ")")


def rule_files(sel):
    pills, rows = [], []
    for r in sel["decisions"]:
        state, cls = ("Used", "use") if r["use"] else (("Background only", "bg") if r["load"] else ("Not loaded", "off"))
        pills.append(f'<span class="pill {cls}" title="{esc(state)}: {esc(en_reason(r["reason"]))}">{esc(r["id"])}</span>')
        rows.append(f"<tr><td>{esc(r['tier'])}</td><td><code>{esc(r['id'])}</code></td><td>{esc(r['title'])}</td>"
                    f"<td>{state}</td><td>{esc(en_reason(r['reason']))}</td></tr>")
    probs = "".join(f'<li class="err">{esc(p)}</li>' for p in sel.get("problems", []))
    return ('<div class="pills">' + "".join(pills) + "</div>"
            '<details><summary>Why each file was or was not used</summary><div class="scroll"><table class="tbl"><thead><tr>'
            "<th>Tier</th><th>id</th><th>Title</th><th>Status</th><th>Reason</th></tr></thead><tbody>" + "".join(rows)
            + "</tbody></table></div></details>" + (f"<ul>{probs}</ul>" if probs else ""))


def analysis(rep):
    out = []
    for s in rep["sections"]:
        if s["kind"] == "stocks":
            body = md(rep["stocks_intro"] or "") + '<p class="note">Each stock\'s own analysis is in its card under "Watchlist".</p>'
        else:
            body = md(s["body"])
        out.append(f'<details{" open" if s["kind"] == "view" else ""}><summary>{inline(s["head"])}</summary>{body}</details>')
    return "".join(out)


# ---------------------------------------------------------------- page
def render(report_md: str, snap: dict, sel: dict, root: Path = ROOT) -> str:
    rep = parse_report(report_md)
    charts, sparks, cards = chart_data(snap, root)
    main_chart, wall, n_wall = chart_cards(cards)
    flow_html = flow_section(snap, charts)
    wall_cls = "wall w3" if n_wall % 3 == 0 else "wall"
    session = SESSION_EN.get(snap["session"], snap["session"])
    px_date = (snap["technicals"].get("SPY") or {}).get("date")
    asof = f"<span>Prices as of the {esc(px_date)} close</span>" if px_date else ""
    errs = snap.get("errors") or []
    err_html = (f'<details><summary>Data fetch problems ({len(errs)})</summary><ul>'
                + "".join(f'<li class="err">{esc(e)}</li>' for e in errs) + "</ul></details>") if errs else ""
    metrics = "".join(f"<tr><td><code>{esc(k)}</code></td><td class='num'>{esc(v)}</td></tr>" for k, v in sorted(snap["metrics"].items()))
    stance = (f'<p><span class="tag {stance_class(rep["stance"])}" style="font-size:14px">Stance</span> {inline(rep["stance"])}</p>'
              if rep["stance"] else '<p class="note">The report has no stance line.</p>')
    risks = ("<h3>Main risks</h3><ol>" + "".join(f"<li>{esc(r)}</li>" for r in rep["risks"][:4]) + "</ol>") if rep["risks"] else ""
    intro = ""
    if rep["stocks_intro"]:
        intro = f'<details open><summary>Sizing rules applied today (from the report)</summary><div class="body">{md(rep["stocks_intro"])}</div></details>'
    data = json.dumps({"charts": charts, "sparks": sparks}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"""<title>Trading Analyst</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>{CSS}</style>
<header class="band top"><div class="wrap">
<div class="meta"><span>Taipei {esc(snap['generated_at_taipei'])}</span><span>New York {esc(snap['generated_at_et'])}</span><span>{esc(session)}</span>{asof}
<button type="button" id="cite-toggle" aria-pressed="false">Hide citations</button></div>
<h1>{esc(rep['title'])}</h1>
<p class="finding">{chips(esc(rep['finding']))}</p>
<div class="figs">{figures(snap)}</div>
</div></header>
<section class="band" style="padding-bottom:0"><div class="wrap">
{verdict_tiles(snap)}
<div class="main">
{main_chart}
<div class="card call"><h3 style="margin-bottom:8px">Today's call</h3>{stance}{risks}{ladder(snap)}</div>
</div>
</div></section>
<section class="band"><div class="wrap">
<h2>Market charts</h2><p class="sub">Hover or tap a chart to read exact values. Source: Yahoo Finance and this project's research files.</p>
<div class="{wall_cls}">{wall}</div>
</div></section>
<section class="band" style="padding-top:0"><div class="wrap">
<h2>Rates, credit and economy</h2><p class="sub">Latest macro readings, each with its own data date and source; a stale tag means the live source failed and a saved copy was used.</p>
{macro_strip(snap)}
</div></section>
{flow_html}
<section class="band" style="padding-top:0"><div class="wrap two">
<div><h2>Sectors</h2><p class="sub">Sorted by 1-month return; bars are the last 21 trading days.</p>{sector_board(snap)}</div>
<div><h2>S&amp;P 500 movers</h2><p class="sub">Biggest one-day moves among members.</p>{movers(snap)}</div>
</div></section>
<section class="band" style="padding-top:0"><div class="wrap">
<h2>Watchlist</h2><p class="sub">Stance from the report; figures from the snapshot. The line is six months of closes, dashed is the 200-day average.</p>
{intro}
<div class="stocks-wrap" style="margin-top:12px">{stock_cards(snap, rep, sparks)}</div>
</div></section>
<main class="band" style="padding-top:0"><div class="wrap" id="analysis">
<div class="tools"><h2>Full analysis</h2><button type="button" id="expand-all">Expand all</button></div>
<p class="sub">The complete report. Chips are citations: <span class="c r">file#rule</span> is one of your md rules, <span class="c d">metric=value</span> is a number from this run's snapshot, both verified by <code>check_report.py</code>.</p>
<div class="body">{analysis(rep)}</div>
<h2 style="margin-top:28px">Rule files this run</h2>
{rule_files(sel)}
{err_html}
<details><summary>Data dictionary ({len(snap['metrics'])} metrics)</summary><div class="scroll"><table class="tbl"><tbody>{metrics}</tbody></table></div></details>
<p class="note">Research tool, not investment advice. Free data sources; may be delayed or wrong.</p>
</div></main>
<script type="application/json" id="page-data">{data}</script>
<script>{JS}</script>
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
