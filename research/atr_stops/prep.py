"""Build aligned panels once (stocks from 1997, ETFs from 1997, S&P 500 index from 1962) and cache them."""
import pickle
from pathlib import Path

import pandas as pd

from study import build_panel

D = Path(__file__).parent / "data"
if __name__ == "__main__":
    index = pd.read_pickle(D / "index.pkl")
    stocks = pd.read_pickle(D / "stocks.pkl")
    etfs = pd.read_pickle(D / "etfs.pkl")
    pickle.dump(build_panel(stocks, index), open(D / "panel_stocks.pkl", "wb"))
    pickle.dump(build_panel(etfs, index), open(D / "panel_etfs.pkl", "wb"))
    spx = {"^GSPC": index["^GSPC"].loc["1962-01-01":]}
    pickle.dump(build_panel(spx, index, start="1962-01-01"), open(D / "panel_spx.pkl", "wb"))
    print({k: len(v) for k, v in [("stocks", stocks), ("etfs", etfs)]})
