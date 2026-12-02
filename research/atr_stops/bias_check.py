"""How much does survivorship bias change the answer? Same configs, same 2007+ entry dates:
point-in-time universe (incl. former members) vs today's members only."""
import pickle
from pathlib import Path

import pandas as pd

from study import Config, bootstrap_portfolios, entry_grid, port_stats, run

HERE = Path(__file__).parent
CFGS = [Config(), Config("trail_ratchet", 10, 14, "close", 2), Config("trail_ratchet", 6, 14, "close", 2),
        Config("trail_pct", 0.2, 14, "close", 2), Config("fixed_atr", 3, 14, "close", 0)]


def main():
    rows = []
    for name in ("pit", "naive07"):
        p = pickle.load(open(HERE / "data" / f"panel_{name}.pkl", "rb"))
        E = entry_grid(p)
        for c in CFGS:
            r = run(p, c, E)
            s = port_stats(bootstrap_portfolios(r["V"]))
            s.update(universe=name, label=c.label())
            rows.append(s)
    df = pd.DataFrame(rows)
    df.to_csv(HERE / "results" / "bias_check.csv", index=False)
    print(df.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
