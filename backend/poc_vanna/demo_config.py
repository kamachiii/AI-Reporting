"""Alias untuk harness/demo POC: modul ini pindah ke app/services/agen/jawaban_agen.py (fase 2).

Mengimpor `demo_config` dari poc_vanna mengembalikan objek modul yang sama dengan
`app.services.agen.jawaban_agen`, jadi patch dan state tetap satu.
"""
import sys
from pathlib import Path

_BACKEND = str(Path(__file__).resolve().parents[1])
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from app.services.agen import jawaban_agen as _modul  # noqa: E402

sys.modules[__name__] = _modul
