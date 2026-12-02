"""Figures for the report (static PNG, light theme)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

from bt import ROOT, load_panel, run
from final import FINAL, strategies
from model import PHASE_ZH, PHASES, classify

for f in font_manager.findSystemFonts():
    if "wqy-zenhei" in f.lower():
        font_manager.fontManager.addfont(f)
        plt.rcParams["font.family"] = "WenQuanYi Zen Hei"
        break
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.edgecolor": "#999999",
                     "axes.labelcolor": "#444444", "xtick.color": "#666666", "ytick.color": "#666666",
                     "font.size": 10})
FIG = ROOT / "figs"
C_MODEL, C_BH, C_GTT = "#257de0", "#8c8c8c", "#f47230"
PHASE_C = {"EXPANSION": "#257de0", "LATE": "#f2a600", "CORRECTION": "#f47230", "BEAR": "#6a4ce2", "RECOVERY": "#00b894"}


def main():
    FIG.mkdir(exist_ok=True)
    p = load_panel()
    S = strategies(p)
    bts = {k: run(p, w).loc["1950":] for k, w in S.items()}
    names = {"本研究：五階段模型": ("五階段模型", C_MODEL, 2.0), "買進持有 BH": ("買進持有", C_BH, 1.6), "趨勢+失業率 GTT": ("趨勢+失業率（GTT）", C_GTT, 1.2)}

    # 1) growth of $1 and drawdowns
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 7.5), sharex=True, gridspec_kw={"height_ratios": [3, 1.6]})
    for k, (lab, c, lw) in names.items():
        eq = (1 + bts[k]["r"]).cumprod()
        a1.plot(eq.index, eq, color=c, lw=lw, label=lab)
        dy = {"五階段模型": 8, "趨勢+失業率（GTT）": -6, "買進持有": 0}[lab]
        a1.annotate(f"{lab} {eq.iloc[-1]:,.0f}x", (eq.index[-1], eq.iloc[-1]), xytext=(4, dy), textcoords="offset points",
                    fontsize=9, color="#333333", va="center")
        dd = eq / eq.cummax() - 1
        if k != "趨勢+失業率 GTT":
            a2.plot(dd.index, dd * 100, color=c, lw=1.2 if k.startswith("買") else 1.6, label=lab)
    a1.set_yscale("log"); a1.set_ylabel("1 美元成長（對數，含股息）")
    a1.set_title("1950–2026：五階段曝險模型 vs 買進持有（月底決策、扣 10bp 交易成本）", loc="left", fontsize=11)
    a1.legend(loc="upper left", frameon=False)
    a2.set_ylabel("回撤 %"); a2.legend(loc="lower left", frameon=False, ncol=2)
    a2.axvline(pd.Timestamp("1990-01-01"), color="#666666", lw=0.8, ls="--")
    a1.axvline(pd.Timestamp("1990-01-01"), color="#666666", lw=0.8, ls="--")
    a1.text(pd.Timestamp("1990-06-01"), a1.get_ylim()[0] * 1.5, "← 參數訓練期 ｜ 樣本外 →", fontsize=9, color="#555555")
    a1.set_xlim(pd.Timestamp("1950-01-01"), pd.Timestamp("2036-01-01"))
    fig.tight_layout(); fig.savefig(FIG / "fig1_equity_drawdown.png", dpi=150); plt.close(fig)

    # 2) phases + exposure 1995-2026
    f = classify(p, FINAL).loc["1995":]
    px = p["px"].loc["1995":]
    fig, (b1, b2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True, gridspec_kw={"height_ratios": [3, 1.2]})
    b1.plot(px.index, px, color="#333333", lw=1.2, label="S&P 500")
    b1.plot(px.index, p["sma10m"].loc["1995":], color="#999999", lw=1.0, ls="--", label="10 月均線")
    b1.set_yscale("log")
    ymin, ymax = px.min() * 0.85, px.max() * 1.1
    for ph in PHASES:
        mask = (f["phase"] == ph).values
        b1.fill_between(px.index, ymin, ymax, where=mask, step="post", color=PHASE_C[ph], alpha=0.16, lw=0,
                        label=f"{PHASE_ZH[ph]}")
    b1.set_ylim(ymin, ymax)
    b1.legend(loc="upper left", frameon=False, ncol=4, fontsize=9)
    b1.set_title("1995–2026：模型判定的市場階段（底色）與建議總曝險", loc="left", fontsize=11)
    b2.step(f.index, f["exposure"] * 100, where="post", color=C_MODEL, lw=1.6)
    b2.set_ylabel("總曝險 %"); b2.set_ylim(-5, 105)
    fig.tight_layout(); fig.savefig(FIG / "fig2_phases_exposure.png", dpi=150); plt.close(fig)

    # 3) robustness: valuation sweep, OOS CAGR vs MaxDD for every grid point
    g = pd.read_csv(ROOT / "output" / "grid_results.csv")
    fig, ax = plt.subplots(figsize=(7.5, 5))
    ax.scatter(g["A_OOS_MaxDD"] * 100, g["A_OOS_CAGR"] * 100, s=8, color=C_MODEL, alpha=0.25, lw=0, label="初版結構下 5,184 組參數（CAPE，樣本外）")
    ax.scatter([-51.0], [10.7], s=60, color=C_BH, label="買進持有", zorder=3)
    from bt import metrics
    from params import CAPE_V1
    for prm, lab, mk in [(FINAL, "定案（AFV、修正期 60%/30%）", "D"), (CAPE_V1, "初版（CAPE、修正期 30%）", "s")]:
        m = metrics(run(p, classify(p, prm)["exposure"]), "1990", "2026")
        ax.scatter([m["MaxDD"] * 100], [m["CAGR"] * 100], s=70, color=C_GTT if mk == "D" else "#6a4ce2", marker=mk, label=lab, zorder=3)
    ax.axhline(10.7, color=C_BH, lw=0.8, ls="--")
    ax.text(-50.5, 10.78, "買進持有年化 10.7%", fontsize=9, color="#555555")
    ax.set_xlabel("樣本外最大回撤 %（1990–2026）"); ax.set_ylabel("樣本外年化報酬 %")
    ax.set_title("參數掃描：每一組的回撤都比買進持有小一半以上", loc="left", fontsize=11)
    ax.legend(frameon=False, loc="lower left")
    fig.tight_layout(); fig.savefig(FIG / "fig3_grid_oos.png", dpi=150); plt.close(fig)
    print("ok")


if __name__ == "__main__":
    main()
