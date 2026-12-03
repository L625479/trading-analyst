"""KOL statements: parsing, window/dedupe, report section 8 check, page band. Offline (no network)."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fixture  # noqa: E402
from check_report import check  # noqa: E402
from kol import build, parse_bluesky, parse_feed, parse_news  # noqa: E402
from kol_report import parse_kol_items  # noqa: E402
from knowledge import load_all, select  # noqa: E402
from render_report import render  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)


def _post(handle, text, when, repost=False, rkey="abc"):
    it = {"post": {"uri": f"at://did:plc:x/app.bsky.feed.post/{rkey}", "author": {"handle": handle},
                   "record": {"text": text, "createdAt": when}}}
    if repost:
        it["reason"] = {"$type": "app.bsky.feed.defs#reasonRepost"}
    return it


def test_bluesky_keeps_only_own_original_posts():
    data = {"feed": [_post("a.bsky.social", "Fed is late", "2026-12-02T22:05:44.288Z", rkey="p1"),
                     _post("a.bsky.social", "someone else's", "2026-12-02T21:00:00Z", repost=True),
                     _post("b.bsky.social", "not me", "2026-12-02T20:00:00Z")]}
    out = parse_bluesky(data, "a.bsky.social")
    assert len(out) == 1
    assert out[0]["url"] == "https://bsky.app/profile/a.bsky.social/post/p1"
    assert out[0]["time"] == datetime(2026, 12, 2, 22, 5, 44, 288000, tzinfo=timezone.utc)


NEWS = """<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
<item><title>Bill Ackman warns the Fed - Yahoo Finance</title><link>https://n/1</link>
<pubDate>Wed, 02 Dec 2026 19:26:00 GMT</pubDate><source url="https://finance.yahoo.com">Yahoo Finance</source></item>
<item><title>Tributes pour in for an investor - CNBC</title><link>https://n/2</link>
<pubDate>Wed, 02 Dec 2026 18:00:00 GMT</pubDate><source url="https://cnbc.com">CNBC</source></item>
</channel></rss>"""


def test_news_needs_the_name_in_the_headline():
    out = parse_news(NEWS, ["Ackman"])
    assert [o["title"] for o in out] == ["Bill Ackman warns the Fed"]
    assert out[0]["source"] == "Yahoo Finance" and out[0]["platform"] == "news"


def test_feed_parses_rss():
    rss = ("<rss version='2.0'><channel><title>t</title><item><title>Post</title><link>https://s/1</link>"
           "<description>&lt;p&gt;Body text&lt;/p&gt;</description><pubDate>Wed, 02 Dec 2026 11:30:53 GMT</pubDate>"
           "</item></channel></rss>")
    out = parse_feed(rss, "substack", "x.substack.com")
    assert out[0]["text"] == "Body text" and out[0]["url"] == "https://s/1"


def _item(url, hours_ago, title="t"):
    return {"platform": "news", "source": "S", "title": title, "text": "", "url": url, "time": NOW - timedelta(hours=hours_ago)}


def test_build_window_dedupe_silent_and_failures():
    cfg = {"window_hours": 36, "max_items_per_kol": 2, "kols": [
        {"id": "a", "name": "A", "sources": [{"type": "news", "query": "a"}, {"type": "rss", "url": "u"}]},
        {"id": "b", "name": "B", "sources": [{"type": "news", "query": "b"}]},
        {"id": "c", "name": "C", "sources": [{"type": "bluesky", "handle": "c"}]}]}

    def fake(src, timeout):
        if src.get("query") == "a":
            return [_item("https://1", 1, "Same story"), _item("https://2", 2, "Same story!"),
                    _item("https://3", 3, "Other"), _item("https://4", 40, "too old")]
        if src.get("type") == "rss":
            return [_item("https://1", 1, "dup url")]
        if src.get("query") == "b":
            return [_item("https://9", 50)]
        resp = requests.Response()
        resp.status_code = 403
        raise requests.HTTPError(response=resp)

    out = build(cfg, NOW, fetch=fake, pause=0)
    assert [p["id"] for p in out["people"]] == ["a"]
    assert [i["url"] for i in out["people"][0]["items"]] == ["https://1", "https://3"]   # dup title/url dropped, cap 2
    assert out["people"][0]["items"][0]["published_et"] == "2026-12-03 04:00 ET"
    assert set(out["silent"]) == {"b", "c"}
    assert out["sources"]["failed"] == [{"kol": "c", "source": "bluesky:c", "error": "HTTP 403"}]
    assert out["sources"]["ok"] == 3


def _snap_with_kol():
    snap = fixture.snapshot()
    snap["kol"] = {"window_hours": 36, "people": [{"id": "ackman", "name": "Bill Ackman", "role": "CEO, Pershing Square",
                                                   "items": [{"url": "https://n/1", "published_et": "2026-12-02 14:26 ET",
                                                              "platform": "news", "source": "Yahoo Finance",
                                                              "title": "Bill Ackman warns the Fed", "text": ""}]}],
                   "silent": [], "sources": {"total": 3, "ok": 2, "empty": 0, "failed": [{"kol": "x", "source": "news:x", "error": "HTTP 429"}]}}
    return snap


def _sel(snap):
    docs, problems = load_all()
    return {"decisions": select(docs, snap), "problems": problems}


GOOD = ("## 8. KOL views (context only)\n"
        "- **Bill Ackman** | bearish | Fed, rates | 2026-12-02 14:26 ET | [Yahoo Finance](https://n/1) | "
        "Says a December hike would be a mistake. Flags: press report, not the original post.\n")


def test_check_kol_section():
    snap = _snap_with_kol()
    c = snap["metrics"]["SPY.close"]
    head = f"## 2. Market view\n- **Stance:** neutral〔R:core-constitution#R1〕〔D:SPY.close={c}〕\n"
    errors, warnings = check(head + GOOD, snap, _sel(snap))
    assert errors == [] and not [w for w in warnings if "line 3" in w or "KOL" in w]
    bad = (GOOD.replace("https://n/1", "https://made/up") + "- **Ray Dalio** | bullish | gold | 2026-12-02 | [X](https://z) | Likes gold.\n"
           + "- **Bill Ackman** | panicky | Fed | 2026-12-02 14:26 ET | [Yahoo Finance](https://n/1) | x\n- **Someone** said things\n")
    errors, warnings = check(head + bad, snap, _sel(snap))
    text = "\n".join(errors)
    assert "not one this run collected" in text and "`Ray Dalio` has no statement" in text and "must be one of" in text
    assert any("not in the format" in w for w in warnings)


def test_kol_band_shown_only_with_items():
    snap = _snap_with_kol()
    sel = _sel(snap)
    base = "# T\n\n> x〔R:core-constitution#R1〕\n\n## 1. Market state\n- y〔D:SPY.close=1〕\n"
    page = render(base + GOOD, snap, sel)
    assert "<h2>KOL views</h2>" in page and "Pershing Square" in page and 'class="tag down"' in page
    assert "1 of 3 sources failed" in page and "press report, not the original post" in page
    page = render(base + "## 8. KOL views (context only)\nNo notable KOL statements in this window.\n", snap, sel)
    assert "<h2>KOL views</h2>" not in page and "No notable KOL statements" in page
    assert parse_kol_items(GOOD)[0]["flags"] == "press report, not the original post."


def test_kols_config_is_valid():
    cfg = yaml.safe_load((ROOT / "config" / "kols.yaml").read_text(encoding="utf-8"))
    ids = [k["id"] for k in cfg["kols"]]
    assert len(ids) == len(set(ids)) and len(ids) >= 20
    for k in cfg["kols"]:
        assert k["name"] and k["sources"], k["id"]
        for s in k["sources"]:
            assert s["type"] in ("bluesky", "rss", "youtube", "news"), (k["id"], s)
            if s["type"] == "news":
                assert s.get("match"), k["id"]
