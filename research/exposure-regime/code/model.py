"""Market-phase classifier and exposure map.

One function, `classify(panel, params)`, turns the monthly panel (data.py) into a phase label and a
target total exposure for every month. The same logic is used by the backtests and by the live
report (scripts/regime.py), so what was tested is what runs.

Phases (checked in this order; the first that matches wins):

  BEAR        熊市        trend broken AND (economy deteriorating OR credit/financial stress)
  CORRECTION  修正        trend broken, economy and credit still fine
  RECOVERY    復甦        trend intact and the index was >=20% below its 52-week high within the last N months
  LATE        過熱晚期    trend intact, valuation in the top band AND >=k macro pressure signals
  EXPANSION   擴張        trend intact, everything else

Trend      = month-end close vs its 10-month average (with an optional % buffer to cut whipsaw)
Economy    = unemployment rate above its own 12-month average (rising), or Sahm-type rise >= 0.3,
             or initial claims (3m avg) up >= 15% y/y
Stress     = NFCI up >= 0.15 in 3 months, or Baa-Treasury spread >= 0.5pp above its 12-month low
Pressure   = count of: curve (10y - 3m) inverted in the last 12 months, Fed funds +1pp in 12 months,
             CPI y/y accelerating >= 1pp, oil +40% y/y, building permits -15% y/y, SLOOS > 20
Valuation  = percentile of the chosen valuation measure (default CAPE, expanding history)
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

import numpy as np
import pandas as pd

PHASES = ["EXPANSION", "LATE", "CORRECTION", "BEAR", "RECOVERY"]
PHASE_ZH = {
    "EXPANSION": "擴張",
    "LATE": "過熱晚期",
    "CORRECTION": "修正",
    "BEAR": "熊市",
    "RECOVERY": "復甦",
}


@dataclass
class Params:
    # exposures (0..1) per phase
    w_expansion: float = 1.0
    w_late: float = 0.8
    w_correction: float = 0.6
    w_correction_hival: float = 0.6   # CORRECTION when valuation is in the top band ("fuel")
    w_correction_vhival: float = 0.6  # CORRECTION when valuation is above val_very_hi (very expensive)
    w_bear: float = 0.2
    w_recovery: float = 1.0
    # trend
    trend_buffer: float = 0.0          # require close < sma10m*(1-buffer) to call the trend broken
    # valuation
    val_col: str = "cape_pct"
    val_hi: float = 0.90
    val_very_hi: float = float("inf")  # second, stricter valuation band (inf = not used)
    # pressure
    pressure_k: int = 2
    # economy / stress definitions
    econ_unrate_ma: bool = True
    econ_unrate_th: float = 0.0        # unemployment must exceed its 12m average by more than this (pp)
    econ_claims: bool = True
    econ_sahm: bool = True
    stress_nfci: bool = True
    stress_baa: bool = True
    baa_widen: float = 0.5
    # recovery window
    recovery_dd: float = -0.20
    recovery_months: int = 12
    # optional: extra trim when valuation is extreme even without pressure
    val_extreme: float = float("inf")  # inf disables (scale depends on val_col)
    w_val_extreme: float = 0.9
    # optional: capitulation step-up inside BEAR (deep drawdown + Fed already cutting)
    capit_dd: float = -1.0             # <= -1 disables (e.g. -0.30)
    capit_cut: float = 1.0             # policy rate at least this far below its 12m high
    w_capit: float = 0.5

    def as_dict(self):
        return asdict(self)


def flags(p: pd.DataFrame, prm: Params) -> pd.DataFrame:
    f = pd.DataFrame(index=p.index)
    if "trend_ok" in p:  # precomputed (e.g. daily 200-day rule with hysteresis, see bt_daily.py)
        f["trend_ok"] = p["trend_ok"].astype(bool)
    else:
        f["trend_ok"] = p["px"] >= p["sma10m"] * (1 - prm.trend_buffer)
    econ = pd.Series(False, index=p.index)
    if prm.econ_unrate_ma:
        econ |= p["unrate_vs_12m_ma"].fillna(-1) > prm.econ_unrate_th
    if prm.econ_sahm:
        econ |= p["sahm_like"].fillna(0) >= 0.3
    if prm.econ_claims:
        econ |= p["icsa_yoy"].fillna(0) >= 0.15
    f["econ_bad"] = econ
    stress = pd.Series(False, index=p.index)
    if prm.stress_nfci:
        stress |= p["nfci_chg3"].fillna(0) >= 0.15
    if prm.stress_baa:
        stress |= p["baa_spread_off_min12"].fillna(0) >= prm.baa_widen
    f["stress"] = stress
    pr = pd.DataFrame(
        {
            "curve_inv12": p["curve_min12"] < 0,
            "fed_hike": p["policy_chg12"] >= 1.0,
            "cpi_accel": p["cpi_accel12"] >= 0.01,
            "oil_spike": p["oil_yoy"] > 0.40,
            "permits_fall": p["permit_yoy"] < -0.15,
            "sloos_tight": p["sloos"] > 20,
        }
    ).fillna(False)
    f = f.join(pr)
    f["pressure"] = pr.sum(axis=1)
    f["val"] = p[prm.val_col]
    f["val_hi"] = f["val"].fillna(0) >= prm.val_hi
    # recent deep drawdown (for RECOVERY)
    deep = (p["dd_52w"] <= prm.recovery_dd).astype(int)
    f["recent_deep_dd"] = deep.rolling(prm.recovery_months, min_periods=1).max().astype(bool)
    f["capit"] = (p["dd_ath"] <= prm.capit_dd) & (p["policy_off_hi12"] <= -prm.capit_cut)
    return f


def classify(p: pd.DataFrame, prm: Params | None = None) -> pd.DataFrame:
    prm = prm or Params()
    f = flags(p, prm)
    phase = np.where(
        ~f["trend_ok"] & (f["econ_bad"] | f["stress"]),
        "BEAR",
        np.where(
            ~f["trend_ok"],
            "CORRECTION",
            np.where(
                f["recent_deep_dd"],
                "RECOVERY",
                np.where(f["val_hi"] & (f["pressure"] >= prm.pressure_k), "LATE", "EXPANSION"),
            ),
        ),
    )
    f["phase"] = phase
    wmap = {
        "EXPANSION": prm.w_expansion,
        "LATE": prm.w_late,
        "CORRECTION": prm.w_correction,
        "BEAR": prm.w_bear,
        "RECOVERY": prm.w_recovery,
    }
    w = f["phase"].map(wmap).astype(float)
    w = w.where(~((f["phase"] == "CORRECTION") & f["val_hi"]), prm.w_correction_hival)
    vvh = f["val"].fillna(-np.inf) >= prm.val_very_hi
    w = w.where(~((f["phase"] == "CORRECTION") & vvh), prm.w_correction_vhival)
    # valuation-extreme trim applies only to trend-intact, non-recovery phases
    ext = (f["val"].fillna(0) >= prm.val_extreme) & f["phase"].isin(["EXPANSION"])
    w = w.where(~ext, np.minimum(w, prm.w_val_extreme))
    # capitulation step-up inside BEAR
    cap = f["capit"] & (f["phase"] == "BEAR")
    w = w.where(~cap, np.maximum(w, prm.w_capit))
    f["exposure"] = w
    # months without trend data -> fully invested (warm-up)
    f.loc[p["sma10m"].isna(), "exposure"] = 1.0
    return f
