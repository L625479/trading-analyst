"""Collect recent public statements by the KOLs in config/kols.yaml.

Free, public, no login: Bluesky public API, RSS/Atom (Substack, blogs, podcasts), YouTube channel RSS
(titles and descriptions only) and Google News RSS search (statements quoted in the press).
X, Reddit and Facebook are not fetched: X's API is paid, Reddit blocks cloud hosts and needs an approved
API app, Facebook needs a login. See the header of config/kols.yaml.

Writes a `kol` section into data/latest.json (and data/kol.json):
  window_hours, generated_at_utc,
  people:  only KOLs with at least one item in the window, each with its items
           (platform, source, title, text, url, published_utc, published_et)
  silent:  ids of KOLs with nothing in the window
  sources: {ok, empty, failed: [{kol, source, error}]}
The analyst picks the notable statements; nothing here is a judgment.

Usage: python scripts/kol.py [--snapshot data/latest.json] [--config config/kols.yaml]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
ET = ZoneInfo("America/New_York")
# Generic client name only; no personal details.
UA = {"User-Agent": "trading-analyst/0.1 (personal research; RSS reader)"}
BSKY = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
GNEWS = "https://news.google.com/rss/search"
YT = "https://www.youtube.com/feeds/videos.xml"
TEXT_MAX = 420


def clean(text: str | None, n: int = TEXT_MAX) -> str:
    t = re.sub(r"<[^>]+>", " ", text or "")
    t = re.sub(r"\s+", " ", html.unescape(t)).strip()
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


def _dt(struct) -> datetime | None:
    if not struct:
        return None
    return datetime(*struct[:6], tzinfo=timezone.utc)


def _iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", s)
        if not m:
            return None
        d = datetime.fromisoformat(m.group(1))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- parsers (pure, tested offline)
def parse_feed(body: bytes | str, platform: str, source: str) -> list[dict]:
    f = feedparser.parse(body)
    if f.bozo and not f.entries:
        raise ValueError(f"not a feed ({type(f.bozo_exception).__name__})")
    out = []
    for e in f.entries:
        t = _dt(e.get("published_parsed") or e.get("updated_parsed"))
        if t is None:
            continue
        title = clean(e.get("title"), 200)
        text = e.get("summary") or ""
        if platform == "youtube":
            text = (e.get("media_description") or e.get("summary") or "")
        out.append({"platform": platform, "source": source, "title": title, "text": clean(text),
                    "url": e.get("link") or "", "time": t})
    return out


def parse_news(body: bytes | str, match: list[str]) -> list[dict]:
    """Google News RSS: keep only headlines that name the person (drops passing mentions)."""
    f = feedparser.parse(body)
    if f.bozo and not f.entries:
        raise ValueError(f"not a feed ({type(f.bozo_exception).__name__})")
    pats = [re.compile(rf"\b{re.escape(m)}", re.I) for m in match]
    out = []
    for e in f.entries:
        t = _dt(e.get("published_parsed"))
        title = html.unescape(e.get("title") or "")
        src = (e.get("source") or {}).get("title") or ""
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        if t is None or not any(p.search(title) for p in pats):
            continue
        out.append({"platform": "news", "source": src or "Google News", "title": clean(title, 200), "text": "",
                    "url": e.get("link") or "", "time": t})
    return out


def parse_bluesky(data: dict, handle: str) -> list[dict]:
    """Original posts only: reposts (feed item has `reason`) and other authors are dropped."""
    out = []
    for it in data.get("feed", []):
        if it.get("reason"):
            continue
        p = it.get("post") or {}
        if (p.get("author") or {}).get("handle", "").lower() != handle.lower():
            continue
        rec = p.get("record") or {}
        t = _iso(rec.get("createdAt"))
        if t is None:
            continue
        text = rec.get("text") or ""
        ext = ((p.get("embed") or {}).get("external") or {})
        if ext.get("title"):
            text = f"{text} [link: {ext['title']}]"
        rkey = (p.get("uri") or "").rsplit("/", 1)[-1]
        out.append({"platform": "bluesky", "source": "Bluesky", "title": "", "text": clean(text),
                    "url": f"https://bsky.app/profile/{handle}/post/{rkey}", "time": t})
    return out


# ---------------------------------------------------------------- fetching
def describe(src: dict) -> str:
    return {"bluesky": lambda s: f"bluesky:{s['handle']}", "rss": lambda s: f"rss:{s['url']}",
            "youtube": lambda s: f"youtube:{s['channel_id']}", "news": lambda s: f"news:{s['query']}"
            }.get(src.get("type"), lambda s: str(s))(src)


def fetch_source(src: dict, timeout: float, session=requests) -> list[dict]:
    kind = src.get("type")
    if kind == "bluesky":
        r = session.get(BSKY, params={"actor": src["handle"], "limit": 30, "filter": "posts_no_replies"},
                        headers=UA, timeout=timeout)
        r.raise_for_status()
        return parse_bluesky(r.json(), src["handle"])
    if kind == "rss":
        r = session.get(src["url"], headers=UA, timeout=timeout)
        r.raise_for_status()
        host = re.sub(r"^https?://(www\.)?", "", src["url"]).split("/")[0]
        plat = "substack" if host.endswith("substack.com") else "blog"
        return parse_feed(r.content, plat, src.get("name") or host)
    if kind == "youtube":
        r = session.get(YT, params={"channel_id": src["channel_id"]}, headers=UA, timeout=timeout)
        r.raise_for_status()
        return parse_feed(r.content, "youtube", "YouTube")
    if kind == "news":
        r = session.get(GNEWS, params={"q": f"{src['query']} when:2d", "hl": "en-US", "gl": "US", "ceid": "US:en"},
                        headers=UA, timeout=timeout)
        r.raise_for_status()
        return parse_news(r.content, src.get("match") or [])
    raise ValueError(f"unknown source type {kind!r}")


def build(cfg: dict, now: datetime, fetch=fetch_source, pause: float = 1.0) -> dict:
    window = float(cfg.get("window_hours", 36))
    cap = int(cfg.get("max_items_per_kol", 6))
    timeout = float(cfg.get("timeout_s", 12))
    since = now - timedelta(hours=window)
    jobs = [(k, s) for k in cfg.get("kols", []) for s in k.get("sources", [])]

    def run(job):
        k, s = job
        try:
            return k["id"], s, fetch(s, timeout), None
        except Exception as e:  # noqa: BLE001
            msg = f"{type(e).__name__}: {str(e)[:120]}"
            if isinstance(e, requests.HTTPError) and e.response is not None:
                msg = f"HTTP {e.response.status_code}"
            return k["id"], s, [], msg

    # Google News answers bursts with 429, so its queries go one at a time with a pause (and one retry
    # after a 429, honouring the server's wait); the other hosts get one request per source, in parallel.
    news = [j for j in jobs if j[1].get("type") == "news"]
    other = [j for j in jobs if j[1].get("type") != "news"]
    with ThreadPoolExecutor(max_workers=8) as ex:
        fut = ex.map(run, other)
        results = []
        for j in news:
            res = run(j)
            if res[3] == "HTTP 429":
                time.sleep(pause * 5)
                res = run(j)
            results.append(res)
            time.sleep(pause)
        results += list(fut)

    by_kol: dict[str, list[dict]] = {}
    ok = empty = 0
    failed = []
    for kid, s, items, err in results:
        if err:
            failed.append({"kol": kid, "source": describe(s), "error": err})
            continue
        recent = [i for i in items if since <= i["time"] <= now + timedelta(minutes=10)]
        ok += 1
        empty += not recent
        by_kol.setdefault(kid, []).extend(recent)

    people, silent = [], []
    for k in cfg.get("kols", []):
        seen_url, seen_title, keep = set(), set(), []
        for i in sorted(by_kol.get(k["id"], []), key=lambda x: x["time"], reverse=True):
            norm = re.sub(r"\W+", " ", (i["title"] or i["text"]).lower()).strip()[:80]
            if not i["url"] or i["url"] in seen_url or (norm and norm in seen_title):
                continue
            seen_url.add(i["url"])
            seen_title.add(norm)
            keep.append({**{x: i[x] for x in ("platform", "source", "title", "text", "url")},
                         "published_utc": i["time"].strftime("%Y-%m-%d %H:%M"),
                         "published_et": i["time"].astimezone(ET).strftime("%Y-%m-%d %H:%M ET")})
            if len(keep) >= cap:
                break
        if keep:
            people.append({"id": k["id"], "name": k["name"], "role": k.get("role", ""), "tags": k.get("tags", []),
                           "credibility": k.get("credibility", ""), "conflicts": k.get("conflicts", ""), "items": keep})
        else:
            silent.append(k["id"])
    return {"window_hours": window, "generated_at_utc": now.strftime("%Y-%m-%d %H:%M"),
            "people": people, "silent": silent,
            "sources": {"total": len(jobs), "ok": ok, "empty": empty, "failed": failed}}


def kol_urls(snap: dict) -> set[str]:
    return {i["url"] for p in ((snap.get("kol") or {}).get("people") or []) for i in p["items"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "data" / "latest.json"))
    ap.add_argument("--config", default=str(ROOT / "config" / "kols.yaml"))
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8")) or {}
    sec = build(cfg, datetime.now(timezone.utc))
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "kol.json").write_text(json.dumps(sec, ensure_ascii=False, indent=1), encoding="utf-8")
    src = sec["sources"]
    errors = []
    if src["failed"]:
        errors.append(f"kol: {len(src['failed'])} of {src['total']} KOL sources failed: "
                      + "; ".join(f"{f['source']} ({f['error']})" for f in src["failed"][:6])
                      + (" …" if len(src["failed"]) > 6 else ""))
    snap_p = Path(a.snapshot)
    if snap_p.exists():
        snap = json.loads(snap_p.read_text(encoding="utf-8"))
        snap["kol"] = sec
        snap.setdefault("errors", []).extend(errors)
        snap_p.write_text(json.dumps(snap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    n_items = sum(len(p["items"]) for p in sec["people"])
    print(f"== kol: {n_items} items from {len(sec['people'])} of {len(cfg.get('kols', []))} KOLs in the last "
          f"{sec['window_hours']:.0f}h; sources ok {src['ok']}/{src['total']}, failed {len(src['failed'])}")
    for e in errors:
        print(f"WARNING: {e}")
    if src["total"] and not src["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
