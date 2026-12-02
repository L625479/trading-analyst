"""Universe and sample split for the quant model (doc 07).

- OLD:  the 418-stock universe of doc 06 (current S&P 500 ex financials / real estate + classifier label sets).
        Already used by the qualitative model's research, so it can never be out-of-sample again.
- NEW:  current S&P 400 + S&P 600 constituents (ex financials / real estate) that are not in OLD.
        Constituent lists were saved on 2026-11-16 to quant/data/sp400.csv and sp600.csv.
- Split of NEW (fixed before any data was looked at): sha1(ticker) parity.
        even -> DEV (joins OLD for development), odd -> HOLDOUT (touched once, after the spec is frozen).

sample(t) returns "old" | "dev_new" | "holdout".
"""
from __future__ import annotations

import functools
import hashlib
import re
from pathlib import Path

import pandas as pd

from qmodel import pit

from . import CACHE_ROOT

HERE = Path(__file__).resolve().parent
LISTS = HERE / "data"            # small, part of the registered universe definition (kept in the project)
LISTS.mkdir(exist_ok=True)
DATA = CACHE_ROOT / "quant"      # large intermediate files (outside the iCloud-synced project folder)
EXCLUDE_SECTORS = ("Financials", "Real Estate")


def parse_wiki(html: str) -> pd.DataFrame:
    """Parse the 'constituents' table of a Wikipedia S&P index page into Symbol / Security / Sector / SubIndustry."""
    i = html.find('id="constituents"')
    j = html.find("</table>", i)
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html[i:j], flags=re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)
        if len(cells) < 4:
            continue
        txt = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).strip().replace("&amp;", "&") for c in cells]
        rows.append({"Symbol": txt[0], "Security": txt[1], "Sector": txt[2], "SubIndustry": txt[3]})
    return pd.DataFrame(rows)


def fetch_lists():
    import requests
    for name, url in (("sp400", "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies"),
                      ("sp600", "https://en.wikipedia.org/wiki/List_of_S%26P_600_companies")):
        p = LISTS / f"{name}.csv"
        if p.exists():
            continue
        html = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (research script)"}, timeout=60).text
        df = parse_wiki(html)
        df.to_csv(p, index=False)
        print(name, len(df))


def _bucket(t: str) -> int:
    return int(hashlib.sha1(t.encode()).hexdigest(), 16) % 2


@functools.lru_cache(maxsize=None)
def table() -> pd.DataFrame:
    """ticker, sample (old / dev_new / holdout), index (sp500 / label / sp400 / sp600), sector."""
    old = dict(pit.universe())
    sp5 = pd.read_csv(pit.CACHE / "sp500.csv")
    sec = {r.Symbol.replace(".", "-"): r.Sector for r in sp5.itertuples()}
    rows = [{"ticker": t, "sample": "old", "index": "sp500" if src == "sp500" else "label", "sector": sec.get(t)}
            for t, src in old.items()]
    for name in ("sp400", "sp600"):
        df = pd.read_csv(LISTS / f"{name}.csv")
        for r in df.itertuples():
            t = str(r.Symbol).replace(".", "-")
            if r.Sector in EXCLUDE_SECTORS or t in old or any(x["ticker"] == t for x in rows):
                continue
            rows.append({"ticker": t, "sample": "dev_new" if _bucket(t) == 0 else "holdout", "index": name, "sector": r.Sector})
    return pd.DataFrame(rows).sort_values("ticker").reset_index(drop=True)


def tickers(samples=("old", "dev_new", "holdout")) -> list[str]:
    t = table()
    return t[t["sample"].isin(samples)]["ticker"].tolist()


def sample_of() -> dict:
    return dict(zip(table()["ticker"], table()["sample"]))


if __name__ == "__main__":
    fetch_lists()
    t = table()
    print(t.groupby(["sample", "index"]).size())
    print(t.groupby(["sample", "sector"]).size().unstack(0))
