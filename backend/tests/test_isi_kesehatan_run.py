"""Skrip isi-ulang status kesehatan: penilaian yang sama dengan penyimpanan run baru."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "isi_kesehatan_run", Path(__file__).resolve().parents[1] / "scripts" / "isi_kesehatan_run.py")
modul = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modul)

OK = {"status": "persis"}
TEKNIS = {"status": "gagal", "alasan": "Layanan AI gagal memproses permintaan."}


def test_hitung_pembaruan_menilai_dan_melewati_detail_kosong_atau_bukan_daftar():
    baris = [
        {"id": 1, "detail": [OK] * 38},
        {"id": 2, "detail": json.dumps([OK] * 10 + [TEKNIS] * 20)},
        {"id": 3, "detail": []},
        {"id": 4, "detail": {"bukan": "daftar"}},
    ]
    assert modul.hitung_pembaruan(baris) == [(1, "sah"), (2, "tidak_sah")]
