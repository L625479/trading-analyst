"""Hand-checkable cases for the stop simulation engine (research/atr_stops/engine.py)."""
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("numba")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "atr_stops"))
from engine import simulate  # noqa: E402


def _run(C, L=None, O=None, stype=1, trigger=0, k=2.0, atr=1.0, H=None, reentry=0, sma=None):
    C = np.asarray(C, float)
    n = len(C)
    O = C.copy() if O is None else np.asarray(O, float)
    L = C.copy() if L is None else np.asarray(L, float)
    Hh = np.maximum(C, O)
    a = np.full(n, atr)
    s = np.full(n, 0.0) if sma is None else np.asarray(sma, float)
    H = n - 1 if H is None else H
    return simulate(O, Hh, L, C, a, s, np.full(n, k), np.zeros(n), np.array([0]), H, stype, trigger, reentry, 0.0)


def test_no_stop_is_buy_and_hold():
    r = _run([100, 90, 120], stype=0)
    assert r[0][0] == pytest.approx(1.2)
    assert r[1][0] == pytest.approx(1.2)


def test_fixed_atr_intraday_fills_at_stop():
    # stop = 100 - 2*1 = 98; day 2 low touches 97 -> sell at 98, then flat in cash
    r = _run([100, 99, 99, 120], L=[100, 99, 97, 120])
    assert r[0][0] == pytest.approx(0.98)
    assert r[3][0] == 2  # first exit on day offset 2


def test_gap_below_stop_fills_at_open():
    r = _run([100, 99, 95, 95], L=[100, 99, 94, 95], O=[100, 99, 95, 95])
    assert r[0][0] == pytest.approx(0.95)


def test_close_trigger_sells_next_open():
    # close 97 < 98 on day 2 -> sell at day-3 open (96)
    r = _run([100, 99, 97, 96, 130], O=[100, 99, 99, 96, 130], trigger=1)
    assert r[0][0] == pytest.approx(0.96)
    assert r[3][0] == 3


def test_chandelier_trails_highest_close():
    # high close 110 -> stop 108; close 107 -> sell next open 107
    r = _run([100, 110, 107, 107, 50], stype=2, trigger=1)
    assert r[0][0] == pytest.approx(1.07)


def test_reentry_after_recovery():
    # stopped at 98 (day 2), cash; day 4 close 105 > exit price and > SMA -> back in; end 110
    r = _run([100, 99, 97, 97, 105, 110], L=[100, 99, 97, 97, 105, 110], O=[100, 99, 99, 97, 105, 110],
             reentry=1, sma=[0] * 6)
    assert r[0][0] == pytest.approx(0.98 * 110 / 105)
    assert r[2][0] == 1
