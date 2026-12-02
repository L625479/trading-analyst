import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research" / "exposure-regime" / "code"))

from model import Params, classify  # noqa: E402


def _panel(n=40):
    idx = pd.date_range("2000-01-31", periods=n, freq="ME")
    p = pd.DataFrame(index=idx)
    p["px"] = 100.0
    p["sma10m"] = 95.0
    p["dd_52w"] = -0.05
    p["dd_ath"] = -0.05
    p["unrate_vs_12m_ma"] = -0.2
    p["sahm_like"] = 0.0
    p["icsa_yoy"] = 0.0
    p["nfci_chg3"] = 0.0
    p["baa_spread_off_min12"] = 0.0
    p["curve_min12"] = 1.0
    p["policy_chg12"] = 0.0
    p["cpi_accel12"] = 0.0
    p["oil_yoy"] = 0.0
    p["permit_yoy"] = 0.0
    p["sloos"] = 0.0
    p["policy_off_hi12"] = 0.0
    p["cape_pct"] = 0.5
    p["afv_neg_z"] = 0.0  # AFV z = 0 (fair); higher afv_neg_z = more expensive
    return p


PRM = Params(w_late=0.8, w_correction=1.0, w_correction_hival=0.3, w_bear=0.0, econ_unrate_th=0.1,
             econ_claims=False, econ_sahm=False, stress_nfci=False, stress_baa=True, baa_widen=1.5,
             val_col="cape_pct", val_hi=0.90)


def test_expansion_and_late():
    p = _panel()
    f = classify(p, PRM)
    assert (f["phase"] == "EXPANSION").all() and (f["exposure"] == 1.0).all()
    p["cape_pct"] = 0.95
    p["oil_yoy"] = 0.5
    p["cpi_accel12"] = 0.02
    f = classify(p, PRM)
    assert f["phase"].iloc[-1] == "LATE" and f["exposure"].iloc[-1] == 0.8
    p["oil_yoy"] = 0.0  # only one pressure signal: valuation alone does not cut
    assert classify(p, PRM)["exposure"].iloc[-1] == 1.0


def test_correction_depends_on_valuation_and_bear():
    p = _panel()
    p.loc[p.index[-1], "px"] = 90.0
    f = classify(p, PRM)
    assert f["phase"].iloc[-1] == "CORRECTION" and f["exposure"].iloc[-1] == 1.0
    p["cape_pct"] = 0.95
    assert classify(p, PRM)["exposure"].iloc[-1] == 0.3
    p.loc[p.index[-1], "unrate_vs_12m_ma"] = 0.3
    f = classify(p, PRM)
    assert f["phase"].iloc[-1] == "BEAR" and f["exposure"].iloc[-1] == 0.0


def test_final_params_afv_tiers():
    """Live parameters: AFV expensive -> 60% in a correction, very expensive -> 30%."""
    from params import FINAL

    p = _panel()
    p.loc[p.index[-1], "px"] = 90.0
    assert classify(p, FINAL)["exposure"].iloc[-1] == 1.0
    p["afv_neg_z"] = 1.0  # z = -1.0: expensive
    f = classify(p, FINAL)
    assert f["phase"].iloc[-1] == "CORRECTION" and f["exposure"].iloc[-1] == 0.6
    p["afv_neg_z"] = 1.6  # z = -1.6: very expensive
    assert classify(p, FINAL)["exposure"].iloc[-1] == 0.3
    p["cape_pct"] = 0.99  # CAPE no longer drives the decision
    p["afv_neg_z"] = 0.0
    assert classify(p, FINAL)["exposure"].iloc[-1] == 1.0


def test_recovery_after_deep_drawdown():
    p = _panel()
    p.loc[p.index[-5], "dd_52w"] = -0.25
    p["cape_pct"] = 0.95
    p["oil_yoy"] = 0.5
    p["cpi_accel12"] = 0.02
    f = classify(p, PRM)
    assert f["phase"].iloc[-1] == "RECOVERY" and f["exposure"].iloc[-1] == 1.0


def test_regime_script_offline(tmp_path=None):
    """scripts/regime.py works from the committed research data alone (no network)."""
    tmp = tempfile.mkdtemp()
    os.environ["REGIME_CACHE"] = tmp
    sys.path.insert(0, str(ROOT / "scripts"))
    import importlib

    import data as rdata

    rdata.OVERRIDE = Path(tmp)
    regime = importlib.import_module("regime")
    errors = []
    metrics, section = regime.compute(errors)
    assert 0.0 <= metrics["regime.exposure"] <= 1.0
    assert metrics["regime.phase_code"] in {1, 2, 3, 4, 5}
    assert section["phase"] in {"EXPANSION", "LATE", "CORRECTION", "BEAR", "RECOVERY"}
    assert all(k.startswith("regime.") for k in metrics)
    assert "regime.afv_z" in metrics and "regime.val_very_hi" in metrics
