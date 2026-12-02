"""Alias untuk harness/demo POC: modul ini pindah ke app/services/agen/kb_injector_tool.py (fase 2).

Mengimpor `kb_injector_tool` dari poc_vanna mengembalikan objek modul yang sama dengan
`app.services.agen.kb_injector_tool`, jadi patch dan state tetap satu.
"""
import sys
from pathlib import Path

_BACKEND = str(Path(__file__).resolve().parents[1])
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from app.services.agen import kb_injector_tool as _modul  # noqa: E402

sys.modules[__name__] = _modul
