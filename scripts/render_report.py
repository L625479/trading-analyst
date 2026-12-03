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
   IDEA a trading terminal after hours: dark panels, hairline grids, monospaced figures, colour only where the data moves
   PICTURE one year of SPY against its 50- and 200-day lines, with the price ladder beside it
   COLOUR fixed dark: ink-black #0a0e13 ground, #10161d panels, grey-blue hairlines; muted cyan #2ba0b5 / violet #b183e8 / amber #c48a3c series (validated dark, all pairs); green #3fa37f up, red #d0605a down, always with a sign
   TYPE JetBrains Mono for figures, labels and headings; Inter for running text
   LAYOUT status bar, finding and ticker strip; verdict tiles; main chart + call/ladder; chart wall; sectors + movers; stock cards; folded analysis. Phone: one column in that order */
:root{color-scheme:dark;--bg:#0a0e13;--panel:#10161d;--panel2:#151c25;--rule:#1e2731;--grid:#18202a;--line:#2b3744;--ink:#d3dbe3;--mute:#7b8794;--dim:#56616d;--acc:#2ba0b5;--up:#3fa37f;--down:#d0605a;--warn:#c9a24a;--s1:#2ba0b5;--s2:#b183e8;--s3:#c48a3c;--chipr:#14232a;--chipd:#221f17;--bandA:#0f1f1c;--bandB:#211c12;--bandC:#241414;--mono:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,monospace}
*{box-sizing:border-box;min-width:0}
body{background:var(--bg);color:var(--ink);font:15px/1.55 Inter,system-ui,sans-serif;overflow-x:clip;margin:0;-webkit-font-smoothing:antialiased}
.band{padding-block:clamp(18px,2.4vw,30px);padding-left:max(4vw,16px,env(safe-area-inset-left,0px));padding-right:max(4vw,16px,env(safe-area-inset-right,0px))}
.wrap{max-width:1280px;margin:0 auto}
.top{background:var(--panel);border-bottom:1px solid var(--rule);margin-top:calc(-1*env(safe-area-inset-top,0px));padding-top:calc(env(safe-area-inset-top,0px) + 14px);box-shadow:inset 0 2px 0 var(--acc)}
.meta{display:flex;flex-wrap:wrap;gap:4px 18px;align-items:center;color:var(--mute);font:500 12px/1.6 var(--mono);text-transform:uppercase;letter-spacing:.04em;margin:0 0 18px;padding-bottom:10px;border-bottom:1px solid var(--rule)}
.meta .brand{color:var(--ink);font-weight:700;letter-spacing:.12em}
.meta .brand::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--acc);margin-right:8px;vertical-align:1px;box-shadow:0 0 6px var(--acc)}
.meta button{margin-left:auto;font:inherit;color:var(--mute);background:transparent;border:1px solid var(--line);border-radius:3px;padding:3px 10px;cursor:pointer}
.meta button:hover{color:var(--ink);border-color:var(--mute)}
h1{font:600 clamp(22px,2.8vw,32px)/1.2 Inter,system-ui,sans-serif;letter-spacing:-.015em;margin:0 0 10px;max-width:34em;color:#eef2f6}
.finding{font-size:15.5px;line-height:1.55;max-width:62em;margin:0;color:var(--mute)}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(8.5em,1fr));margin:20px 0 4px;border:1px solid var(--rule);border-radius:4px;background:var(--bg)}
.fig1{padding:9px 12px 8px;border-right:1px solid var(--rule);border-bottom:1px solid var(--rule);margin:0 -1px -1px 0}
.fig1 b{display:block;font:600 clamp(17px,1.8vw,21px)/1.25 var(--mono);white-space:nowrap;font-variant-numeric:tabular-nums;color:#eef2f6}
.fig1 span{font:500 11px/1.4 var(--mono);color:var(--mute);text-transform:uppercase;letter-spacing:.05em}
.fig1 i{font:13px var(--mono);font-style:normal;white-space:nowrap}
.fig1 .u{color:var(--up)}.fig1 .d{color:var(--down)}
h2{font:600 13px/1.3 var(--mono);text-transform:uppercase;letter-spacing:.1em;margin:0 0 4px;color:var(--ink)}
h2::before{content:"";display:inline-block;width:8px;height:8px;background:var(--acc);margin-right:10px;vertical-align:1px}
h3{font:600 12.5px/1.3 var(--mono);text-transform:uppercase;letter-spacing:.08em;margin:0;color:var(--ink)}
.sub{color:var(--dim);font-size:13px;margin:0 0 14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,10.5em),1fr));gap:10px}
.tile{background:var(--panel);border:1px solid var(--rule);border-radius:4px;padding:12px 14px;display:flex;flex-direction:column;gap:5px}
.tile .k{font:500 11px/1.4 var(--mono);color:var(--mute);text-transform:uppercase;letter-spacing:.07em}
.tile .v{font:600 clamp(24px,2.5vw,30px)/1.05 var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap;color:#eef2f6;letter-spacing:-.02em}
.tile .s{font-size:13px}
.tile .n{font-size:12px;color:var(--dim);margin-top:auto;font-family:var(--mono)}
.tag{display:inline-block;font:600 11px/1.6 var(--mono);text-transform:uppercase;letter-spacing:.05em;padding:0 7px;border-radius:2px;background:var(--panel2);color:var(--mute);border:1px solid var(--line);white-space:nowrap}
.tag.up{background:color-mix(in srgb,var(--up) 12%,transparent);border-color:color-mix(in srgb,var(--up) 40%,transparent);color:var(--up)}
.tag.down{background:color-mix(in srgb,var(--down) 12%,transparent);border-color:color-mix(in srgb,var(--down) 40%,transparent);color:var(--down)}
.tag.warn{background:color-mix(in srgb,var(--warn) 12%,transparent);border-color:color-mix(in srgb,var(--warn) 40%,transparent);color:var(--warn)}
.gauge{position:relative;height:6px;border-radius:1px;background:var(--rule);margin:6px 0 2px;overflow:hidden}
.gauge i{position:absolute;left:0;top:0;bottom:0;background:var(--s1)}
.dots{display:flex;gap:3px;margin:6px 0 2px}
.dots i{width:16px;height:6px;border-radius:1px;background:var(--rule)}
.dots i.on{background:var(--warn)}
.u2{color:var(--up)}.d2{color:var(--down)}
.main{display:grid;grid-template-columns:minmax(0,1fr);gap:10px;margin-top:10px}
@media(min-width:960px){.main{grid-template-columns:minmax(0,1.75fr) minmax(0,1fr)}}
.card{border:1px solid var(--rule);border-radius:4px;padding:14px;background:var(--panel)}
.card.grow{display:flex;flex-direction:column}
.card.grow .fig{flex:1 1 auto;min-height:300px}
.card>h3:first-child{padding-bottom:8px;margin-bottom:10px!important;border-bottom:1px solid var(--rule)}
.fig{position:relative;height:300px;touch-action:pan-y}
.fig.sm{height:190px}
.fig>svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
svg text{font:11.5px var(--mono);fill:var(--mute);paint-order:stroke;stroke:var(--panel);stroke-width:3px}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font:12px var(--mono);color:var(--mute);margin:0 0 6px}
.legend i{display:inline-block;width:14px;height:2px;vertical-align:4px;margin-right:6px}
.tip{position:absolute;pointer-events:none;background:#0c1117;border:1px solid var(--line);border-radius:3px;padding:6px 9px;font:12px/1.45 var(--mono);box-shadow:0 4px 14px rgba(0,0,0,.5);white-space:nowrap;z-index:2;font-variant-numeric:tabular-nums}
.tip b{font-weight:600;color:#eef2f6}
.call p{margin:0 0 10px}
.call ol{margin:6px 0 0;padding-left:20px;font-size:14px}
.call li{margin:0 0 4px}
.call li::marker{color:var(--dim);font-family:var(--mono)}
.call h3{margin-top:4px}
.ladder{margin-top:14px;font:13px var(--mono);font-variant-numeric:tabular-nums}
.lad{display:grid;grid-template-columns:minmax(0,1fr) auto 4.6em;gap:10px;padding:4px 8px;border-bottom:1px solid var(--grid);align-items:center}
.lad>span:first-child{font-family:Inter,system-ui,sans-serif;font-size:13px;color:var(--mute)}
.lad.px{background:color-mix(in srgb,var(--acc) 14%,transparent);box-shadow:inset 2px 0 0 var(--acc);color:#eef2f6;font-weight:600}
.lad.px>span:first-child{color:#eef2f6}
.lad .p{text-align:right;white-space:nowrap}
.lad .q{text-align:right;color:var(--dim);white-space:nowrap}
.lad.px .q{color:var(--acc)}
.wall{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}
@media(min-width:700px){.wall{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(min-width:1100px){.wall.w3{grid-template-columns:repeat(3,minmax(0,1fr))}}
.cap{font-size:12.5px;color:var(--dim);margin:8px 0 0}
.board{display:grid;gap:0}
.row{display:grid;grid-template-columns:minmax(7.5em,10em) minmax(0,1fr) 4.4em 4.4em 4.6em;align-items:center;gap:10px;font-size:13.5px;padding:4px 0;border-bottom:1px solid var(--grid)}
.row.h{color:var(--dim);font:500 11px var(--mono);text-transform:uppercase;letter-spacing:.06em;border-bottom:1px solid var(--line)}
.track{position:relative;height:12px}
.track .mid{position:absolute;left:50%;top:-3px;bottom:-3px;border-left:1px solid var(--line)}
.bar{position:absolute;top:2px;height:8px;border-radius:1px;opacity:.85}
.bar.u{background:var(--up)}.bar.d{background:var(--down)}
.num{text-align:right;font-family:var(--mono);font-size:.94em;font-variant-numeric:tabular-nums;white-space:nowrap}
.two{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}
.two>div{border:1px solid var(--rule);border-radius:4px;background:var(--panel);padding:14px}
@media(min-width:960px){.two{grid-template-columns:minmax(0,1.6fr) minmax(0,1fr)}}
.mv{display:grid;grid-template-columns:3.6em minmax(0,1fr) 4.4em;gap:8px;font-size:13.5px;padding:4px 0;border-bottom:1px solid var(--grid);align-items:center}
.mv span:first-child{font:600 12.5px var(--mono)}
.mv span:nth-child(2){overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--mute)}
.mvcols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,15em),1fr));gap:18px}
.stocks{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:10px}
.stk{display:flex;flex-direction:column;gap:8px}
.stk .hd{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap}
.stk .hd h3{font-size:15px;letter-spacing:.06em}
.stk .nm{color:var(--dim);font-size:12.5px}
.stk .px{font:600 20px/1.1 var(--mono);font-variant-numeric:tabular-nums;color:#eef2f6}
.spark{position:relative;height:64px;border-bottom:1px solid var(--grid)}
.spark>svg{position:absolute;inset:0;width:100%;height:100%}
.kv{display:grid;grid-template-columns:1fr auto;gap:2px 12px;font-size:13px;margin:0}
.kv dt{color:var(--mute)}
.kv dd{margin:0;text-align:right;font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums;white-space:nowrap}
details{border-top:1px solid var(--rule)}
details>summary{cursor:pointer;font-weight:600;font-size:14px;padding:10px 0;list-style-position:inside;color:var(--ink)}
details>summary::marker{color:var(--acc)}
details[open]>summary{margin-bottom:4px}
.stk details{font-size:14px}
.body{max-width:880px;color:#c2cbd4}
.body p,.body li{max-width:78ch}
.body h3{margin-top:14px}
.body strong{color:#eef2f6}
.body table,.tbl{border-collapse:collapse;font-size:13px;width:100%}
.body th,.body td,.tbl th,.tbl td{border-bottom:1px solid var(--grid);padding:5px 8px;text-align:left;vertical-align:top}
.body th,.tbl th{border-bottom:1px solid var(--line);font:500 11px var(--mono);text-transform:uppercase;letter-spacing:.06em;color:var(--mute)}
.scroll{overflow-x:auto}
blockquote{margin:14px 0;padding:10px 14px;background:var(--panel);border-left:2px solid var(--acc)}
.c{display:inline;font:11.5px/1.4 var(--mono);padding:1px 5px;border-radius:2px;margin:0 2px;overflow-wrap:anywhere;box-decoration-break:clone;-webkit-box-decoration-break:clone;vertical-align:1px;font-variant-numeric:tabular-nums;background:var(--chipr);color:#8fc3cf}
.c.d{background:var(--chipd);color:#cdb07a}
.top .c{cursor:pointer;font-size:0;padding:0 6px;line-height:1}
.top .c::before{content:attr(data-k);font-size:10px;font-weight:600;vertical-align:2px;text-transform:uppercase}
.top .c.open{font-size:11.5px;padding:1px 5px}
.top .c.open::before{content:none}
body.nocite .c{display:none}
.pills{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}
.pill{font:12px var(--mono);padding:3px 9px;border-radius:2px;border:1px solid var(--line);color:var(--ink)}
.pill.use{background:var(--chipr);border-color:color-mix(in srgb,var(--acc) 40%,transparent);color:#8fc3cf}
.pill.bg{background:var(--chipd);border-color:transparent;color:#cdb07a}
.pill.off{color:var(--dim)}
.note{color:var(--dim);font-size:13px}
code{font:12.5px var(--mono);overflow-wrap:anywhere;color:#9fb3c2}
.err{color:var(--down)}
.tools{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.tools button{font:12px var(--mono);text-transform:uppercase;letter-spacing:.05em;color:var(--mute);background:transparent;border:1px solid var(--line);border-radius:3px;padding:3px 10px;cursor:pointer}
.tools button:hover{color:var(--ink);border-color:var(--mute)}
.macs{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13em),1fr));gap:0;border:1px solid var(--rule);border-radius:4px;background:var(--panel);overflow:hidden}
.mac{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:0 10px;padding:9px 12px;border-right:1px solid var(--rule);border-bottom:1px solid var(--rule);margin:0 -1px -1px 0;font-size:13px}
.mac .k{color:var(--mute)}
.mac b{font:600 17px/1.2 var(--mono);text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;color:#eef2f6}
.mac .s{grid-column:2;text-align:right;color:var(--dim);font:12px var(--mono);white-space:nowrap}
.mac .n{grid-column:1;grid-row:2;font-size:12px;color:var(--dim)}
.mac .tag{font-size:10px;padding:0 5px}
.empty{display:flex;align-items:center;justify-content:center;height:100%;color:var(--dim);font:13px var(--mono);text-align:center;padding:0 16px}
::selection{background:color-mix(in srgb,var(--acc) 35%,transparent)}
@media(max-width:600px){.row{grid-template-columns:minmax(6.5em,8em) minmax(0,1fr) 4.2em 4.4em;font-size:12.5px}.row .b2{display:none}table{font-size:12.5px}th,td{padding:5px 4px}.fig{height:240px}.two>div{padding:12px}}
"""

# Click-to-history styles, kept apart from the page theme above and written only against its shared tokens
# (--bg --panel --ink --mute --rule --s1..s3 --up --down --warn), with fallbacks for tokens a theme may not
# define (--head, --acc, --mono, --rec), so a restyle of CSS does not need to touch this block.
HIST_CSS = """
:where(button.tile,button.mac,button.fig1){appearance:none;font:inherit;color:inherit;background:none;border:0;margin:0;padding:0;border-radius:0;text-align:left;cursor:pointer;width:100%;-webkit-tap-highlight-color:transparent}
button.tile:hover{border-color:var(--mute)}
button.mac:hover,button.fig1:hover{background:color-mix(in srgb,var(--ink) 6%,transparent)}
button.tile:focus-visible,button.mac:focus-visible,button.fig1:focus-visible{outline:2px solid var(--s2);outline-offset:2px}
.hico{display:inline-block;width:15px;height:11px;vertical-align:-1px;margin-left:6px;opacity:.6}
button:hover .hico,button:focus-visible .hico{opacity:1}
button.mac{position:relative}
button.mac .hico{position:absolute;right:12px;bottom:11px;margin:0}
.gauge{display:block}
#hist{width:min(980px,calc(100vw - 16px));max-width:none;max-height:calc(100dvh - 16px);padding:0;border:1px solid var(--rule);border-radius:10px;background:var(--panel);color:var(--ink);box-shadow:0 12px 40px rgba(0,0,0,.35)}
#hist::backdrop{background:rgba(5,10,12,.6)}
#hist .in{padding:18px 20px 14px;display:flex;flex-direction:column;gap:10px}
#hist .hd{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
#hist .x{font:inherit;font-size:22px;line-height:1;color:var(--ink);background:var(--panel);border:1px solid var(--rule);border-radius:6px;width:36px;height:36px;cursor:pointer;flex:none}
#hist .now{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px;font-size:14px;color:var(--mute);margin-top:6px}
#hist .now b{font-weight:700;font-size:clamp(24px,3vw,30px);line-height:1.1;font-family:var(--mono,'Inter Tight',Inter,sans-serif);color:var(--ink);font-variant-numeric:tabular-nums}
#hist .bar2{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px 16px}
.seg{display:inline-flex;border:1px solid var(--rule);border-radius:6px;overflow:hidden}
.seg button{font:inherit;font-size:14px;font-family:var(--mono,inherit);color:var(--ink);background:var(--bg);border:0;border-left:1px solid var(--rule);padding:6px 12px;cursor:pointer;min-width:44px}
.seg button:first-child{border-left:0}
.seg button[aria-pressed=true]{background:var(--head,var(--acc,#00463c));color:#fff;font-weight:600}
.seg button:disabled{color:var(--mute);opacity:.45;cursor:default}
.seg button:focus-visible{outline:2px solid var(--s2);outline-offset:-2px}
#hist .read{font-size:14px;font-variant-numeric:tabular-nums;min-height:1.5em}
#hist .read b{font-weight:600}
#hist .read .nw{white-space:nowrap}
#hist .hfig{height:min(420px,52dvh);outline:none}
#hist .hfig rect.rec{fill:var(--rec,color-mix(in srgb,var(--mute) 16%,transparent))}
#hist .hfig:focus-visible{outline:2px solid var(--s2);outline-offset:4px;border-radius:4px}
#hist .cap{margin:0}
#hist svg text{stroke:var(--panel)}
#hist #hist-title{font-size:16px}
@media(max-width:600px){#hist .in{padding:14px 14px 12px}#hist .hfig{height:min(300px,46dvh)}.seg button{padding:6px 8px;min-width:40px}}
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
    c.s.forEach((s, k) => { g += `<circle class="dot${k}" r="4" fill="var(--${s.col})" stroke="var(--panel)" stroke-width="2" visibility="hidden"/>`; });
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
// ---- click a tile -> its history chart (data in #hist-data, drawn on demand)
const dlg = document.getElementById('hist');
if (dlg) {
  const $ = id => document.getElementById(id);
  let HD = null, cur = null, ro = null, opener = null, pick = '5Y';
  const RANGES = [['1Y', 1], ['3Y', 3], ['5Y', 5], ['10Y', 10], ['Max', 0]];
  const dstr = d => new Date(d * 864e5).toISOString().slice(0, 10);
  const dnum = s => Math.round(Date.parse(s + 'T00:00:00Z') / 864e5);
  const unpack = e => {
    const n = e.v.length, t = new Array(n), v = new Array(n), k = 10 ** e.nd;
    let d = e.t0;
    let x = 0;
    for (let i = 0; i < n; i++) { if (i) d += e.dt[i - 1]; x += e.v[i]; t[i] = d; v[i] = x / k; }
    return { t, v };
  };
  const HF = Object.assign({}, FMT, { pp: x => x.toFixed(2), num: x => Math.abs(x) >= 1000 ? x.toLocaleString('en-US', { maximumFractionDigits: 0 }) : x.toFixed(2) });
  const fmtv = (f, x) => (HF[f] || HF.num)(x);
  const axisF = (f, step) => {
    if (f === 'yld') return x => x.toFixed(step < 0.1 ? 2 : step < 1 ? 1 : 0) + '%';
    if (f === 'pct0' || f === 'pct1') return x => (x * 100).toFixed(step < 0.01 ? 1 : 0) + '%';
    if (f === 'int') return x => Math.abs(x) >= 1e6 ? (x / 1e6).toFixed(step < 1e5 ? 2 : 1) + 'M' : Math.abs(x) >= 1e3 ? (x / 1e3).toFixed(0) + 'k' : x.toFixed(0);
    if (f === 'z' || f === 'pp') return x => x.toFixed(step < 0.1 ? 2 : 1);
    return x => step >= 1 ? Math.round(x).toLocaleString('en-US') : x.toFixed(step < 0.1 ? 2 : 1);
  };
  const chgText = (e, a, b) => {
    const d = b - a;
    if (e.chg === 'bp') return (d >= 0 ? '+' : '') + Math.round(d * 100) + ' bp';
    if (e.chg === 'pp') return (d >= 0 ? '+' : '') + (d * 100).toFixed(1) + ' pp';
    if (e.chg === 'pct') return a ? (d >= 0 ? '+' : '') + ((b / a - 1) * 100).toFixed(1) + '%' : '';
    return (d >= 0 ? '+' : '') + (Math.abs(d) >= 100 ? Math.round(d).toLocaleString('en-US') : d.toFixed(e.fmt === 'z' || e.fmt === 'pp' || e.fmt === 'num' ? 2 : 1)) + (e.fmt === 'yld' ? ' pt' : '');
  };
  const near = (t, x) => {
    let lo = 0, hi = t.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (t[m] <= x) lo = m; else hi = m; }
    return Math.abs(t[hi] - x) < Math.abs(t[lo] - x) ? hi : lo;
  };

  function tchart(box, c, onRead) {
    const main = c.s[0], n = main.t.length;
    const tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true;
    let G = null, at = -1;
    const draw = () => {
      const W = box.clientWidth, H = box.clientHeight;
      if (!W || !H || !n) return;
      let lo = Infinity, hi = -Infinity;
      c.s.forEach(s => s.v.forEach(v => { if (v < lo) lo = v; if (v > hi) hi = v; }));
      (c.refs || []).forEach(([y]) => { if (y >= lo - (hi - lo) * 0.25 && y <= hi + (hi - lo) * 0.25) { lo = Math.min(lo, y); hi = Math.max(hi, y); } });
      if (c.fmt === 'pct0' && lo >= 0 && hi <= 1) { lo = Math.min(lo, 0); }
      if (hi === lo) { hi += Math.abs(hi) * 0.05 || 1; lo -= Math.abs(lo) * 0.05 || 1; }
      const step = niceStep(hi - lo, H < 260 ? 4 : 6);
      lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
      const fa = axisF(c.fmt, step);
      let tw = 0; for (let v = lo; v <= hi + step / 2; v += step) tw = Math.max(tw, fa(v).length);
      const refW = (c.refs || []).reduce((w, [y, lab]) => y >= lo && y <= hi ? Math.max(w, String(lab).length * 7 + 10) : w, 0);
      const L = tw * 7.4 + 10, R = Math.max(12, Math.min(refW, W * 0.22)), T = 10, B = 24, pw = W - L - R, ph = H - T - B;
      const ta = c.ta, tb = c.tb, X = t => L + (tb === ta ? pw / 2 : (t - ta) / (tb - ta) * pw), Y = v => T + (hi - v) / (hi - lo) * ph;
      let g = '';
      (c.bands || []).forEach(([a, b]) => {
        if (b < ta || a > tb) return;
        const x1 = X(Math.max(a, ta)), x2 = X(Math.min(b, tb));
        g += `<rect class="rec" x="${x1}" y="${T}" width="${Math.max(2, x2 - x1)}" height="${ph}"/>`;
      });
      for (let v = lo; v <= hi + step / 2; v += step) {
        g += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--rule)"/>`;
        g += `<text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${esc(fa(v))}</text>`;
      }
      const span = tb - ta, y0 = +dstr(ta).slice(0, 4), y1 = +dstr(tb).slice(0, 4);
      let lastX = -1e9;
      const tick = (t, label) => {
        const x = X(t);
        if (x < L + 4 || x > W - R - 14 || x - lastX < 46) return;
        lastX = x;
        g += `<line x1="${x}" x2="${x}" y1="${T + ph}" y2="${T + ph + 4}" stroke="var(--mute)"/><text x="${x}" y="${H - 6}" text-anchor="middle">${esc(label)}</text>`;
      };
      if (span <= 500) {
        const every = W < 520 ? (span > 250 ? 3 : 2) : (span > 250 ? 2 : 1);
        for (let y = y0; y <= y1; y++) for (let m = 0; m < 12; m++) {
          const t = Math.round(Date.UTC(y, m, 1) / 864e5);
          if (t < ta || t > tb || m % every) continue;
          tick(t, MON[m] + (m === 0 ? ' ' + String(y).slice(2) : ''));
        }
      } else {
        const yrs = span / 365.25, every = yrs <= 6.5 ? (W < 520 && yrs > 3.5 ? 2 : 1) : yrs <= 11 ? 2 : (W < 520 ? 10 : 5);
        for (let y = y0; y <= y1; y++) if (y % every === 0) tick(Math.round(Date.UTC(y, 0, 1) / 864e5), String(y));
      }
      (c.refs || []).forEach(([y, label]) => {
        if (y < lo || y > hi) return;
        g += `<line x1="${L}" x2="${W - R}" y1="${Y(y)}" y2="${Y(y)}" stroke="var(--mute)" stroke-dasharray="4 4"/>`;
        g += `<text x="${W - R + 5}" y="${Y(y) + 4}">${esc(label)}</text>`;
      });
      c.s.slice().reverse().forEach(s => {
        let p = '';
        s.t.forEach((t, i) => { const x = X(t), y = Y(s.v[i]); p += i ? (c.step ? `H${x}V${y}` : `L${x},${y}`) : `M${x},${y}`; });
        if (p) g += `<path d="${p}" fill="none" stroke="var(--${s.col})" stroke-width="${s.w || 2}" stroke-linejoin="round"/>`;
      });
      g += `<line class="xh" x1="0" x2="0" y1="${T}" y2="${T + ph}" stroke="var(--mute)" visibility="hidden"/>`;
      c.s.forEach((s, k) => { g += `<circle class="dot${k}" r="4" fill="var(--${s.col})" stroke="var(--bg)" stroke-width="2" visibility="hidden"/>`; });
      const svg = box.querySelector('svg') || box.appendChild(document.createElementNS(NS, 'svg'));
      svg.innerHTML = g;
      if (!tip.isConnected) box.appendChild(tip);
      G = { X, Y, L, pw, W, T, ta, tb, svg };
      if (at >= 0) show(at, false);
    };
    const hide = () => {
      at = -1; tip.hidden = true;
      if (G) G.svg.querySelectorAll('.xh,circle').forEach(e => e.setAttribute('visibility', 'hidden'));
      onRead(-1);
    };
    const show = (i, report = true) => {
      if (!G) return;
      at = i;
      const t = main.t[i], x = G.X(t), xh = G.svg.querySelector('.xh');
      xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible');
      let rows = `<b>${dstr(t)}</b>`;
      c.s.forEach((s, k) => {
        const dot = G.svg.querySelector('.dot' + k), j = s.t.length ? near(s.t, t) : -1;
        if (j < 0 || Math.abs(s.t[j] - t) > 10) { dot.setAttribute('visibility', 'hidden'); return; }
        dot.setAttribute('cx', G.X(s.t[j])); dot.setAttribute('cy', G.Y(s.v[j])); dot.setAttribute('visibility', 'visible');
        rows += `<br><span style="color:var(--${s.col})">●</span> ${esc(s.name)} ${esc(fmtv(c.fmt, s.v[j]))}`;
      });
      tip.innerHTML = rows; tip.hidden = false;
      const tw2 = tip.offsetWidth;
      tip.style.left = Math.min(Math.max(0, x + 12 + tw2 > G.W ? x - tw2 - 12 : x + 12), Math.max(0, G.W - tw2)) + 'px';
      tip.style.top = G.T + 'px';
      if (report) onRead(i);
    };
    box.onpointermove = ev => {
      if (!G) return;
      const r = box.getBoundingClientRect(), t = G.ta + (ev.clientX - r.left - G.L) / G.pw * (G.tb - G.ta);
      show(near(main.t, t));
    };
    box.onpointerleave = hide;
    box.onblur = hide;
    box.onkeydown = ev => {
      const k = ev.key, big = Math.max(1, Math.round(n / 20));
      let i = at < 0 ? n - 1 : at;
      if (k === 'ArrowLeft') i -= ev.shiftKey ? big : 1;
      else if (k === 'ArrowRight') i += ev.shiftKey ? big : 1;
      else if (k === 'PageUp') i -= big;
      else if (k === 'PageDown') i += big;
      else if (k === 'Home') i = 0;
      else if (k === 'End') i = n - 1;
      else return;
      ev.preventDefault();
      show(Math.max(0, Math.min(n - 1, i)));
    };
    ro = new ResizeObserver(draw); ro.observe(box);
  }

  function paint() {
    if (!cur) return;
    const e = cur.e, all = cur.main;
    const lastT = all.t[all.t.length - 1], firstT = all.t[0];
    const yrs = (RANGES.find(r => r[0] === pick) || ['Max', 0])[1];
    const from = yrs ? lastT - Math.round(yrs * 365.25) : firstT;
    const cut = d => { let i = 0; while (i < d.t.length && d.t[i] < from) i++; return { t: d.t.slice(i), v: d.v.slice(i) }; };
    const m = cut(all);
    document.querySelectorAll('#hist .seg button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.r === pick)));
    const cols = ['s1', 's3', 's2'];
    const s = [{ name: e.label.split(' (')[0], col: 's1', w: 2.25, ...m }];
    cur.over.forEach((o, k) => { const d = cut(o); if (d.t.length) s.push({ name: o.name, col: cols[k + 1] || 's2', ...d }); });
    const leg = $('hist-leg');
    leg.innerHTML = s.length > 1 ? s.map(x => `<span><i style="background:var(--${x.col})"></i>${esc(x.name)}</span>`).join('') : '';
    leg.hidden = s.length < 2;
    let lo = Infinity, hi = -Infinity, loT = 0, hiT = 0;
    m.v.forEach((v, i) => { if (v < lo) { lo = v; loT = m.t[i]; } if (v > hi) { hi = v; hiT = m.t[i]; } });
    const a = m.v[0], b = m.v[m.v.length - 1];
    const label = yrs ? `Over ${yrs} year${yrs > 1 ? 's' : ''}` : `Since ${dstr(m.t[0]).slice(0, 4)}`;
    const nw = x => `<span class="nw">${x}</span>`;
    const base = `${label}: <b>${esc(chgText(e, a, b))}</b> (from ${esc(fmtv(e.fmt, a))} on ${nw(dstr(m.t[0]))}) · ${nw('high ' + esc(fmtv(e.fmt, hi)) + ' (' + dstr(hiT).slice(0, 7) + ')')} · ${nw('low ' + esc(fmtv(e.fmt, lo)) + ' (' + dstr(loT).slice(0, 7) + ')')}`;
    const read = $('hist-read');
    read.innerHTML = base;
    const box = $('hist-fig');
    if (ro) ro.disconnect();
    box.innerHTML = '';
    box.setAttribute('aria-label', `${e.label}, ${label.toLowerCase()}, from ${fmtv(e.fmt, a)} to ${fmtv(e.fmt, b)}. Use the left and right arrow keys to read values.`);
    const bands = (HD.recessions || []).map(([x, y]) => [dnum(x), dnum(y)]);
    tchart(box, { s, fmt: e.fmt, refs: e.refs, step: e.step, bands, ta: m.t[0], tb: lastT }, i => {
      read.innerHTML = i < 0 ? base : `<b>${dstr(m.t[i])}</b>: ${esc(fmtv(e.fmt, m.v[i]))} · ${esc(chgText(e, a, m.v[i]))} vs ${dstr(m.t[0])}`;
    });
  }

  function open(btn) {
    try { HD = HD || JSON.parse($('hist-data').textContent); } catch (err) { return; }
    const e = HD.series[btn.dataset.hist];
    if (!e) return;
    opener = btn;
    cur = { e, main: unpack(e), over: ((HD.overlay || {})[btn.dataset.hist] || []).filter(([k]) => HD.series[k]).map(([k, name]) => ({ name, ...unpack(HD.series[k]) })) };
    $('hist-title').textContent = btn.dataset.label || e.label;
    const ds = btn.dataset;
    $('hist-now').innerHTML = (ds.now ? `<b>${esc(ds.now)}</b>` : '')
      + (ds.asof ? `<span>as of ${esc(ds.asof)}</span>` : '')
      + (ds.src ? `<span class="tag">${esc(ds.src)}</span>` : '')
      + (ds.stale ? '<span class="tag warn">old copy</span>' : '');
    const span = cur.main.t[cur.main.t.length - 1] - cur.main.t[0];
    document.querySelectorAll('#hist .seg button').forEach(b => {
      const y = +b.dataset.y;
      b.disabled = y > 0 && y * 365.25 > span + 45;
    });
    if (RANGES.some(([r, y]) => r === pick && y > 0 && y * 365.25 > span + 45)) pick = 'Max';
    const pts = cur.main.t.length;
    $('hist-cap').innerHTML = `Source: ${esc(e.src)}${e.stale ? ' <span class="tag warn">history from saved copy</span>' : ''} · history ${esc(e.first)} to ${esc(e.last)}, ${pts} points`
      + ' (every observation for the latest year; one point a week to five years back and one a month before that, each the period\'s biggest move so spikes stay visible)'
      + (HD.recessions && HD.recessions.length ? ' · shaded: US recessions (NBER, FRED USREC)' : '')
      + (e.note ? `<br>${esc(e.note)}` : '');
    if (!dlg.open) dlg.showModal();
    paint();
  }

  document.querySelectorAll('[data-hist]').forEach(b => { b.onclick = () => open(b); });
  document.querySelectorAll('#hist .seg button').forEach(b => { b.onclick = () => { pick = b.dataset.r; paint(); }; });
  $('hist-x').onclick = () => dlg.close();
  dlg.addEventListener('click', ev => { if (ev.target === dlg) dlg.close(); });
  dlg.addEventListener('close', () => { if (ro) ro.disconnect(); ro = null; cur = null; if (opener) opener.focus(); });
}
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
def figures(snap, hist=None):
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
        a = hist_attrs(hist, key, fmt.format(d["close"]), str(d.get("date") or "")[:10], "Yahoo Finance", label=label)
        out.append(clickable("fig1", f'<span>{label}{HICO if a else ""}</span><b>{fmt.format(d["close"])}</b>{ch}', a))
    if m.get("breadth.pct_above_200d") is not None:
        v = pct(m["breadth.pct_above_200d"], 0, False)
        a = hist_attrs(hist, "breadth", v, str((t.get("SPY") or {}).get("date") or "")[:10], "S&P 500 members (Yahoo)")
        out.append(clickable("fig1", f'<span>S&amp;P 500 above 200-day{HICO if a else ""}</span><b>{v}</b>'
                             f'<i>50-day {pct(m.get("breadth.pct_above_50d"), 0, False)}</i>', a))
    return "".join(out)


HICO = ('<svg class="hico" viewBox="0 0 15 11" aria-hidden="true"><path d="M1 10 5 5.5 8 7.5 14 1" fill="none" '
        'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def hist_attrs(hist, key, now="", asof="", src="", stale=False, label=""):
    """Attributes that make a tile open its history chart; "" when there is no history for `key`."""
    if not hist or key not in (hist.get("series") or {}):
        return ""
    a = f' data-hist="{esc(key)}" data-now="{esc(now)}" data-asof="{esc(asof)}" data-src="{esc(src)}"'
    if label:
        a += f' data-label="{esc(label)}"'
    return a + (' data-stale="1"' if stale else "") + ' aria-haspopup="dialog" title="Show history"'


def clickable(cls, inner, attrs):
    """A <button> when the tile has a history chart, otherwise a plain <div>."""
    if attrs:
        return f'<button type="button" class="{cls}"{attrs}>{inner}</button>'
    return f'<div class="{cls}">{inner}</div>'


def tile(k, v, s="", n="", extra="", attrs=""):
    inner = (f'<span class="k">{k}{HICO if attrs else ""}</span><span class="v">{v}</span>{extra}'
             f'<span class="s">{s}</span><span class="n">{n}</span>')
    return clickable("tile", inner, attrs)


def verdict_tiles(snap, hist=None):
    m, reg = snap["metrics"], snap.get("regime") or {}
    px_date = str((snap["technicals"].get("SPY") or {}).get("date") or "")[:10]
    tiles = []
    exp = m.get("regime.exposure")
    if exp is not None:
        phase = reg.get("phase") or PHASE_BY_CODE.get(m.get("regime.phase_code"), "")
        mon = m.get("regime.monthly_exposure")
        tiles.append(tile("Total stock exposure cap", pct(exp, 0, False),
                          f'<span class="tag {"up" if exp >= 1 else "warn" if exp > 0 else "down"}">{esc(PHASE_EN.get(phase, phase.title()))}</span>',
                          "core-exposure" + (f" · month-end rule reads {pct(mon, 0, False)}" if mon is not None and mon != exp else ""),
                          f'<span class="gauge"><i style="width:{max(0, min(1, exp)) * 100:.0f}%"></i></span>',
                          hist_attrs(hist, "exposure", pct(exp, 0, False), reg.get("as_of_price") or px_date, "core-exposure (today)")))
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
                          f'<span class="tag {cls}">{label}</span>', f"200-day {num(m.get('regime.gspc_sma200') if g is not None else m.get('SPY.sma200'))}",
                          attrs=hist_attrs(hist, "trend", pct(d200, 2), reg.get("as_of_price") or px_date,
                                           "regime.py" if g is not None else "Yahoo SPY")))
    z = m.get("regime.afv_z")
    if z is not None:
        band = "Very expensive" if m.get("regime.val_very_hi") else "Expensive" if m.get("regime.val_hi") else "Not expensive"
        cls = "down" if m.get("regime.val_very_hi") else "warn" if m.get("regime.val_hi") else "up"
        cape = m.get("regime.cape")
        tiles.append(tile("Valuation (AFV z-score)", f"{z:+.2f}", f'<span class="tag {cls}">{band}</span>',
                          "Lower = more expensive" + (f" · CAPE {cape:.1f}" if cape else ""),
                          attrs=hist_attrs(hist, "AFV", f"{z:+.2f}", str(reg.get("afv_month") or reg.get("as_of_price") or "")[:10],
                                           "AFV model")))
    else:
        tiles.append(tile("Valuation (AFV z-score)", "–", "Valuation model not in this run", "Needs the valuation research (AFV)"))
    keys = [k for k in PRESSURE_EN if f"regime.p_{k}" in m]
    if keys:
        lit = [k for k in keys if m.get(f"regime.p_{k}")]
        dots = '<span class="dots">' + "".join(f'<i class="{"on" if k in lit else ""}" title="{esc(PRESSURE_EN[k])}"></i>' for k in keys) + "</span>"
        tiles.append(tile("Crash-precursor pressure", f"{len(lit)} of {len(keys)}", "; ".join(PRESSURE_EN[k] for k in lit) or "No macro pressure signal lit",
                          "Macro pressure leg of sit-crash-precursors", dots))
    vix = snap["technicals"].get("VIX") or {}
    if vix.get("close") is not None:
        v = vix["close"]
        tiles.append(tile("Volatility (VIX)", f"{v:.2f}", f'<span class="tag {"up" if v < 20 else "warn" if v < 30 else "down"}">'
                          f'{"Calm, under 20" if v < 20 else "Elevated, 20–30" if v < 30 else "Stress, over 30"}</span>',
                          f"Day {pct(vix.get('ret_1d'))} · 1-month high {num(vix.get('high_1m'))}",
                          attrs=hist_attrs(hist, "VIX", f"{v:.2f}", str(vix.get("date") or "")[:10], "Yahoo ^VIX")))
    b = m.get("breadth.pct_above_200d")
    if b is not None:
        tiles.append(tile("Breadth: above 200-day", pct(b, 0, False), f"50-day {pct(m.get('breadth.pct_above_50d'), 0, False)}",
                          f"Equal weight vs SPY, 1 month {pct(m.get('derived.rsp_minus_spy_1m'))}" if m.get("derived.rsp_minus_spy_1m") is not None else "S&amp;P 500 members",
                          f'<span class="gauge"><i style="width:{b * 100:.0f}%;background:var(--s2)"></i></span>',
                          hist_attrs(hist, "breadth", pct(b, 0, False), px_date, "S&P 500 members (Yahoo)")))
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


def macro_strip(snap, hist=None):
    """Rates, credit and economy from snap["macro"], each with its data date and source.
    A reading with a history in data/history.json is a button that opens its trend chart."""
    mac = snap.get("macro") or {}
    out = []
    for sid, d in mac.items():
        if not isinstance(d, dict) or d.get("value") is None:
            continue
        label, kind = MACRO_EN.get(sid, (d.get("label") or sid, "num"))
        v, p = d["value"], d.get("prev")
        if kind == "yoy":
            yoy = d.get("yoy", d.get("cpi_yoy"))
            if yoy is None:
                continue
            val, chg = pct(yoy, 1, False), ""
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
        a = hist_attrs(hist, f"macro.{sid}", val, str(d.get("date", ""))[:10], src, bool(d.get("stale")), label)
        out.append(clickable("mac", f'<span class="k">{esc(label)}</span><b>{val}</b>'
                             f'<span class="s">{esc(chg)}{" vs prior" if chg else ""}</span>'
                             f'<span class="n">as of {esc(str(d.get("date", ""))[:10])} {tags}{HICO if a else ""}</span>', a))
    if not out:
        return ('<p class="note">No macro data this run (FRED and its fallbacks were unreachable); '
                'the report marks the affected parts as data insufficient.</p>')
    return '<div class="macs">' + "".join(out) + "</div>"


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
def load_history(root: Path = ROOT) -> dict | None:
    f = root / "data" / "history.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def history_payload(hist: dict | None, page: str) -> str:
    """Only the series some tile on the page opens (plus their overlay lines) go into the page."""
    if not hist:
        return ""
    used = set(re.findall(r'data-hist="([^"]+)"', page))
    for k in list(used):
        used.update(o for o, _ in (hist.get("overlay") or {}).get(k, []))
    ser = {k: v for k, v in (hist.get("series") or {}).items() if k in used}
    if not ser:
        return ""
    body = {"recessions": hist.get("recessions") or [], "overlay": hist.get("overlay") or {}, "series": ser}
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


HIST_DIALOG = """<dialog id="hist" aria-labelledby="hist-title"><div class="in">
<div class="hd"><div><h2 id="hist-title" style="margin:0">History</h2><div class="now" id="hist-now"></div></div>
<button type="button" class="x" id="hist-x" aria-label="Close history chart">×</button></div>
<div class="bar2"><div class="seg" role="group" aria-label="Time range">
<button type="button" data-r="1Y" data-y="1">1Y</button><button type="button" data-r="3Y" data-y="3">3Y</button><button type="button" data-r="5Y" data-y="5">5Y</button><button type="button" data-r="10Y" data-y="10">10Y</button><button type="button" data-r="Max" data-y="0">Max</button>
</div><div class="legend" id="hist-leg" hidden></div></div>
<div class="read" id="hist-read" aria-live="polite"></div>
<div class="fig hfig" id="hist-fig" tabindex="0" role="img"></div>
<p class="cap" id="hist-cap"></p>
</div></dialog>"""


def render(report_md: str, snap: dict, sel: dict, root: Path = ROOT, hist: dict | None = None) -> str:
    rep = parse_report(report_md)
    if hist is None:
        hist = load_history(root)
    charts, sparks, cards = chart_data(snap, root)
    main_chart, wall, n_wall = chart_cards(cards)
    wall_cls = "wall w3" if n_wall % 3 == 0 else "wall"
    session = SESSION_EN.get(snap["session"], snap["session"])
    px_date = (snap["technicals"].get("SPY") or {}).get("date")
    asof = f"<span>Prices as of the {esc(px_date)} close</span>" if px_date else ""
    errs = (snap.get("errors") or []) + ((hist or {}).get("errors") or [])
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
    page = f"""<title>Trading Analyst</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{CSS}{HIST_CSS}</style>
<header class="band top"><div class="wrap">
<div class="meta"><span class="brand">Trading Analyst</span><span>Taipei {esc(snap['generated_at_taipei'])}</span><span>New York {esc(snap['generated_at_et'])}</span><span>{esc(session)}</span>{asof}
<button type="button" id="cite-toggle" aria-pressed="false">Hide citations</button></div>
<h1>{esc(rep['title'])}</h1>
<p class="finding">{chips(esc(rep['finding']))}</p>
<div class="figs">{figures(snap, hist)}</div>
</div></header>
<section class="band" style="padding-bottom:0"><div class="wrap">
{verdict_tiles(snap, hist)}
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
<h2>Rates, credit and economy</h2><p class="sub">Latest macro readings, each with its own data date and source; a stale tag means the live source failed and a saved copy was used. Click a reading to see its history.</p>
{macro_strip(snap, hist)}
</div></section>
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
"""
    hdata = history_payload(hist, page)
    if hdata:
        page += HIST_DIALOG + f'\n<script type="application/json" id="hist-data">{hdata}</script>\n'
    return page + f"<script>{JS}</script>\n"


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
