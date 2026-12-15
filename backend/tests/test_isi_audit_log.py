"""Skrip backfill `scripts/isi_audit_log.py`: kolom kepala dan `audit_tindakan_admin` untuk log lama.

Semua tes integrasi berjalan di transaksi yang selalu di-rollback; skrip tidak pernah dijalankan ke database dev.
"""
import importlib.util
import json
from pathlib import Path

import pytest

AKAR = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("isi_audit_log", AKAR / "scripts" / "isi_audit_log.py")
modul = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(modul)

_MIGRASI_057 = AKAR / "sql" / "migrations" / "057_audit_kepala_tindakan_admin.sql"
_KOLOM = "kategori, kelas, provider, model, jalur_jawaban, hasil"


async def _pasang_057(conn):
    """Terapkan migrasi 057 di transaksi uji bila core DB belum memilikinya (di-rollback bersama transaksi)."""
    ada = await conn.fetchval("SELECT 1 FROM information_schema.columns "
                              "WHERE table_name='audit_logs' AND column_name='hasil'")
    if not ada:
        await conn.execute(_MIGRASI_057.read_text(encoding="utf-8"))


async def _lewati_baris_nyata(conn):
    """Tandai log nyata terisi (set-based) agar tes baris semai tidak mengisi ~20 ribu baris."""
    await conn.execute("UPDATE audit_logs SET kategori = 'data_query', kelas = 'pengguna', hasil = 'other' "
                       "WHERE kategori IS NULL OR kelas IS NULL OR hasil IS NULL")


async def _semai(conn, cabang, isi, *, status="success", prompt="uji semai"):
    """Log lama: kolom kepala NULL. `isi` Python -> JSONB (None -> NULL SQL)."""
    return await conn.fetchval(
        "INSERT INTO audit_logs (branch_code, prompt_text, ai_json_filter, status) "
        "VALUES ($1, $2, $3::jsonb, $4) RETURNING id",
        cabang, prompt, None if isi is None else json.dumps(isi), status)


_GANJIL = [
    None, [], {}, "teks", 5, True, [{"category": "admin"}],
    {"category": 5}, {"category": True}, {"category": ""}, {"category": None, "mode": "admin"},
    {"mode": "golden_set_eval"}, {"category": "company_admin_assignment"}, {"category": "verification_probe"},
    {"failure": {"code": "partial_result"}}, {"trace": {"failure": {"code": "partial_result"}}},
    {"category": "data_query", "provider": "openai", "model": "gpt-x", "jalur_jawaban": "vanna"},
    {"provider": "", "model": "", "jalur_jawaban": ""}, {"provider": 5, "model": True},
    {"category": "admin", "aksi": "user-create"}, {"category": "admin"}, {"category": "admin", "aksi": ""},
    {"category": "admin", "aksi": 7},
]
_STATUS = ("success", "partial", "error", "rejected", "pending")


async def _semai_ganjil(conn, cabang):
    for isi in _GANJIL:
        for status in _STATUS:
            await _semai(conn, cabang, isi, status=status)
    await conn.execute("INSERT INTO audit_logs (branch_code, prompt_text, ai_json_filter, status) "
                       "VALUES ($1, 'uji semai', 'null'::jsonb, 'success')", cabang)
    await conn.execute("INSERT INTO audit_logs (branch_code, prompt_text, ai_json_filter, status) "
                       "VALUES ($1, 'uji semai', '\"teks\"'::jsonb, 'success')", cabang)


async def _potret(conn):
    return [tuple(r) for r in await conn.fetch(f"SELECT id, {_KOLOM} FROM audit_logs ORDER BY id")]


@pytest.mark.integration
def test_isi_kepala_mengisi_semua_baris_dan_idempoten():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        await _semai_ganjil(conn, cabang)
        kosong = await conn.fetchval("SELECT count(*) FROM audit_logs WHERE kategori IS NULL OR kelas IS NULL "
                                     "OR hasil IS NULL")
        assert kosong >= len(_GANJIL) * len(_STATUS)
        # ukuran kecil memaksa banyak kelompok sehingga keyset (`id > terakhir`) benar-benar dipakai
        assert await modul.isi_kepala(conn, ukuran=7) == kosong
        assert await conn.fetchval("SELECT count(*) FROM audit_logs WHERE kategori IS NULL OR kelas IS NULL "
                                   "OR hasil IS NULL") == 0
        sesudah = await _potret(conn)
        tindakan = await conn.fetchval("SELECT count(*) FROM audit_tindakan_admin")
        assert await modul.isi_kepala(conn, ukuran=7) == 0
        assert await _potret(conn) == sesudah
        assert await conn.fetchval("SELECT count(*) FROM audit_tindakan_admin") == tindakan
    _jalan(uji)


@pytest.mark.integration
def test_isi_kepala_melewati_baris_yang_kepalanya_sudah_lengkap():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _lewati_baris_nyata(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        terisi = await _semai(conn, cabang, {"category": "data_query", "provider": "openai"})
        await conn.execute("UPDATE audit_logs SET kategori='kustom', kelas='uji', provider='p-lama', model='m-lama', "
                           "jalur_jawaban='j-lama', hasil='other' WHERE id=$1", terisi)
        await _semai(conn, cabang, {"category": "data_query"})
        await modul.isi_kepala(conn)
        baris = await conn.fetchrow(f"SELECT {_KOLOM} FROM audit_logs WHERE id=$1", terisi)
        assert tuple(baris) == ("kustom", "uji", "p-lama", "m-lama", "j-lama", "other")
    _jalan(uji)


@pytest.mark.integration
def test_isi_kepala_baris_parsial_hanya_mengisi_kolom_null_dan_tidak_menimpa():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _lewati_baris_nyata(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        # ai_json akan menurunkan nilai lain (data_query/pengguna/openai/success); kolom terisi harus tetap
        parsial = await _semai(conn, cabang, {"category": "data_query", "provider": "openai", "model": "gpt-x",
                                              "jalur_jawaban": "vanna"})
        await conn.execute("UPDATE audit_logs SET kategori='kustom', kelas='uji', provider='p-lama' WHERE id=$1",
                           parsial)
        # gaya `tandai_log_uji`: kategori dan kelas terisi, hasil NULL
        uji_ = await _semai(conn, cabang, {"category": "data_query", "provider": "openai"}, status="error")
        await conn.execute("UPDATE audit_logs SET kategori='golden_set_eval', kelas='uji' WHERE id=$1", uji_)
        await modul.isi_kepala(conn)
        satu = await conn.fetchrow(f"SELECT {_KOLOM} FROM audit_logs WHERE id=$1", parsial)
        assert tuple(satu) == ("kustom", "uji", "p-lama", "gpt-x", "vanna", "success")
        dua = await conn.fetchrow(f"SELECT {_KOLOM} FROM audit_logs WHERE id=$1", uji_)
        assert tuple(dua) == ("golden_set_eval", "uji", "openai", None, None, "error")
    _jalan(uji)


@pytest.mark.integration
def test_isi_kepala_sama_dengan_ekspresi_lama_pada_data_nyata():
    from app.services import audit_kelas as k
    from app.services.audit_reporting import RESULT_STATE_SQL
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
    lama = "COALESCE(ai_json_filter->>'category', ai_json_filter->>'mode', 'data_query')"
    kelas_lama = (f"(CASE WHEN {lama} IN ({k._daftar_literal(k.KATEGORI_ADMIN)}) THEN 'admin' "
                  f"WHEN {lama} IN ({k._daftar_literal(k.KATEGORI_UJI)}) THEN 'uji' ELSE 'pengguna' END)")

    async def uji(conn):
        await _pasang_057(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        await _semai_ganjil(conn, cabang)
        await modul.isi_kepala(conn)
        total = await conn.fetchval("SELECT count(*) FROM audit_logs")
        assert total >= len(_GANJIL) * len(_STATUS) + 2
        beda = await conn.fetch(
            f"SELECT id, status, ai_json_filter::text AS j, {_KOLOM} FROM audit_logs WHERE "
            f"kategori IS DISTINCT FROM {lama} OR kelas IS DISTINCT FROM {kelas_lama} "
            f"OR hasil IS DISTINCT FROM {RESULT_STATE_SQL} "
            "OR provider IS DISTINCT FROM NULLIF(ai_json_filter->>'provider', '') "
            "OR model IS DISTINCT FROM NULLIF(ai_json_filter->>'model', '') "
            "OR jalur_jawaban IS DISTINCT FROM NULLIF(ai_json_filter->>'jalur_jawaban', '') LIMIT 5")
        assert not beda, [dict(r) for r in beda]
    _jalan(uji)


@pytest.mark.integration
def test_isi_kepala_men_decode_ai_json_bukan_memperlakukan_teks_sebagai_skalar():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _lewati_baris_nyata(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        parsial = await _semai(conn, cabang, {"failure": {"code": "partial_result"}})
        kustom = await _semai(conn, cabang, {"category": "company_admin_assignment", "provider": "openai"})
        skalar = await _semai(conn, cabang, "teks")
        await modul.isi_kepala(conn)
        hasil = {r["id"]: r for r in await conn.fetch(
            "SELECT id, kategori, kelas, provider, hasil FROM audit_logs WHERE id = ANY($1::int[])",
            [parsial, kustom, skalar])}
        assert hasil[parsial]["hasil"] == "partial"
        assert (hasil[kustom]["kategori"], hasil[kustom]["kelas"], hasil[kustom]["provider"]) == (
            "company_admin_assignment", "admin", "openai")
        assert (hasil[skalar]["kategori"], hasil[skalar]["provider"]) == ("data_query", None)
    _jalan(uji)


@pytest.mark.integration
def test_isi_admin_membuat_tindakan_admin_dengan_aksi_cadangan_kategori():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _lewati_baris_nyata(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        a = await _semai(conn, cabang, {"category": "admin", "aksi": "user-create"}, prompt="[user-create] budi")
        b = await _semai(conn, cabang, {"category": "company_admin_assignment"}, prompt="tanpa awalan")
        c = await _semai(conn, cabang, {"category": "admin", "aksi": ""}, prompt="[x]")
        u = await _semai(conn, cabang, {"category": "data_query"}, prompt="[bukan-admin] x")
        await modul.isi_kepala(conn)
        anak = {r["audit_id"]: (r["aksi"], r["objek"]) for r in await conn.fetch(
            "SELECT audit_id, aksi, objek FROM audit_tindakan_admin WHERE audit_id = ANY($1::int[])", [a, b, c, u])}
        assert anak == {a: ("user-create", "budi"), b: ("company_admin_assignment", "tanpa awalan"),
                        c: ("admin", "")}
        jumlah = await conn.fetchval("SELECT count(*) FROM audit_tindakan_admin")
        await modul.isi_kepala(conn)
        assert await conn.fetchval("SELECT count(*) FROM audit_tindakan_admin") == jumlah
    _jalan(uji)


@pytest.mark.integration
def test_admin_sudah_terisi_tanpa_baris_anak_dilengkapi_dan_tidak_menimpa_anak_ada():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _lewati_baris_nyata(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        hilang = await _semai(conn, cabang, {"category": "admin", "aksi": "role-set"}, prompt="[role-set] kasir")
        ada = await _semai(conn, cabang, {"category": "admin", "aksi": "role-set"}, prompt="[role-set] manajer")
        await conn.execute("UPDATE audit_logs SET kategori='admin', kelas='admin', hasil='success' "
                           "WHERE id = ANY($1::int[])", [hilang, ada])
        await conn.execute("INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, 'manual', 'o')", ada)
        sisa = await modul.laporan_sisa(conn)
        assert sisa["kepala_kosong"] == await conn.fetchval(
            "SELECT count(*) FROM audit_logs WHERE kategori IS NULL OR kelas IS NULL OR hasil IS NULL")
        assert sisa["tindakan_admin_kurang"] >= 1
        await modul.isi_kepala(conn)
        assert tuple(await conn.fetchrow("SELECT aksi, objek FROM audit_tindakan_admin WHERE audit_id=$1", hilang)) \
            == ("role-set", "kasir")
        assert tuple(await conn.fetchrow("SELECT aksi, objek FROM audit_tindakan_admin WHERE audit_id=$1", ada)) \
            == ("manual", "o")
        assert (await modul.laporan_sisa(conn))["tindakan_admin_kurang"] == 0
    _jalan(uji)


@pytest.mark.integration
def test_laporan_sisa_nol_setelah_isi():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _lewati_baris_nyata(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        await _semai_ganjil(conn, cabang)
        sebelum = await modul.laporan_sisa(conn)
        assert sebelum["kepala_kosong"] >= len(_GANJIL) * len(_STATUS)
        await modul.isi_kepala(conn)
        assert await modul.laporan_sisa(conn) == {"kepala_kosong": 0, "tindakan_admin_kurang": 0}
    _jalan(uji)


@pytest.mark.integration
def test_isi_kepala_menolak_ukuran_tidak_positif():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _pasang_057(conn)
        with pytest.raises(ValueError):
            await modul.isi_kepala(conn, ukuran=0)
    _jalan(uji)


def _pasang_palsu(monkeypatch, *, terisi, sisa):
    async def isi(conn, *, ukuran):
        return terisi

    async def lapor(conn):
        return sisa
    monkeypatch.setattr(modul, "isi_kepala", isi)
    monkeypatch.setattr(modul, "laporan_sisa", lapor)


def test_jalankan_kode_keluar_nol_hanya_bila_semua_sisa_nol(monkeypatch, capsys):
    import asyncio
    _pasang_palsu(monkeypatch, terisi=12, sisa={"kepala_kosong": 0, "tindakan_admin_kurang": 0})
    assert asyncio.run(modul.jalankan(object(), 500)) == 0
    keluar = capsys.readouterr().out
    assert "12" in keluar and "kepala_kosong" in keluar
    _pasang_palsu(monkeypatch, terisi=12, sisa={"kepala_kosong": 0, "tindakan_admin_kurang": 2})
    assert asyncio.run(modul.jalankan(object(), 500)) == 1
    _pasang_palsu(monkeypatch, terisi=0, sisa={"kepala_kosong": 3, "tindakan_admin_kurang": 0})
    assert asyncio.run(modul.jalankan(object(), 500)) == 1


def test_main_meneruskan_ukuran_ke_jalankan_tanpa_menyentuh_database(monkeypatch):
    diterima = {}

    async def dengan_koneksi(ukuran):
        diterima["ukuran"] = ukuran
        return 0
    monkeypatch.setattr(modul, "_dengan_koneksi", dengan_koneksi)
    assert modul.main(["--ukuran", "42"]) == 0
    assert diterima["ukuran"] == 42
    assert modul.main([]) == 0
    assert diterima["ukuran"] == 500
    with pytest.raises(SystemExit):
        modul.main(["--ukuran", "0"])
