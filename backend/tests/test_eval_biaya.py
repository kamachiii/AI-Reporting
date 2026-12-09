"""Regresi biaya eval: panggilan AI, token, dan waktu dibanding run dengan kasus yang sama (eval #1025/#1026)."""
import asyncio

import pytest

from app.services import eval_biaya as eb

pytestmark = pytest.mark.contract


def _kasus(i, panggilan, token, durasi=8.0):
    return {"id": i, "llm_calls": panggilan, "llm_tokens": token, "durasi_s": durasi, "status": "semantik"}


DULU = [_kasus(1, 1, 23000), _kasus(2, 1, 24000), _kasus(3, 2, 48000)]


def test_kenaikan_panggilan_ai_dan_token_ditandai_naik():
    sekarang = [_kasus(1, 2, 55000), _kasus(2, 2, 55000), _kasus(3, 2, 56000)]
    hasil = eb.banding_biaya(sekarang, DULU)
    assert hasil["status"] == "naik" and set(hasil["naik"]) == {"panggilan_ai", "token"}
    assert hasil["perubahan_persen"]["panggilan_ai"] == 50 and hasil["kasus_sama"] == 3
    teks = eb.teks_banding(hasil, 1010)
    assert teks[0].startswith("biaya vs run #1010 (3 kasus sama)") and teks[1].startswith("PERINGATAN BIAYA")


def test_variasi_kecil_wajar_dan_hanya_kasus_yang_sama_dibandingkan():
    sekarang = [_kasus(1, 1, 25000), _kasus(2, 1, 24000), _kasus(3, 2, 49000), _kasus(99, 5, 900000)]
    hasil = eb.banding_biaya(sekarang, DULU)
    assert hasil["status"] == "wajar" and hasil["kasus_sama"] == 3 and hasil["sekarang"]["kasus"] == 3


def test_tanpa_pembanding_atau_tanpa_angka():
    assert eb.banding_biaya(DULU, None)["status"] == "tanpa_pembanding"
    assert eb.banding_biaya(DULU, [_kasus(7, 1, 1)])["status"] == "tanpa_pembanding"
    tanpa_angka = [{"id": 1}, {"id": 2}]
    assert eb.banding_biaya(tanpa_angka, DULU)["perubahan_persen"] == {}
    assert eb.teks_banding(eb.banding_biaya(DULU, None), None)[0].startswith("biaya: belum ada run pembanding")


class _Pool:
    def __init__(self, baris):
        self.baris, self.args = baris, None

    async def fetch(self, sql, *args):
        self.args = (sql, args)
        return self.baris


def test_pembanding_adalah_run_sah_terakhir_dengan_himpunan_kasus_sama():
    pool = _Pool([{"id": 1020, "detail": [{"id": 1}, {"id": 2}, {"id": 4}]},
                  {"id": 1010, "detail": '[{"id": 2}, {"id": 1}, {"id": 3}]'}])
    run, detail = asyncio.run(eb.ambil_pembanding(pool, 3, DULU, 1026))
    assert run == 1010 and len(detail) == 3
    sql, args = pool.args
    assert "kesehatan" in sql and args == (3, 1026, 3)
    assert asyncio.run(eb.ambil_pembanding(_Pool([]), 3, DULU, 1026)) == (None, None)
    assert asyncio.run(eb.ambil_pembanding(_Pool([]), 3, [], 1026)) == (None, None)


NYALA = {"katalog": True, "model": "9Router/free-use"}
MATI = {"katalog": False, "model": "9Router/free-use"}


def _dengan(detail, konfigurasi):
    return [{**c, "konfigurasi": konfigurasi} for c in detail]


def test_ukur_dari_audit_mencatat_katalog_dan_model():
    audit = {"provider": "9Router", "model": "free-use", "katalog_runtime": {"status": "dimuat"},
             "stage_timing": {"llm_calls": 2, "llm_total_tokens": 65430}}
    assert eb.ukur_dari_audit(audit) == {"llm_calls": 2, "llm_tokens": 65430, "konfigurasi": NYALA}
    kosong = eb.ukur_dari_audit("{}")
    assert kosong["konfigurasi"] == {"katalog": False, "model": "-/-"} and kosong["llm_calls"] == 0


def test_konfigurasi_run_mengikuti_mayoritas_dan_kosong_untuk_run_lama():
    assert eb.konfigurasi_run(_dengan(DULU, NYALA)[:2] + _dengan(DULU, MATI)[2:]) == NYALA
    assert eb.konfigurasi_run(DULU) is None


def test_pembanding_hanya_run_dengan_konfigurasi_sama():
    """Eval #1053 dibandingkan dengan #1049 (sama-sama nyala); katalog mati dan run lama dilewati."""
    pool = _Pool([{"id": 1052, "detail": _dengan(DULU, MATI)}, {"id": 1051, "detail": DULU},
                  {"id": 1049, "detail": _dengan(DULU, NYALA)}])
    assert asyncio.run(eb.ambil_pembanding(pool, 3, _dengan(DULU, NYALA), 1053))[0] == 1049
    assert asyncio.run(eb.ambil_pembanding(pool, 3, _dengan(DULU, NYALA), 1053, MATI))[0] == 1052


def test_laporan_katalog_nyala_juga_membandingkan_dengan_katalog_mati():
    pool = _Pool([{"id": 1055, "detail": _dengan(DULU, MATI)}])
    sekarang = _dengan([_kasus(1, 2, 60000), _kasus(2, 1, 30000), _kasus(3, 2, 60000)], NYALA)
    baris = asyncio.run(eb.laporan_biaya(pool, 3, sekarang, 1056))
    assert baris[0] == "konfigurasi: katalog nyala, model 9Router/free-use"
    assert baris[1].startswith("biaya: belum ada run pembanding")
    assert baris[2].startswith("biaya vs katalog MATI run #1055") and baris[3].startswith("PERINGATAN BIAYA")
