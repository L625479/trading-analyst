"""Stop-loss simulation engine for the ATR stop study (numba, no network).

One call simulates many trades on one symbol: buy at the close of each entry day, hold for H trading
days unless a stop fires. After a stop the money sits in T-bills. Re-entry modes (`reentry`):
  0 never buy back within the holding period
  1 buy back once the close is above both the exit price and the 50-day SMA (the stop turned out to be noise)
  2 buy back once the close is above the 50-day SMA (trend back up), even below the exit price

Stop types (stype):
  0 none            buy and hold
  1 fixed_atr       stop = entry close - k * ATR(entry day); never moves
  2 chandelier      stop = highest close since entry - k_t * ATR_t   (can loosen when ATR rises)
  3 trail_ratchet   same as 2 but the stop only ever moves up
  4 fixed_pct       stop = entry close * (1 - p)
  5 trail_pct       stop = highest close since entry * (1 - p)
Trigger (trigger):
  0 intraday   a resting stop order: fills when Low <= stop, at min(Open, stop) (gaps fill at the open)
  1 close      only a close below the stop counts; sell at the next open (what a twice-daily report can do)
k_day: the ATR multiple for each calendar day (lets the multiple depend on that day's market regime);
       for pct types it holds p.
"""
from __future__ import annotations

import numpy as np
from numba import njit

STYPES = {"none": 0, "fixed_atr": 1, "chandelier": 2, "trail_ratchet": 3, "fixed_pct": 4, "trail_pct": 5}
TRIGGERS = {"intraday": 0, "close": 1}


@njit(cache=True)
def _stop_level(stype, entry_px, hc, atr_t, k_t, k_entry, atr_entry, prev):
    if stype == 1:
        return entry_px - k_entry * atr_entry
    if stype == 2:
        return hc - k_t * atr_t
    if stype == 3:
        s = hc - k_t * atr_t
        return s if s > prev else prev
    if stype == 4:
        return entry_px * (1.0 - k_entry)
    if stype == 5:
        return hc * (1.0 - k_t)
    return -1e18


@njit(cache=True)
def simulate(O, Hh, L, C, atr, sma50, k_day, cash_r, entries, H, stype, trigger, reentry, cost):
    """Returns (V, V_bh, n_stops, first_exit_off, first_exit_px, end_px, gap, days_in, mdd, paths)."""
    n = C.shape[0]
    m = entries.shape[0]
    V = np.full(m, np.nan)
    Vbh = np.full(m, np.nan)
    nst = np.zeros(m, np.int64)
    fex = np.full(m, -1, np.int64)
    fpx = np.full(m, np.nan)
    endpx = np.full(m, np.nan)
    gap = np.full(m, np.nan)
    din = np.zeros(m)
    mdd = np.full(m, np.nan)
    paths = np.full((m, H + 1), np.nan)
    for j in range(m):
        e = entries[j]
        end = e + H
        if end >= n:
            continue
        if np.isnan(C[e]) or np.isnan(atr[e]) or C[e] <= 0:
            continue
        ok = True
        for t in range(e, end + 1):
            if np.isnan(C[t]):
                ok = False
                break
        if not ok:
            continue
        v0 = 1.0 - cost
        units = v0 / C[e]
        cash = 0.0
        inpos = True
        entry_px = C[e]
        k_entry = k_day[e]
        atr_entry = atr[e]
        hc = C[e]
        S = _stop_level(stype, entry_px, hc, atr[e], k_day[e], k_entry, atr_entry, -1e18)
        pending = False
        last_exit = 0.0
        peak = v0
        dd = 0.0
        paths[j, 0] = v0
        days = 0
        for t in range(e + 1, end + 1):
            exited_today = False
            if inpos:
                px = -1.0
                if pending:
                    px = O[t]
                    pending = False
                elif trigger == 0 and stype != 0 and L[t] <= S:
                    px = O[t] if O[t] < S else S
                    if nst[j] == 0:
                        gap[j] = px / S - 1.0
                if px > 0:
                    cash = units * px * (1.0 - cost)
                    units = 0.0
                    inpos = False
                    exited_today = True
                    last_exit = px
                    if nst[j] == 0:
                        fex[j] = t - e
                        fpx[j] = px
                    nst[j] += 1
            if inpos:
                val = units * C[t]
                days += 1
            else:
                if not exited_today:
                    cash *= 1.0 + cash_r[t]
                val = cash
            # end-of-day decisions with today's close
            if inpos:
                if trigger == 1 and stype != 0 and C[t] < S:
                    if t < end:
                        pending = True
                        if nst[j] == 0:
                            gap[j] = np.nan  # filled next open; measured below via first_exit
                if C[t] > hc:
                    hc = C[t]
                a = atr[t] if not np.isnan(atr[t]) else atr_entry
                S = _stop_level(stype, entry_px, hc, a, k_day[t], k_entry, atr_entry, S)
            elif reentry > 0 and (not exited_today) and t < end:
                above = not np.isnan(sma50[t]) and C[t] > sma50[t]
                if above and (reentry == 2 or C[t] > last_exit):
                    units = cash * (1.0 - cost) / C[t]
                    cash = 0.0
                    inpos = True
                    entry_px = C[t]
                    k_entry = k_day[t]
                    atr_entry = atr[t] if not np.isnan(atr[t]) else atr_entry
                    hc = C[t]
                    S = _stop_level(stype, entry_px, hc, atr_entry, k_day[t], k_entry, atr_entry, -1e18)
                    val = units * C[t]
            paths[j, t - e] = val
            if val > peak:
                peak = val
            d = val / peak - 1.0
            if d < dd:
                dd = d
        V[j] = paths[j, H]
        Vbh[j] = v0 * C[end] / C[e]
        endpx[j] = C[end]
        din[j] = days / H
        mdd[j] = dd
    return V, Vbh, nst, fex, fpx, endpx, gap, din, mdd, paths
