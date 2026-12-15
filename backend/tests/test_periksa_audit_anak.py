"""Pemeriksa baca-saja `scripts/periksa_audit_anak.py`: melaporkan selisih JSON vs tabel anak dan kode keluarnya.

Tes integrasi menyemai log di transaksi yang selalu di-rollback (tidak ada yang di-commit ke database dev) dan
membatasi pemeriksaan ke log semai lewat `sejak_id`, sehingga tidak bergantung pada isi tabel anak nyata.
"""
import asyncio
import importlib.util
import re
import sys
from pathlib import Path

import pytest

AKAR = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("periksa_audit_anak", AKAR / "scripts" / "periksa_audit_anak.py")
modul = importlib.util.module_from_spec(_spec)
sys.modules["periksa_audit_anak"] = modul  # dataclass di skrip mencari modulnya di sys.modules
_spec.loader.exec_module(modul)

_LLM = {"phase": "initial", "outcome": "response", "provider_model": "openai/gpt-x", "duration_ms": 12.5}
_ATP = {"sql": "SELECT 1", "ok": True, "gate": ""}
_AI_BIASA = {"stage_timing": {"llm_call_trace": [_LLM, 5, {**_LLM, "phase": "after_tool"}],
                              "llm_per_call_usage": [{"prompt_tokens": 3}, {}, {"total_tokens": 9}]},
             "sql_attempts": [_ATP, "x", {"sql": "SELECT 2", "ok": False, "gate": "intent"}]}
_AI_FANOUT = {"stage_timing": {"llm_call_trace": [_LLM]},
              "tab_sql_attempts": {"Stok/Gudang": [_ATP, {"sql": "SELECT 3", "ok": False, "gate": "eksekusi"}]},
              "tab_stage_timing": {"Stok/Gudang": {"llm_call_trace": [_LLM, _LLM]}}}


def test_semua_sql_pemeriksa_hanya_select():
    terlarang = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|COPY|CALL|DO)\b", re.I)
    assert modul.SEMUA_SQL
    for sql in modul.SEMUA_SQL:
        assert sql.lstrip().upper().startswith("SELECT"), sql
        assert not terlarang.search(sql), sql
    kode = (AKAR / "scripts" / "periksa_audit_anak.py").read_text(encoding="utf-8")
    assert "executemany" not in kode and ".execute(" not in kode


def test_main_membuka_transaksi_read_only_dan_meneruskan_argumen(monkeypatch):
    import asyncpg
    catatan: dict = {}

    class Transaksi:
        def __init__(self, **kw):
            catatan["transaksi"] = kw

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class Koneksi:
        def transaction(self, **kw):
            return Transaksi(**kw)

        async def close(self):
            catatan["tutup"] = True

    async def sambung(**kw):
        return Koneksi()

    async def jalankan(conn, **kw):
        catatan["jalankan"] = kw
        return 0
    monkeypatch.setattr(asyncpg, "connect", sambung)
    monkeypatch.setattr(modul, "jalankan", jalankan)
    assert modul.main(["--ukuran", "7", "--contoh", "3", "--sejak-id", "11"]) == 0
    assert catatan["transaksi"] == {"isolation": "repeatable_read", "readonly": True}
    assert catatan["jalankan"] == {"ukuran": 7, "contoh": 3, "sejak_id": 11} and catatan["tutup"]
    assert modul.main([]) == 0 and catatan["jalankan"] == {"ukuran": 500, "contoh": 10, "sejak_id": 0}
    with pytest.raises(SystemExit):
        modul.main(["--ukuran", "0"])


@pytest.mark.integration
def test_pemeriksa_melaporkan_selisih_dan_kode_keluar(capsys):
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
    from tests.test_sql_router_integrasi import _pasang_056, _pasang_057, _pasang_059, _semai_log

    async def uji(conn):
        await _pasang_056(conn)
        await _pasang_057(conn)
        await _pasang_059(conn)
        batas = await conn.fetchval("SELECT COALESCE(max(id), 0) FROM audit_logs")
        cabang, _ = await _cabang_dan_sumber(conn)
        cocok1 = await _semai_log(conn, cabang, _AI_BIASA, "SELECT 9")
        cocok2 = await _semai_log(conn, cabang, _AI_FANOUT, "SELECT 9")
        await _semai_log(conn, cabang, None, None)  # log tanpa JSON: nol baris anak di kedua sisi

        # 1) semua cocok: tanpa selisih, kode keluar 0, jumlah baris anak tercetak
        assert await modul.jalankan(conn, ukuran=2, contoh=10, sejak_id=batas) == 0
        keluar = capsys.readouterr().out
        assert "total log: 3" in keluar and "log berselisih: 0" in keluar
        assert "baris anak LLM: tab '' = 3, tab <> '' = 2" in keluar, keluar
        assert "baris anak SQL: tab '' = 3, tab <> '' = 2" in keluar, keluar

        # 2) tiga jenis selisih: baris hilang, isi berbeda, baris berlebih
        hilang = await _semai_log(conn, cabang, _AI_BIASA, "SELECT 9")
        await conn.execute("DELETE FROM audit_sql_percobaan WHERE audit_id = $1 AND indeks = 2", hilang)
        beda = await _semai_log(conn, cabang, _AI_FANOUT, "SELECT 9")
        await conn.execute("UPDATE audit_llm_panggilan SET fase = 'palsu' WHERE audit_id = $1 AND tab = 'Stok/Gudang' "
                           "AND indeks = 1", beda)
        lebih = await _semai_log(conn, cabang, {"sql_attempts": [_ATP]}, "SELECT 9")
        await conn.execute("INSERT INTO audit_llm_panggilan (audit_id, tab, indeks, elemen) "
                           "VALUES ($1, '', 0, '{}'::jsonb)", lebih)
        assert await modul.jalankan(conn, ukuran=2, contoh=2, sejak_id=batas) == 1
        keluar = capsys.readouterr().out
        assert "log berselisih: 3" in keluar and "total log: 6" in keluar
        assert f"log {hilang}:" in keluar and "SQL tab '' indeks 2: hilang di tabel anak" in keluar
        assert f"log {beda}:" in keluar and "LLM tab 'Stok/Gudang' indeks 1: isi berbeda (fase)" in keluar
        assert f"log {lebih}:" not in keluar  # hanya 2 contoh dicetak
        assert "1 log berselisih lain tidak ditampilkan" in keluar
        assert f"log {cocok1}:" not in keluar and f"log {cocok2}:" not in keluar

        # 3) contoh cukup besar: log berlebih ikut tercetak dengan alasannya
        laporan = await modul.periksa(conn, sejak_id=batas, contoh=10)
        per_log = dict(laporan.contoh)
        assert set(per_log) == {hilang, beda, lebih}
        assert any("LLM tab '': pengurai 0 baris, tabel anak 1" in a for a in per_log[lebih])
        assert any("berlebih di tabel anak" in a for a in per_log[lebih])
        # pemeriksaan tidak mengubah apa pun
        assert await conn.fetchval("SELECT count(*) FROM audit_sql_percobaan WHERE audit_id = $1", hilang) == 1
    _jalan(uji)


@pytest.mark.integration
def test_pemeriksa_berjalan_di_transaksi_read_only_dan_database_menolak_menulis():
    """Dijalankan seperti CLI (transaksi READ ONLY) pada koneksi nyata, tanpa log yang diperiksa (id di atas maks)."""
    import asyncpg

    from tests.test_fase1_integrasi import _conn

    async def utama():
        conn = await _conn()
        try:
            async with conn.transaction(isolation="repeatable_read", readonly=True):
                batas = await conn.fetchval("SELECT COALESCE(max(id), 0) FROM audit_logs")
                assert await modul.jalankan(conn, ukuran=10, contoh=10, sejak_id=batas) == 0
                with pytest.raises(asyncpg.ReadOnlySQLTransactionError):
                    await conn.execute("DELETE FROM audit_sql_percobaan WHERE false")
        finally:
            await conn.close()
    asyncio.run(utama())
