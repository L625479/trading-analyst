"""Point-in-time S&P 500 universe (reduces survivorship bias).

Current members + former members removed since 2006 that Yahoo still has prices for. Membership on each day is
rebuilt by walking Wikipedia's "selected changes" table backward from the current list. Trades are only opened
while a stock was in the index. The change table is reasonably complete from 2007, so entries start 2007-01.

Still missing: former members Yahoo no longer serves (most acquisitions, but also bankruptcies such as LEH,
WaMu, FNM/FRE, SIVB, FRC). Those are the worst outcomes, so the remaining bias still flatters "no stop".
"""
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from study import build_panel

D = Path(__file__).parent / "data"


def membership(calendar: pd.DatetimeIndex, syms: list) -> np.ndarray:
    ch = pd.read_csv(D / "sp500_changes.csv", parse_dates=["date"]).dropna(subset=["date"])
    cur = pd.read_csv(D / "sp500_current.csv")
    norm = lambda x: x.replace(".", "-") if isinstance(x, str) else None  # noqa: E731
    events = [(r.date, norm(r.add), norm(r.rem)) for r in ch.itertuples()]
    last_table = ch["date"].max()
    for r in cur.itertuples():  # additions after the archived change table
        added = pd.to_datetime(r._6, errors="coerce")
        if pd.notna(added) and added > last_table:
            events.append((added, norm(r.Symbol), None))
    events.sort(key=lambda e: e[0], reverse=True)
    S = set(cur["Symbol"].map(norm))
    col = {s: i for i, s in enumerate(syms)}
    M = np.zeros((len(calendar), len(syms)), bool)
    ptr = 0
    for t in range(len(calendar) - 1, -1, -1):
        while ptr < len(events) and events[ptr][0] > calendar[t]:
            _, add, rem = events[ptr]
            S.discard(add)
            if rem:
                S.add(rem)
            ptr += 1
        for s in S:
            if s in col:
                M[t, col[s]] = True
    return M


def main():
    index = pd.read_pickle(D / "index.pkl")
    stocks = pd.read_pickle(D / "stocks.pkl")
    removed = pd.read_pickle(D / "removed.pkl")
    ch = pd.read_csv(D / "sp500_changes.csv", parse_dates=["date"])
    rem_date = ch.dropna(subset=["rem"]).assign(rem=lambda x: x.rem.str.replace(".", "-", regex=False)) \
        .groupby("rem")["date"].max()
    keep = {}
    for s, df in removed.items():
        d = rem_date.get(s)
        # guard against reused tickers: history must cover the year before removal
        if d is not None and df.index[0] <= d - pd.Timedelta(days=365) and df.index[-1] >= d - pd.Timedelta(days=5):
            keep[s] = df
    bars = {**stocks, **keep}
    p = build_panel(bars, index)
    p.member = membership(p.calendar, p.syms)
    p.first_entry = "2007-01-01"
    pickle.dump(p, open(D / "panel_pit.pkl", "wb"))
    i = np.searchsorted(p.calendar, pd.Timestamp("2007-01-03"))
    print("former members kept", len(keep), "of", len(removed))
    print("members with prices: 2007", p.member[i].sum(), "| 2015", p.member[np.searchsorted(p.calendar, pd.Timestamp("2015-01-02"))].sum(),
          "| now", p.member[-1].sum())
    # same names, but ignoring membership (today's list only, survivorship-biased), same start
    q = pickle.load(open(D / "panel_stocks.pkl", "rb"))
    q.first_entry = "2007-01-01"
    pickle.dump(q, open(D / "panel_naive07.pkl", "wb"))


if __name__ == "__main__":
    main()
