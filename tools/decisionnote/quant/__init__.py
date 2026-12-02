"""Quant model (doc 07).

Large caches and intermediate files live OUTSIDE the project folder, in ~/.cache/DecisionNote (override with DECISIONNOTE_CACHE).
Reason: the project sits in an iCloud-synced Desktop; thousands of cache files there get uploaded, evicted and re-downloaded,
which stalls every read. Importing this package redirects the qmodel and classifier caches before those modules load.
"""
import os
from pathlib import Path

CACHE_ROOT = Path(os.environ.get("DECISIONNOTE_CACHE") or Path.home() / ".cache" / "DecisionNote")
for _sub in ("qmodel", "classifier", "quant", "logs"):
    (CACHE_ROOT / _sub).mkdir(parents=True, exist_ok=True)
os.environ.setdefault("QMODEL_CACHE", str(CACHE_ROOT / "qmodel"))

from classifier import data_market as _M  # noqa: E402
from classifier import data_sec as _S  # noqa: E402

_S.CACHE = CACHE_ROOT / "classifier"
_M.CACHE = CACHE_ROOT / "classifier"
