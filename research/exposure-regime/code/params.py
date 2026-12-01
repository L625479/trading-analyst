"""The chosen parameter set (single source of truth for the backtests and scripts/regime.py)."""
from model import Params

FINAL = Params(
    w_expansion=1.0, w_late=0.8, w_correction=1.0, w_correction_hival=0.3, w_bear=0.0, w_recovery=1.0,
    val_col="cape_pct", val_hi=0.90, pressure_k=2,
    econ_unrate_ma=True, econ_unrate_th=0.1, econ_claims=False, econ_sahm=False,
    stress_nfci=False, stress_baa=True, baa_widen=1.5,
    recovery_dd=-0.20, recovery_months=12,
)
# daily trend implementation: exit after 3 closes >1% below the 200-day average, re-enter on a close >1% above
DAILY_BANDS = dict(exit_band=0.01, entry_band=0.01, confirm_days=3)
