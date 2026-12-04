"""Penilaian eval yang adil: urutan baris, pembulatan, beberapa blok, dan ringkasan pengulangan."""
import asyncio

import pytest

from app.services import eval_runner
from app.services.eval_ringkasan import ringkas_ulangan
from app.services.eval_runner import (
    baca_sql_harapan_blok, baris_identik, hasil_cocok, nilai_setara, sql_berurutan,
)


def test_angka_bulat_harus_persis_pecahan_boleh_dibulatkan_dua_desimal():
    assert nilai_setara(1000, "1000")
    assert not nilai_setara(1001, 1000)
    assert nilai_setara("152345678.12", "152345678.1234")
    assert not nilai_setara("152345678.13", "152345678.1234")
    assert not nilai_setara("abc", 1)
    assert not nilai_setara(None, 0)
    assert not nilai_setara(True, 1)


def test_urutan_baris_hanya_dinilai_bila_acuan_berurutan():
    acuan = [["A", 1], ["B", 2]]
    terbalik = [["B", 2], ["A", 1]]
    assert not baris_identik(terbalik, acuan)
    assert baris_identik(terbalik, acuan, urut_penting=False)
    assert not baris_identik([["A", 1], ["A", 1]], acuan, urut_penting=False)


def test_sql_berurutan_hanya_order_by_terluar():
    assert sql_berurutan("SELECT a FROM t ORDER BY a")
    assert not sql_berurutan("SELECT a FROM (SELECT a FROM t ORDER BY a) x")
    assert not sql_berurutan("SELECT a, COUNT(*) FROM t GROUP BY a")
    assert sql_berurutan("ini bukan sql ((")


def test_hasil_cocok_tanpa_order_by_menerima_urutan_lain():
    assert hasil_cocok([["B", 2], ["A", 1]], [["A", 1], ["B", 2]], "SELECT x, y FROM t GROUP BY x, y")
    assert hasil_cocok([["B", 2], ["A", 1]], [["A", 1], ["B", 2]], "SELECT x, y FROM t ORDER BY x") is None
    assert hasil_cocok([[5, "tambahan"]], [[5]], "SELECT SUM(x) FROM t")


def test_baca_sql_harapan_blok():
    assert baca_sql_harapan_blok('["SELECT 1", " ", 3, "SELECT 2"]') == ["SELECT 1", "SELECT 2"]
    assert baca_sql_harapan_blok(["SELECT 1"]) == ["SELECT 1"]
    assert baca_sql_harapan_blok("bukan json") == []
    assert baca_sql_harapan_blok(None) == []
    assert baca_sql_harapan_blok({"a": 1}) == []


class _Conn:
    def __init__(self, hasil_per_sql):
        self.hasil_per_sql = hasil_per_sql


class _Pool:
    def __init__(self, conn):
        self.conn = conn

    async def acquire(self):
        return self.conn

    async def release(self, conn):
        return None


class _Manager:
    def __init__(self, conn):
        self.pool = _Pool(conn)

    async def get_pool(self, tenant):
        return self.pool


def _jalankan_blok(monkeypatch, blok, hasil_acuan):
    monkeypatch.setattr(eval_runner, "verify_sql",
                        lambda sql, schema, kb_forbidden=None: {"ok": True, "detail": {"final_sql": sql}})

    async def eksekusi(conn, sql):
        return ["kolom"], conn.hasil_per_sql[sql]

    monkeypatch.setattr(eval_runner, "_eksekusi_bandingkan", eksekusi)
    case = {"id": 9, "pertanyaan": "bandingkan 2023 dan 2024", "kategori": "perbandingan"}
    response = {"blocks": blok, "rows": []}
    return asyncio.run(eval_runner._nilai_beberapa_blok(
        case, response, list(hasil_acuan), {}, set(), {}, _Manager(_Conn(hasil_acuan)), "SELECT 1", {}))


def test_beberapa_blok_lulus_bila_tiap_acuan_punya_blok_setara(monkeypatch):
    blok = [
        {"type": "result", "rows": [[2024, 952]]},
        {"type": "comparison", "rows": [["selisih", -80]]},
        {"type": "result", "rows": [[2023, 1032]]},
    ]
    hasil = _jalankan_blok(monkeypatch, blok, {"SELECT 2023": [[2023, 1032]], "SELECT 2024": [[2024, 952]]})
    assert hasil["status"] == "semantik"
    assert hasil["kategori"] == "perbandingan"


def test_beberapa_blok_gagal_bila_satu_acuan_tidak_ada(monkeypatch):
    blok = [{"type": "result", "rows": [[2023, 1032]]}]
    hasil = _jalankan_blok(monkeypatch, blok, {"SELECT 2023": [[2023, 1032]], "SELECT 2024": [[2024, 952]]})
    assert hasil["status"] == "gagal"
    assert "acuan ke-2 dari 2" in hasil["alasan"]


def test_satu_blok_tidak_boleh_dipakai_untuk_dua_acuan(monkeypatch):
    blok = [{"type": "result", "rows": [[7]]}]
    hasil = _jalankan_blok(monkeypatch, blok, {"SELECT a": [[7]], "SELECT b": [[7]]})
    assert hasil["status"] == "gagal"


def test_ringkas_ulangan_rentang_kategori_dan_kasus_goyah():
    p1 = [{"id": 1, "kategori": "angka", "status": "semantik"},
          {"id": 2, "kategori": "ranking", "status": "gagal", "alasan": "urutan beda"},
          {"id": 3, "status": "persis"}]
    p2 = [{"id": 1, "kategori": "angka", "status": "persis"},
          {"id": 2, "kategori": "ranking", "status": "semantik"},
          {"id": 3, "status": "gagal"}]
    r = ringkas_ulangan([p1, p2, []])
    assert r["putaran"] == 2
    assert r["total"]["min"] == round(2 / 3, 4) and r["total"]["maks"] == round(2 / 3, 4)
    assert r["kategori"]["angka"]["rata"] == 1.0
    assert r["kategori"]["ranking"]["per_putaran"] == [0.0, 1.0]
    assert "tanpa_kategori" in r["kategori"]
    assert r["goyah"] == [2, 3]
    kasus2 = next(c for c in r["kasus"] if c["id"] == 2)
    assert kasus2["lulus"] == 1 and kasus2["jalan"] == 2 and kasus2["alasan_gagal"] == ["urutan beda"]


def test_ringkas_ulangan_kosong():
    r = ringkas_ulangan([])
    assert r["putaran"] == 0 and r["total"]["min"] is None and r["goyah"] == []


ACUAN_84 = ("SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, SUM(p.hjakhir) AS omzet FROM untt_penjualan p "
            "GROUP BY 1 ORDER BY 1")


def test_label_periode_bulanan_setara_dengan_tahun_acuan():
    # Eval asap #617/#618 kasus 84: jawaban per 'YYYY-MM' untuk "Januari 2024 dengan Januari 2025".
    acuan = [[2024, 1500000], [2025, 1750000]]
    aktual = [["2024-01", 1500000, 12], ["2025-01", 1750000, 14]]
    assert hasil_cocok(aktual, acuan, ACUAN_84)
    assert hasil_cocok([["2024-01-01", 1500000], ["2025-01-01", 1750000]], acuan, ACUAN_84)


def test_label_periode_tidak_melonggarkan_nilai_tahun_atau_jumlah_baris():
    acuan = [[2024, 1500000], [2025, 1750000]]
    assert not hasil_cocok([["2023-01", 1500000], ["2025-01", 1750000]], acuan, ACUAN_84)
    assert not hasil_cocok([["2024-01", 1500001], ["2025-01", 1750000]], acuan, ACUAN_84)
    assert not hasil_cocok([["2024-01", 1500000]], acuan, ACUAN_84)
    # Angka biasa bukan tahun tidak ikut dicocokkan dengan label periode.
    assert not hasil_cocok([["2024-01"]], [[12]], "SELECT 12")
    assert not hasil_cocok([["Toyota 2024"]], [[2024]], "SELECT 2024")


@pytest.mark.parametrize("label", [("Januari 2024", "Januari 2025"), ("Jan 2024", "Jan 2025"),
                                   ("2024 Januari", "2025 Januari"), ("January-2024", "January-2025")])
def test_label_nama_bulan_tahun_setara_dengan_tahun_acuan(label):
    # Eval #739/#740 kasus 84: UNION ALL berlabel 'Januari 2024'; angkanya sama dengan versi '2024-01'.
    acuan = [[2024, 1500000], [2025, 1750000]]
    assert hasil_cocok([[label[0], 1500000], [label[1], 1750000]], acuan, ACUAN_84)


@pytest.mark.parametrize("aktual", [
    [["Januari 2023", 1500000], ["Januari 2025", 1750000]],
    [["Januari 2024", 1500001], ["Januari 2025", 1750000]],
    [["Q1 2024", 1500000], ["Q1 2025", 1750000]],
    [["Toyota Januari 2024", 1500000], ["Toyota Januari 2025", 1750000]],
])
def test_label_nama_bulan_tidak_melonggarkan_tahun_nilai_atau_teks_lain(aktual):
    assert not hasil_cocok(aktual, [[2024, 1500000], [2025, 1750000]], ACUAN_84)


def _blok(*daftar_baris):
    return {"rows": daftar_baris[0] if daftar_baris else [],
            "blocks": [{"type": "result", "rows": b} for b in daftar_baris]}


def test_jawaban_dua_blok_dinilai_dengan_baris_gabungan():
    # Eval asap #676 kasus 84: satu query per bulan, acuan satu SQL dua baris.
    from app.services.eval_runner import cocok_gabungan_blok
    acuan = [[2024, 1500000], [2025, 1750000]]
    resp = _blok([["2024-01", 12, 1500000]], [["2025-01", 14, 1750000]])
    assert cocok_gabungan_blok(resp, acuan, ACUAN_84).startswith("2 blok hasil digabung")


def test_gabungan_blok_tetap_menilai_nilai_urutan_dan_jumlah_blok():
    from app.services.eval_runner import cocok_gabungan_blok
    acuan = [[2024, 1500000], [2025, 1750000]]
    assert cocok_gabungan_blok(_blok([["2024-01", 1500000]], [["2025-01", 1750001]]), acuan, ACUAN_84) is None
    assert cocok_gabungan_blok(_blok([["2025-01", 1750000]], [["2024-01", 1500000]]), acuan, ACUAN_84) is None
    assert cocok_gabungan_blok(_blok([["2024-01", 1500000], ["2025-01", 1750000]]), acuan, ACUAN_84) is None
    assert cocok_gabungan_blok({"rows": [], "blocks": None}, acuan, ACUAN_84) is None


ACUAN_80 = ("SELECT EXTRACT(MONTH FROM tanggal)::int AS bulan, COALESCE(SUM(grandtotal), 0) AS total_servis "
            "FROM srvt_faktur GROUP BY 1 ORDER BY total_servis DESC LIMIT 3")
HASIL_80 = [[7, 910000], [3, 880000], [11, 870000]]


@pytest.mark.parametrize("label", ["2025-{b:02d}-01", "2025-{b:02d}", "2025-{b:02d}-01 00:00:00",
                                   "2025-{b:02d}-01T00:00:00+07:00"])
def test_label_awal_bulan_setara_dengan_nomor_bulan_acuan(label):
    # Eval asap #752 kasus 80: DATE_TRUNC('MONTH', tanggal) vs acuan EXTRACT(MONTH ...).
    aktual = [[label.format(b=b), nilai, 40] for b, nilai in HASIL_80]
    assert hasil_cocok(aktual, HASIL_80, ACUAN_80)


@pytest.mark.parametrize("aktual", [
    [["2025-07-01", 910000], ["2025-03-01", 880000], ["2025-12-01", 870000]],   # bulan ketiga beda
    [["2025-07-01", 910000], ["2025-03-01", 880001], ["2025-11-01", 870000]],   # nilai beda
    [["2025-03-01", 880000], ["2025-07-01", 910000], ["2025-11-01", 870000]],   # urutan ranking beda
    [["2025-07-15", 910000], ["2025-03-15", 880000], ["2025-11-15", 870000]],   # bukan awal bulan
])
def test_label_awal_bulan_tidak_melonggarkan_bulan_nilai_atau_urutan(aktual):
    assert not hasil_cocok(aktual, HASIL_80, ACUAN_80)


def test_nomor_bulan_hanya_untuk_kolom_bulan_acuan():
    # Kolom jumlah transaksi bernilai 7 tidak boleh cocok dengan tanggal Juli.
    acuan_sql = "SELECT COUNT(*) AS jumlah FROM srvt_faktur"
    assert not hasil_cocok([["2025-07-01"]], [[7]], acuan_sql)
    assert eval_runner.kolom_nomor_bulan_acuan(ACUAN_80) == frozenset({0})
    assert eval_runner.kolom_nomor_bulan_acuan(
        "SELECT DATE_PART('month', tanggal) AS b, EXTRACT(YEAR FROM tanggal) AS t FROM x") == frozenset({0})
    assert eval_runner.kolom_nomor_bulan_acuan("SELECT (") == frozenset()
