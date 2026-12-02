"""The valuation model (research/valuation) must only use data known at each month end."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research" / "valuation" / "code"))

from model import FINAL, base_features, compute, load_panel, verdict  # noqa: E402


def test_no_lookahead():
    p = load_panel()
    full = compute(base_features(p), FINAL)
    for cut in ["1974-09", "2000-03", "2009-02", "2020-03"]:
        t = pd.Period(cut, "M")
        part = compute(base_features(p.loc[:t]), FINAL)
        for col in ["z", "z_earn", "z_buffett", "fair_value_combined"]:
            a, b = full.loc[t, col], part.loc[t, col]
            assert (np.isnan(a) and np.isnan(b)) or abs(a - b) < 1e-9, (cut, col, a, b)


def test_verdict_bands():
    assert verdict(-2.0) == "極貴"
    assert verdict(-1.0) == "偏貴"
    assert verdict(0.0) == "合理"
    assert verdict(1.0) == "偏便宜"
    assert verdict(2.0) == "便宜"
