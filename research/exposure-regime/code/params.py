"""The chosen parameter set (single source of truth for the backtests and scripts/regime.py).

2026-12-02: valuation input switched from CAPE percentile to the AFV z-score of the R2 valuation
model (user decision), and the CORRECTION exposure split into two valuation bands after the
re-simulation in correction_sweep.py (user asked whether 30% was too low).
"""
from model import Params

FINAL = Params(
    w_expansion=1.0, w_late=0.8, w_correction=1.0, w_bear=0.0, w_recovery=1.0,
    # valuation = AFV (higher afv_neg_z = more expensive): expensive band z <= -0.75, very expensive z <= -1.5
    val_col="afv_neg_z", val_hi=0.75, val_very_hi=1.5,
    w_correction_hival=0.6,   # CORRECTION + AFV expensive (-1.5 < z <= -0.75)
    w_correction_vhival=0.3,  # CORRECTION + AFV very expensive (z <= -1.5)
    pressure_k=2,
    econ_unrate_ma=True, econ_unrate_th=0.1, econ_claims=False, econ_sahm=False,
    stress_nfci=False, stress_baa=True, baa_widen=1.5,
    recovery_dd=-0.20, recovery_months=12,
)
# The first version (2026-12-01, PR #2 first commit): CAPE expanding percentile >= 90% and 30% in CORRECTION.
CAPE_V1 = Params(**{**FINAL.as_dict(), "val_col": "cape_pct", "val_hi": 0.90, "val_very_hi": float("inf"),
                    "w_correction_hival": 0.3, "w_correction_vhival": 0.3})
# daily trend implementation: exit after 3 closes >1% below the 200-day average, re-enter on a close >1% above
DAILY_BANDS = dict(exit_band=0.01, entry_band=0.01, confirm_days=3)
