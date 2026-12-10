"""Korpus gerbang: kandidat jalur lama dibuang, acuan kosong/nol tidak memberi label benar (fase 5, 10 Des 2026)."""
import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "korpus_gerbang", Path(__file__).resolve().parents[1] / "scripts" / "korpus_gerbang.py")
kg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kg)

EKSPANSI = ("SELECT SUM(d.grandtotal) AS nilai FROM (SELECT * FROM (SELECT srvt_faktur.nomor AS nomor, "
            "srvt_faktur.tanggal AS tanggal FROM srvt_faktur) AS d WHERE COALESCE(d.batal, FALSE) = FALSE) AS d")


@pytest.mark.parametrize("sql, lama", [
    (EKSPANSI, True),
    ("SELECT SUM(grandtotal) FROM srvt_faktur WHERE tanggal >= '2025-01-01'", False),
    ("SELECT * FROM (SELECT nomor, SUM(x) AS s FROM t GROUP BY nomor) a", False),
])
def test_jalur_ekspansi_lama_dikenali(sql, lama):
    assert kg.jalur_lama(sql) is lama


def test_kandidat_jalur_lama_dilewati():
    baris = [{"id": 1, "prompt_text": "q", "ai_json_filter": {"sql_attempts": [{"sql": EKSPANSI}, {"sql": "SELECT 1"}]}}]
    assert [k["sql"] for k in kg.kandidat_dari_audit(baris)] == ["SELECT 1"]


@pytest.mark.parametrize("baris, tak", [
    ([], True),
    ([[0, None]], True),
    ([["0", 0.0]], True),
    ([[0, 5]], False),
    ([[2030, 0]], False),          # label periode bukan nol: hasilnya masih membedakan
    ([[0], [0]], False),           # beberapa baris: bentuk hasil tetap membedakan
])
def test_acuan_kosong_atau_nol_tidak_membedakan(baris, tak):
    assert kg.acuan_tak_membedakan(baris) is tak
