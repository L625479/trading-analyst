"""Does concentration change the answer? Random portfolios of 4 (~25-30% each, the R4 cap), 8 and 15 names."""
import pickle
from pathlib import Path

import pandas as pd

from oos_checks import CFGS
from study import bootstrap_portfolios, entry_grid, port_stats, run

HERE = Path(__file__).parent

if __name__ == "__main__":
    p = pickle.load(open(HERE / "data" / "panel_pit.pkl", "rb"))
    E = entry_grid(p)
    out = []
    for c in CFGS:
        V = run(p, c, E)["V"]
        for size in (4, 8, 15):
            out.append({"names": size, "label": c.label(), **port_stats(bootstrap_portfolios(V, size=size, draws=300))})
    df = pd.DataFrame(out).sort_values(["names", "label"])
    df.to_csv(HERE / "results" / "size_check.csv", index=False)
    print(df.round(4).to_string(index=False))
