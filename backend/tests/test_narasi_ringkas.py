"""Opsi VANNA_NARRATIVE_BRIEF menambah instruksi narasi singkat ke prompt, bukan mengubah data."""
import sys
from pathlib import Path

from app.core.config import Settings, settings

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bypass_deterministik_native import _jalankan  # noqa: E402


def _system(permintaan):
    return " ".join(str(getattr(r, "system_prompt", "") or "") for r in permintaan)


def test_bawaan_mati():
    assert Settings.model_fields["vanna_narrative_brief"].default is False


def test_instruksi_hanya_ada_bila_opsi_menyala(monkeypatch):
    monkeypatch.setattr(settings, "vanna_narrative_brief", False, raising=False)
    _, mati = _jalankan(monkeypatch, native=True, bypass=False)
    assert "PANJANG RINGKASAN" not in _system(mati)
    monkeypatch.setattr(settings, "vanna_narrative_brief", True, raising=False)
    hasil, nyala = _jalankan(monkeypatch, native=True, bypass=False)
    assert "PANJANG RINGKASAN" in _system(nyala)
    assert "jangan membacakan ulang" in _system(nyala)
    # Data dan SQL tidak berubah oleh opsi ini.
    assert hasil["sql_final_baris"] == [{"jumlah_unit": 350}]
