#!/bin/zsh
# 依序：補抓完整申報清單 → 時點正確類型 → 回測面板
cd "$(dirname $0)/.."
python3 -c "
from qmodel import pit, factors as F
from classifier import data_sec as S
for i,(t,_) in enumerate(pit.universe()):
    cik=S.ticker_to_cik(t)
    if cik:
        try: F.filings_full(cik)
        except Exception as e: print('ERR',t,e)
    if i%100==0: print('filings',i,flush=True)
" && python3 -m qmodel.archetype_pit && python3 -m qmodel.backtest build && echo PIPELINE_DONE
