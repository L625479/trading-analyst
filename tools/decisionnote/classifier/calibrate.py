"""用黃金樣本評估與校準門檻。

用法：
    python3 -m classifier.calibrate --eval                 # 只評估預設門檻，列出錯誤
    python3 -m classifier.calibrate --eval --params calibrated
    python3 -m classifier.calibrate                        # 座標下降搜尋 + 10 折交叉驗證，輸出 params_calibrated.yaml 與報告

原則：
- 只有在「交叉驗證準確率」嚴格高於預設值時，才採用校準後的門檻。
- 平手時保留預設值；候選值都限制在有經濟意義的範圍內。
- 黃金樣本只有約 60 檔，而且規則設計時也看過這批樣本，所以這裡的準確率是偏樂觀的上限。
"""
from __future__ import annotations

import argparse
import copy
import json
import random
from collections import defaultdict
from datetime import date
from pathlib import Path

import yaml

from .run import HERE, REPORTS, classify, load_params

# v0.3：第一份保留樣本已在 v0.2 檢討時看過，併入校準池；holdout2 才是樣本外測試
CALIBRATION_POOL = "golden,holdout"
MULTI = {"payout", "visibility", "concentration", "holders", "factor", "driver"}

# 搜尋空間：(參數路徑, 候選值)。候選值都在有經濟意義的範圍內。
SPACE = [
    ("cycle.deep_ebit_dd", [0.4, 0.5, 0.6, 0.7, 0.8]),
    ("cycle.deep_gm_sd", [4, 5, 6, 8, 10]),
    ("cycle.deep_prior_ebit_dd", [0.25, 0.3, 0.4, 0.5]),
    ("cycle.secular_cagr5", [0.10, 0.12, 0.15, 0.18, 0.20]),
    ("cycle.secular_max_down_yrs", [0, 1, 2]),
    ("cycle.defensive_gdp_beta", [0.3, 0.5, 0.8, 1.0]),
    ("cycle.defensive_ebit_dd", [0.15, 0.2, 0.25, 0.3]),
    ("cycle.defensive_prior_ebit_dd", [0.25, 0.35, 0.45, 0.55]),
    ("cycle.cyc_ebit_dd", [0.15, 0.2, 0.25, 0.3]),
    ("cycle.cyc_gdp_beta", [1.0, 1.5, 2.0, 99]),
    ("cycle.cyc_beta_min_dd", [0, 0.05, 0.10, 0.15]),
    ("cycle.ebita_drawdown", [False, True]),
    ("archetype.p2_high_lev_nde", [0, 2.5, 3.0, 3.5, 4.0]),
    ("pricing.oligo_proxy_gm", [0.55, 0.60, 0.65, 0.70]),
    ("pricing.diff_gm", [0.30, 0.35, 0.40, 0.45, 0.50]),
    ("pricing.diff_gm_sd", [3, 4, 5, 6]),
    ("pricing.diff_roic_years", [3, 4, 5]),
    ("pricing.taker_gm_sd", [4, 5, 6, 8]),
    ("pricing.taker_roic", [0.05, 0.08, 0.10]),
    ("cost.heavy_ppe_a", [0.30, 0.35, 0.40, 0.45, 0.50]),
    ("cost.heavy_capex_s", [0.08, 0.10, 0.12, 0.15, 0.20]),
    ("cost.heavy_dol", [3, 5, 99]),
    ("cost.light_ppe_a", [0.10, 0.15, 0.20, 0.25]),
    ("cost.light_capex_s", [0.03, 0.05, 0.07]),
    ("stage.growth_cagr3", [0.15, 0.20, 0.25]),
    ("stage.decline_cagr3", [0.0, -0.03, -0.05, -0.08]),
    ("stage.turn_bad_years", [2, 3]),
    ("capital.z_mode", ["or", "and_icr", "off"]),
    ("capital.distress_icr", [1.0, 1.5, 2.0]),
    ("capital.high_nd_ebitda", [2.0, 2.5, 3.0, 3.5]),
    ("capital.high_icr", [3, 4, 5, 8]),
    ("capital.utility_high_nd_ebitda", [5.5, 6.0, 6.5, 7.0]),
    ("payout.div_yield", [0.015, 0.02, 0.025, 0.03]),
    ("payout.div_payout", [0.25, 0.30, 0.40]),
    ("payout.buyback_cagr", [-0.005, -0.01, -0.015, -0.02]),
    ("payout.dilutive_cagr", [0.02, 0.03, 0.05]),
    ("beta.hbeta", [1.1, 1.2, 1.3, 1.4, 1.5]),
    ("beta.lbeta", [0.6, 0.7, 0.8, 0.9]),
    ("beta.lbeta_r2", [0.1, 0.15, 0.2, 0.25]),
    ("info.opaque_flags", [2, 3]),
    ("info.beneish", [-2.22, -1.78, -1.5]),
    ("liquidity.deep_adv", [5e7, 1e8, 2e8]),
    ("archetype.p2_high_lev_icr", [2, 2.5, 3, 4]),
    ("archetype.p2_turn_excludes_cyclical", [False, True]),
    ("archetype.quality_roic", [0.12, 0.15, 0.20]),
    ("pricing.roic_ex_goodwill", [False, True]),
    ("archetype.p7_before_p6", [False, True]),
    ("archetype.p6_over_secular_mature", [False, True]),
]


def _get(P, path):
    a, b = path.split(".")
    return P[a][b]


def _set(P, path, v):
    a, b = path.split(".")
    P[a][b] = v


def load_golden(set_name: str = "golden"):
    out = {}
    for s in set_name.split(","):
        out.update(yaml.safe_load((HERE / f"{s}_set.yaml").read_text())["tickers"])
    return out


def latest_metrics(set_name: str = "golden"):
    out, names = {}, []
    for s in set_name.split(","):
        files = sorted(REPORTS.glob(f"metrics_{s}_*.json"))
        if not files:
            raise SystemExit(f"找不到 metrics_{s}_*.json，請先執行 python3 -m classifier.run --golden --set {s}")
        out.update(json.loads(files[-1].read_text())["metrics"])
        names.append(files[-1].name)
    return out, " + ".join(names)


def predict(c, dim):
    if dim == "archetype":
        return c["archetype"]["id"]
    if dim == "instrument":
        return c["gates"]["G1_instrument"]
    if dim == "gate_financial":
        return c["gates"]["G2_financial"]
    d = c["dims"].get(dim) or {}
    return set(d.get("labels") or []) if dim in MULTI else d.get("label")


def match(pred, want, dim):
    if dim in MULTI:
        has, lacks = set(want.get("has", [])), set(want.get("lacks", []))
        return has <= pred and not (lacks & pred)
    if isinstance(want, list):
        return pred in want
    return pred == want


def evaluate(metrics, golden, P, tickers=None):
    res = defaultdict(lambda: [0, 0])
    miss = []
    for t, labels in golden.items():
        if tickers is not None and t not in tickers:
            continue
        if t not in metrics:
            continue
        c = classify(metrics[t], P)
        for dim, want in labels.items():
            p = predict(c, dim)
            ok = match(p, want, dim)
            res[dim][0] += int(ok)
            res[dim][1] += 1
            if not ok:
                why = (c["archetype"]["why"] if dim == "archetype" else (c["dims"].get(dim) or {}).get("why")) if dim not in ("instrument", "gate_financial") else ""
                miss.append({"ticker": t, "dim": dim, "want": want, "got": sorted(p) if isinstance(p, set) else p, "why": why})
    return dict(res), miss


def score(res):
    c = sum(v[0] for v in res.values())
    n = sum(v[1] for v in res.values())
    return c / n if n else 0.0


def search(metrics, golden, P0, tickers, passes=2):
    P = copy.deepcopy(P0)
    best = score(evaluate(metrics, golden, P, tickers)[0])
    for _ in range(passes):
        improved = False
        for path, cands in SPACE:
            cur = _get(P, path)
            for v in cands:
                if v == cur:
                    continue
                _set(P, path, v)
                s = score(evaluate(metrics, golden, P, tickers)[0])
                if s > best + 1e-9:
                    best, cur, improved = s, v, True
                else:
                    _set(P, path, cur)
        if not improved:
            break
    return P, best


def cross_validate(metrics, golden, P0, k=10, seed=7):
    names = [t for t in golden if t in metrics]
    random.Random(seed).shuffle(names)
    folds = [names[i::k] for i in range(k)]
    tot_c = tot_n = def_c = def_n = 0
    fold_params = []
    for f in folds:
        train = set(names) - set(f)
        Pf, _ = search(metrics, golden, P0, train)
        fold_params.append(Pf)
        r_cal, _ = evaluate(metrics, golden, Pf, set(f))
        r_def, _ = evaluate(metrics, golden, P0, set(f))
        tot_c += sum(v[0] for v in r_cal.values()); tot_n += sum(v[1] for v in r_cal.values())
        def_c += sum(v[0] for v in r_def.values()); def_n += sum(v[1] for v in r_def.values())
    return def_c / def_n, tot_c / tot_n, fold_params


def stable_changes(P0, fold_params, min_freq=0.7):
    """各折都重新搜尋門檻；只保留在 ≥ min_freq 比例的折中被選到的同一個變更。"""
    out = []
    k = len(fold_params)
    for path, _ in SPACE:
        vals = [_get(Pf, path) for Pf in fold_params]
        changed = [v for v in vals if v != _get(P0, path)]
        if not changed:
            continue
        mode = max(set(map(str, changed)), key=lambda x: sum(str(v) == x for v in changed))
        val = next(v for v in changed if str(v) == mode)
        freq = sum(str(v) == mode for v in vals) / k
        out.append((path, _get(P0, path), val, freq))
    return out


def fmt_table(r0, r1=None):
    lines = ["| 向度 | 樣本數 | 預設門檻 | 校準後 |", "|---|---:|---:|---:|"] if r1 else ["| 向度 | 樣本數 | 準確率 |", "|---|---:|---:|"]
    for dim in sorted(r0, key=lambda d: -r0[d][1]):
        c0, n = r0[dim]
        if r1:
            c1 = r1[dim][0]
            lines.append(f"| {dim} | {n} | {c0/n:.0%} ({c0}) | {c1/n:.0%} ({c1}) |")
        else:
            lines.append(f"| {dim} | {n} | {c0/n:.0%} ({c0}) |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", action="store_true")
    ap.add_argument("--params", default="default")
    ap.add_argument("--set", default=CALIBRATION_POOL, help="--eval 時可用 holdout2 做樣本外測試")
    a = ap.parse_args(argv)
    if a.set != CALIBRATION_POOL and not a.eval:
        raise SystemExit("保留樣本只能用 --eval 評估，不能拿來校準")
    metrics, src = latest_metrics(a.set)
    golden = load_golden(a.set)
    P0 = load_params(a.params)
    r0, miss0 = evaluate(metrics, golden, P0)
    if a.eval:
        print(f"資料：{src}｜門檻：{a.params}｜整體準確率 {score(r0):.1%}")
        print(fmt_table(r0))
        print("\n錯誤：")
        for x in miss0:
            print(f"  {x['ticker']:6s} {x['dim']:13s} 應為 {x['want']}  得到 {x['got']}  ｜ {x['why']}")
        return
    P0 = load_params("default")
    r0, miss0 = evaluate(metrics, golden, P0)
    Pc, s_in = search(metrics, golden, P0, None)
    r1, miss1 = evaluate(metrics, golden, Pc)
    cv_def, cv_cal, fold_params = cross_validate(metrics, golden, P0)
    changes = [(p, _get(P0, p), _get(Pc, p)) for p, _ in SPACE if _get(P0, p) != _get(Pc, p)]
    freq = stable_changes(P0, fold_params)
    Ps = copy.deepcopy(P0)
    for path, _, val, fq in freq:
        if fq >= 0.7:
            _set(Ps, path, val)
    rs, miss_s = evaluate(metrics, golden, Ps)
    adopt = cv_cal > cv_def + 1e-9
    out = Ps if adopt else P0
    r1, miss1 = rs, miss_s
    header = (f"# 由 calibrate.py 於 {date.today().isoformat()} 產生；資料 {src}\n"
              f"# 交叉驗證：預設 {cv_def:.1%} → 校準 {cv_cal:.1%}；{'採用' if adopt else '未採用（交叉驗證沒有改善）'}\n")
    (HERE / "params_calibrated.yaml").write_text(header + yaml.safe_dump(out, allow_unicode=True, sort_keys=False))
    r_full, _ = evaluate(metrics, golden, Pc)
    rep = [f"# 校準報告（{date.today().isoformat()}）", "",
           f"- 資料：`{src}`，黃金樣本 {len(golden)} 檔，共 {sum(v[1] for v in r0.values())} 個標籤",
           f"- 樣本內準確率：預設 {score(r0):.1%} → 全樣本搜尋 {score(r_full):.1%}（偏樂觀，僅供參考）",
           f"- 10 折交叉驗證準確率：預設 {cv_def:.1%} → 校準 {cv_cal:.1%}",
           f"- 穩定子集（≥7/10 折都選到的變更）樣本內準確率：{score(rs):.1%}",
           f"- 結論：{'採用穩定子集的門檻（params_calibrated.yaml）' if adopt else '交叉驗證沒有改善，維持預設門檻'}", "",
           "## 各向度準確率（樣本內，預設 vs 採用的穩定子集）", "", fmt_table(r0, r1), "", "## 門檻變更", ""]
    rep += ["全樣本搜尋選出的變更：", ""]
    rep += [f"- `{p}`：{v0} → {v1}" for p, v0, v1 in changes] or ["- 無"]
    rep += ["", "交叉驗證各折的選擇頻率（≥70% 才採用）：", "", "| 參數 | 預設 | 最常被選的值 | 被選比例 | 採用 |", "|---|---|---|---:|---|"]
    rep += [f"| `{p}` | {v0} | {v} | {fq:.0%} | {'是' if fq >= 0.7 else '否'} |" for p, v0, v, fq in sorted(freq, key=lambda x: -x[3])]
    rep += ["", "## 採用門檻後仍錯誤的標籤", "", "| 代號 | 向度 | 應為 | 得到 | 規則理由 |", "|---|---|---|---|---|"]
    rep += [f"| {x['ticker']} | {x['dim']} | {x['want']} | {x['got']} | {x['why']} |" for x in miss1]
    (REPORTS / "calibration_report.md").write_text("\n".join(rep) + "\n")
    print("\n".join(rep[:12]))
    print(f"\n門檻變更 {len(changes)} 項；報告：classifier/reports/calibration_report.md")


if __name__ == "__main__":
    main()
