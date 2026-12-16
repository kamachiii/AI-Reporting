"""Skrip backfill `scripts/isi_audit_log.py`: kolom kepala, `audit_tindakan_admin`, dan tabel anak LLM/SQL log lama.

Semua tes integrasi berjalan di transaksi yang selalu di-rollback; skrip tidak pernah dijalankan ke database dev.
"""
import asyncio
import importlib.util
import json
import os
from decimal import Decimal
from pathlib import Path

import pytest

from app.services import audit_tulis
from app.services.audit_struktur import baris_llm, baris_sql
from app.services.chat_pipeline import tulis_audit

AKAR = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("isi_audit_log", AKAR / "scripts" / "isi_audit_log.py")
modul = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(modul)

_MIGRASI_057 = AKAR / "sql" / "migrations" / "057_audit_kepala_tindakan_admin.sql"
SAMPEL_LOG_NYATA = 2000   # log nyata terbaru yang dibackfill tes ekuivalensi 056 (semua bila AUDIT_ANAK_PENUH=1)
_MIGRASI_056 = AKAR / "sql" / "migrations" / "056_audit_logs_jumlah_baris_log.sql"
_MIGRASI_059 = AKAR / "sql" / "migrations" / "059_audit_tabel_anak.sql"
_KOLOM = "kategori, kelas, provider, model, jalur_jawaban, hasil"


async def _pasang_057(conn):
    """Terapkan migrasi 057 di transaksi uji bila core DB belum memilikinya (di-rollback bersama transaksi)."""
    ada = await conn.fetchval("SELECT 1 FROM information_schema.columns "
                              "WHERE table_name='audit_logs' AND column_name='hasil'")
    if not ada:
        await conn.execute(_MIGRASI_057.read_text(encoding="utf-8"))
    await _longgarkan_061(conn)


async def _longgarkan_061(conn):
    """Setelah migrasi 061 kolom kepala wajib terisi, padahal tes ini menyemai baris berkepala NULL (keadaan sebelum
    backfill). Kendur NOT NULL dan CHECK-nya di transaksi uji saja (di-rollback; `lock_timeout` agar tidak menggantung)."""
    await conn.execute("SET LOCAL lock_timeout = '5s'")
    await conn.execute("ALTER TABLE audit_logs DROP CONSTRAINT IF EXISTS audit_logs_kelas_cek, "
                       "DROP CONSTRAINT IF EXISTS audit_logs_hasil_cek")
    await conn.execute("ALTER TABLE audit_logs ALTER COLUMN kategori DROP NOT NULL, ALTER COLUMN kelas DROP NOT NULL, "
                       "ALTER COLUMN hasil DROP NOT NULL")


async def _pasang_059(conn):
    """Terapkan migrasi 059 (tabel anak) di transaksi uji bila core DB belum memilikinya (di-rollback bersamanya)."""
    if not await conn.fetchval("SELECT to_regclass('audit_sql_percobaan')"):
        await conn.execute(_MIGRASI_059.read_text(encoding="utf-8"))


async def _pasang_056(conn):
    if not await conn.fetchval("SELECT 1 FROM information_schema.columns "
                               "WHERE table_name='audit_logs' AND column_name='jumlah_baris_sql'"):
        await conn.execute(_MIGRASI_056.read_text(encoding="utf-8"))


async def _batas(conn) -> int:
    """Id tertinggi sebelum menyemai: `sejak_id` agar `isi_anak` tidak menyisir puluhan ribu log nyata."""
    return await conn.fetchval("SELECT COALESCE(max(id), 0) FROM audit_logs")


async def _lewati_baris_nyata(conn):
    """Tandai log nyata terisi (set-based) agar tes baris semai tidak mengisi ~20 ribu baris."""
    await conn.execute("UPDATE audit_logs SET kategori = 'data_query', kelas = 'pengguna', hasil = 'other' "
                       "WHERE kategori IS NULL OR kelas IS NULL OR hasil IS NULL")


async def _semai(conn, cabang, isi, *, status="success", prompt="uji semai", generated_sql=None):
    """Log lama: kolom kepala NULL. `isi` Python -> JSONB (None -> NULL SQL)."""
    return await conn.fetchval(
        "INSERT INTO audit_logs (branch_code, prompt_text, ai_json_filter, status, generated_sql) "
        "VALUES ($1, $2, $3::jsonb, $4, $5) RETURNING id",
        cabang, prompt, None if isi is None else json.dumps(isi), status, generated_sql)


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
    from tests.audit_lama import RESULT_STATE_SQL_LAMA as RESULT_STATE_SQL
    from tests.audit_lama import kategori_lama, kelas_lama as kelas_lama_sql
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
    lama = kategori_lama()
    kelas_lama = kelas_lama_sql()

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
        await _pasang_059(conn)
        batas = await _batas(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        hilang = await _semai(conn, cabang, {"category": "admin", "aksi": "role-set"}, prompt="[role-set] kasir")
        ada = await _semai(conn, cabang, {"category": "admin", "aksi": "role-set"}, prompt="[role-set] manajer")
        await conn.execute("UPDATE audit_logs SET kategori='admin', kelas='admin', hasil='success' "
                           "WHERE id = ANY($1::int[])", [hilang, ada])
        await conn.execute("INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, 'manual', 'o')", ada)
        sisa = await modul.laporan_sisa(conn, sejak_id=batas)
        assert sisa["kepala_kosong"] == await conn.fetchval(
            "SELECT count(*) FROM audit_logs WHERE kategori IS NULL OR kelas IS NULL OR hasil IS NULL")
        assert sisa["tindakan_admin_kurang"] >= 1
        await modul.isi_kepala(conn)
        assert tuple(await conn.fetchrow("SELECT aksi, objek FROM audit_tindakan_admin WHERE audit_id=$1", hilang)) \
            == ("role-set", "kasir")
        assert tuple(await conn.fetchrow("SELECT aksi, objek FROM audit_tindakan_admin WHERE audit_id=$1", ada)) \
            == ("manual", "o")
        assert (await modul.laporan_sisa(conn, sejak_id=batas))["tindakan_admin_kurang"] == 0
    _jalan(uji)


@pytest.mark.integration
def test_laporan_sisa_nol_setelah_isi():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _lewati_baris_nyata(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        await _pasang_059(conn)
        batas = await _batas(conn)
        await _semai_ganjil(conn, cabang)
        sebelum = await modul.laporan_sisa(conn, sejak_id=batas)
        assert sebelum["kepala_kosong"] >= len(_GANJIL) * len(_STATUS)
        assert set(sebelum) == {"kepala_kosong", "tindakan_admin_kurang", "anak_kurang"}
        await modul.isi_kepala(conn)
        assert await modul.laporan_sisa(conn, sejak_id=batas) == {
            "kepala_kosong": 0, "tindakan_admin_kurang": 0, "anak_kurang": 0}
    _jalan(uji)


@pytest.mark.integration
def test_isi_kepala_menolak_ukuran_tidak_positif():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _pasang_057(conn)
        with pytest.raises(ValueError):
            await modul.isi_kepala(conn, ukuran=0)
    _jalan(uji)


# --- baris anak (059): `isi_anak`, `laporan_sisa["anak_kurang"]`, dan penulisan `tulis_audit` --------------------------
_TRACE = [{"phase": "initial", "outcome": "response", "provider_model": "openai/gpt-x", "duration_ms": 12.5},
          {"phase": "after_tool", "outcome": "error", "provider_model": "openai/gpt-x", "duration_ms": 30}]
_USAGE = [{"prompt_tokens": 5, "completion_tokens": 2, "cached_tokens": 1, "total_tokens": 7}, None]
_ATTEMPTS = [{"sql": "SELECT 1", "ok": True, "gate": ""},
             {"sql": "SELECT x", "ok": False, "gate": "eksekusi", "reason": "kolom x tidak ada"}]
# (nama, ai_json, generated_sql, status): log yang menghasilkan baris anak, log tunggal, fan-out, dan log tanpa baris.
_ANAK = {
    "biasa": ({"stage_timing": {"llm_call_trace": _TRACE, "llm_per_call_usage": _USAGE}, "sql_attempts": _ATTEMPTS},
              "SELECT 1", "success"),
    "fanout": ({"stage_timing": {"llm_call_trace": _TRACE[:1]},
                "tab_stage_timing": {"Penjualan": {"llm_call_trace": _TRACE}, "Stok": {"llm_call_trace": _TRACE[1:]}},
                "tab_sql_attempts": {"Penjualan": _ATTEMPTS, "Stok": [{"sql": "SELECT s", "ok": True}]}},
               "SELECT gabung", "success"),
    "tunggal": ({"sql_attempts": []}, "SELECT 3", "error"),
    "ganjil": ({"stage_timing": "teks", "sql_attempts": {"a": 1}}, None, "success"),
    "admin": ({"category": "admin", "aksi": "user-create"}, None, "success"),
    "kosong": (None, None, "rejected"),
}


async def _semai_anak(conn, cabang) -> dict[str, int]:
    return {nama: await _semai(conn, cabang, ai_json, status=status, generated_sql=sql)
            for nama, (ai_json, sql, status) in _ANAK.items()}


def _harapan(audit_id, nama):
    """Baris anak yang dihasilkan pengurai untuk log semai `nama`, dalam bentuk yang sama dengan `_anak_db`."""
    ai_json, sql, status = _ANAK[nama]
    llm = [(audit_id, b.tab, b.indeks, b.fase, b.hasil, b.provider_model,
            None if b.durasi_ms is None else Decimal(str(b.durasi_ms)), b.token_prompt, b.token_completion,
            b.token_cached, b.token_total, b.elemen) for b in baris_llm(ai_json)]
    isi_sql = [(audit_id, b.tab, b.indeks, b.sql, b.final_sql, b.gate, b.hasil, b.alasan, b.meta, b.duplikat,
                b.tunggal, b.elemen) for b in baris_sql(ai_json=ai_json, generated_sql=sql, status=status)]
    return sorted(llm, key=_kunci), sorted(isi_sql, key=_kunci)


def _kunci(baris):
    return baris[0], baris[1], baris[2]


async def _anak_db(conn, ids):
    llm = [(r["audit_id"], r["tab"], r["indeks"], r["fase"], r["hasil"], r["provider_model"], r["durasi_ms"],
            r["token_prompt"], r["token_completion"], r["token_cached"], r["token_total"], json.loads(r["elemen"]))
           for r in await conn.fetch(
               "SELECT audit_id, tab, indeks, fase, hasil, provider_model, durasi_ms, token_prompt, token_completion, "
               "token_cached, token_total, elemen::text AS elemen FROM audit_llm_panggilan "
               "WHERE audit_id = ANY($1::int[])", list(ids))]
    isi_sql = [(r["audit_id"], r["tab"], r["indeks"], r["sql"], r["final_sql"], r["gate"], r["hasil"], r["alasan"],
                r["meta"], r["duplikat"], r["tunggal"], json.loads(r["elemen"]))
               for r in await conn.fetch(
                   "SELECT audit_id, tab, indeks, sql, final_sql, gate, hasil, alasan, meta, duplikat, tunggal, "
                   "elemen::text AS elemen FROM audit_sql_percobaan WHERE audit_id = ANY($1::int[])", list(ids))]
    return sorted(llm, key=_kunci), sorted(isi_sql, key=_kunci)


async def _cocok_pengurai(conn, ids: dict[str, int]):
    """Baris anak tiap log semai di DB sama persis dengan keluaran pengurai."""
    for nama, audit_id in ids.items():
        assert await _anak_db(conn, [audit_id]) == _harapan(audit_id, nama), nama


async def _jumlah_anak(conn, ids):
    return (await conn.fetchval("SELECT count(*) FROM audit_llm_panggilan WHERE audit_id = ANY($1::int[])", list(ids)),
            await conn.fetchval("SELECT count(*) FROM audit_sql_percobaan WHERE audit_id = ANY($1::int[])", list(ids)))


async def _jumlah_anak_sejak(conn, batas):
    """Jumlah baris anak semua log berid > `batas` (log semai; id dari sequence boleh melompat jauh di atas `batas`)."""
    return (await conn.fetchval("SELECT count(*) FROM audit_llm_panggilan WHERE audit_id > $1", batas),
            await conn.fetchval("SELECT count(*) FROM audit_sql_percobaan WHERE audit_id > $1", batas))


@pytest.mark.integration
def test_isi_anak_mengisi_log_dengan_isi_yang_sama_dengan_pengurai():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _pasang_059(conn)
        batas = await _batas(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        ids = await _semai_anak(conn, cabang)
        assert await _jumlah_anak(conn, ids.values()) == (0, 0)
        # ukuran kecil memaksa beberapa kelompok sehingga keyset benar-benar dipakai
        assert await modul.isi_anak(conn, ukuran=2, sejak_id=batas) == 3   # biasa, fanout, tunggal
        await _cocok_pengurai(conn, ids)
        llm, isi_sql = await _anak_db(conn, [ids["fanout"]])
        assert [(b[1], b[2]) for b in llm] == [("", 0), ("Penjualan", 0), ("Penjualan", 1), ("Stok", 0)]
        assert [(b[1], b[2], b[10]) for b in isi_sql] == [("", 0, True), ("Penjualan", 0, False),
                                                         ("Penjualan", 1, False), ("Stok", 0, False)]
        assert await _jumlah_anak(conn, [ids["ganjil"], ids["admin"], ids["kosong"]]) == (0, 0)
    _jalan(uji)


@pytest.mark.integration
def test_isi_anak_idempoten():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _pasang_059(conn)
        batas = await _batas(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        ids = await _semai_anak(conn, cabang)
        assert await modul.isi_anak(conn, sejak_id=batas) == 3
        sesudah = await _anak_db(conn, ids.values())
        total = await _jumlah_anak_sejak(conn, batas)
        assert total[0] > 0 and total[1] > 0      # bukan kebetulan nol
        for ukuran in (500, 1):
            assert await modul.isi_anak(conn, ukuran=ukuran, sejak_id=batas) == 0
            assert await _anak_db(conn, ids.values()) == sesudah
            assert await _jumlah_anak_sejak(conn, batas) == total
        assert (await modul.laporan_sisa(conn, sejak_id=batas))["anak_kurang"] == 0
    _jalan(uji)


@pytest.mark.integration
def test_isi_anak_mengisi_ulang_log_yang_anaknya_hilang():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _pasang_059(conn)
        batas = await _batas(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        ids = await _semai_anak(conn, cabang)
        await modul.isi_anak(conn, sejak_id=batas)
        # kurang: anak kedua tabel hilang (biasa), hanya tabel LLM hilang (fanout), satu baris tab hilang (tunggal tak
        # punya tab lain, jadi baris tunggalnya dihapus)
        semua = list(ids.values())
        await conn.execute("DELETE FROM audit_llm_panggilan WHERE audit_id = $1", ids["biasa"])
        await conn.execute("DELETE FROM audit_sql_percobaan WHERE audit_id = $1", ids["biasa"])
        await conn.execute("DELETE FROM audit_llm_panggilan WHERE audit_id = $1 AND tab = 'Penjualan'", ids["fanout"])
        await conn.execute("DELETE FROM audit_sql_percobaan WHERE audit_id = $1", ids["tunggal"])
        # berlebih: baris basi di tab baru, di tab yang ada (indeks 99), dan pada log yang seharusnya tanpa anak
        await conn.execute("INSERT INTO audit_llm_panggilan (audit_id, tab, indeks, elemen) VALUES ($1, 'basi', 0, '{}')",
                           ids["fanout"])
        await conn.execute("INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, hasil, elemen) "
                           "VALUES ($1, 'Stok', 99, 'lolos', '{}')", ids["fanout"])
        await conn.execute("INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, hasil, elemen) "
                           "VALUES ($1, '', 0, 'lolos', '{}')", ids["ganjil"])
        await conn.execute("INSERT INTO audit_llm_panggilan (audit_id, tab, indeks, elemen) VALUES ($1, '', 3, '{}')",
                           ids["admin"])
        rusak = {"biasa", "fanout", "tunggal", "ganjil", "admin"}
        assert (await modul.laporan_sisa(conn, sejak_id=batas))["anak_kurang"] == len(rusak)
        assert await modul.isi_anak(conn, ukuran=2, sejak_id=batas) == len(rusak)
        await _cocok_pengurai(conn, ids)
        assert await _jumlah_anak(conn, [ids["ganjil"], ids["admin"], ids["kosong"]]) == (0, 0)
        assert (await modul.laporan_sisa(conn, sejak_id=batas))["anak_kurang"] == 0
        assert await modul.isi_anak(conn, sejak_id=batas) == 0
        assert len(semua) == len(_ANAK)
    _jalan(uji)


@pytest.mark.integration
def test_isi_anak_log_ganjil_tanpa_baris_dan_tanpa_galat():
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _pasang_059(conn)
        batas = await _batas(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        await _semai_ganjil(conn, cabang)
        assert await conn.fetchval("SELECT count(*) FROM audit_logs WHERE id > $1", batas) >= len(_GANJIL) * len(_STATUS)
        assert await modul.isi_anak(conn, sejak_id=batas) == 0
        assert await _jumlah_anak_sejak(conn, batas) == (0, 0)
        assert (await modul.laporan_sisa(conn, sejak_id=batas))["anak_kurang"] == 0
    _jalan(uji)


@pytest.mark.integration
def test_isi_anak_menolak_ukuran_tidak_positif():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _pasang_059(conn)
        with pytest.raises(ValueError):
            await modul.isi_anak(conn, ukuran=0)
    _jalan(uji)


class _KolamTransaksi:
    def __init__(self, conn):
        self._conn = conn

    def acquire(self):
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _ambil():
            yield self._conn
        return _ambil()


@pytest.mark.integration
def test_tulis_audit_core_nyata_menulis_anak_yang_dianggap_lengkap_oleh_isi_anak():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _pasang_059(conn)
        ai_json, sql, status = _ANAK["fanout"]
        audit_id = await tulis_audit(
            _KolamTransaksi(conn), user_id=None, branch_code="", prompt_text="berapa penjualan?",
            ai_json_filter=ai_json, generated_sql=sql, execution_time_ms=5, status=status, error_message=None)
        # `tulis_audit` menambah `jalur_jawaban` ke JSON, bukan ke larik: baris anak tidak terpengaruh.
        assert await _anak_db(conn, [audit_id]) == _harapan(audit_id, "fanout")
        tersimpan = await conn.fetchrow(
            "SELECT id, status, generated_sql, ai_json_filter::text AS ai_json FROM audit_logs WHERE id = $1", audit_id)
        assert await modul._anak_berbeda(conn, [tersimpan]) == []
        assert await modul.isi_anak(conn, sejak_id=audit_id - 1) == 0
        # durasi_ms tersimpan persis (NUMERIC dari teks desimal), bukan derau float biner
        assert await conn.fetchval("SELECT durasi_ms::text FROM audit_llm_panggilan WHERE audit_id = $1 AND tab = '' "
                                   "AND indeks = 0", audit_id) == "12.5"
    _jalan(uji)


@pytest.mark.integration
def test_anak_gagal_tidak_menggagalkan_kepala_dan_terdeteksi_isi_anak(monkeypatch, caplog):
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _pasang_059(conn)
        ai_json, sql, status = _ANAK["biasa"]
        # Tabel LLM berhasil ditulis lebih dulu; penulisan tabel SQL gagal: seluruh savepoint turunan dibatalkan.
        with monkeypatch.context() as m:
            m.setattr(audit_tulis, "SISIP_SQL", "INSERT INTO tabel_anak_tidak_ada (kolom) VALUES ($1)")
            audit_id = await tulis_audit(
                _KolamTransaksi(conn), user_id=None, branch_code="", prompt_text="berapa penjualan?",
                ai_json_filter=ai_json, generated_sql=sql, execution_time_ms=5, status=status, error_message=None)
        assert isinstance(audit_id, int)
        # kegagalan yang disuntikkan benar-benar terjadi (UndefinedTableError) dan dicatat, bukan lolos diam-diam
        assert any("UndefinedTableError" in r.getMessage() and str(audit_id) in r.getMessage()
                   for r in caplog.records)
        kepala = await conn.fetchrow(
            "SELECT id, status, generated_sql, ai_json_filter::text AS ai_json, kategori, hasil FROM audit_logs "
            "WHERE id = $1", audit_id)
        assert kepala is not None and (kepala["kategori"], kepala["hasil"]) == ("data_query", "success")
        assert await _jumlah_anak(conn, [audit_id]) == (0, 0)
        # terdeteksi: pembanding menandai log ini, laporan sisa menghitungnya, isi_anak memperbaikinya
        assert [b[0] for b in await modul._anak_berbeda(conn, [kepala])] == [audit_id]
        assert (await modul.laporan_sisa(conn, sejak_id=audit_id - 1))["anak_kurang"] == 1
        assert await modul.isi_anak(conn, sejak_id=audit_id - 1) == 1
        llm, isi_sql = await _anak_db(conn, [audit_id])
        assert len(llm) == 2 and len(isi_sql) == 2
        assert await modul._anak_berbeda(conn, [kepala]) == []
        assert (await modul.laporan_sisa(conn, sejak_id=audit_id - 1))["anak_kurang"] == 0
    _jalan(uji)


@pytest.mark.integration
def test_anak_backfill_sama_dengan_jumlah_baris_056():
    """Jumlah baris anak per log = kolom 056 pada log nyata tanpa `tab_*` (2.000 log terbaru; semua log bila
    `AUDIT_ANAK_PENUH=1`, sekitar dua menit untuk ~20 ribu log).

    Backfill dijalankan di transaksi yang selalu di-rollback; tidak ada yang tersimpan ke database dev.
    """
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_057(conn)
        await _pasang_056(conn)
        await _pasang_059(conn)
        # Sampel dipilih menurut JUMLAH log nyata (bukan jendela id: sequence melompat karena transaksi uji di-rollback).
        awal = 0 if os.environ.get("AUDIT_ANAK_PENUH") else await conn.fetchval(
            "SELECT COALESCE((SELECT id FROM audit_logs ORDER BY id DESC OFFSET $1 LIMIT 1), 1) - 1", SAMPEL_LOG_NYATA - 1)
        nyata = await conn.fetchval("SELECT count(*) FROM audit_logs WHERE id > $1", awal)
        cabang, _ = await _cabang_dan_sumber(conn)
        await _semai_anak(conn, cabang)
        await _semai_ganjil(conn, cabang)
        await modul.isi_anak(conn, sejak_id=awal)
        beda = await conn.fetch(
            "SELECT a.id, a.jumlah_baris_llm, a.jumlah_baris_sql, COALESCE(l.n, 0) AS n_llm, COALESCE(s.n, 0) AS n_sql "
            "FROM audit_logs a "
            "LEFT JOIN (SELECT audit_id, count(*) AS n FROM audit_llm_panggilan GROUP BY audit_id) l ON l.audit_id = a.id "
            "LEFT JOIN (SELECT audit_id, count(*) AS n FROM audit_sql_percobaan GROUP BY audit_id) s ON s.audit_id = a.id "
            "WHERE a.id > $1 AND (jsonb_typeof(a.ai_json_filter) = 'object' "      # NULL (log tanpa JSON) -> IS NOT TRUE
            "           AND (a.ai_json_filter ? 'tab_stage_timing' OR a.ai_json_filter ? 'tab_sql_attempts')) IS NOT TRUE "
            "AND (a.jumlah_baris_llm <> COALESCE(l.n, 0) OR a.jumlah_baris_sql <> COALESCE(s.n, 0)) "
            "ORDER BY a.id LIMIT 5", awal)
        assert not beda, [dict(r) for r in beda]
        # Bukan kebetulan nol: ada log yang sungguh menghasilkan baris (log semai di atas menjamin ini).
        assert await conn.fetchval("SELECT count(*) FROM audit_llm_panggilan") >= 3
        assert await conn.fetchval("SELECT count(*) FROM audit_sql_percobaan") >= 5
        assert nyata >= min(SAMPEL_LOG_NYATA, await conn.fetchval("SELECT count(*) FROM audit_logs"))
        assert await modul.isi_anak(conn, ukuran=2000, sejak_id=awal) == 0
    _jalan(uji)


def _pasang_palsu(monkeypatch, *, terisi, sisa, diperbaiki=0):
    urutan = []

    async def isi(conn, *, ukuran):
        urutan.append("kepala")
        return terisi

    async def isi_anak(conn, *, ukuran):
        urutan.append("anak")
        return diperbaiki

    async def lapor(conn):
        urutan.append("laporan")
        return sisa
    monkeypatch.setattr(modul, "isi_kepala", isi)
    monkeypatch.setattr(modul, "isi_anak", isi_anak)
    monkeypatch.setattr(modul, "laporan_sisa", lapor)
    return urutan


def test_jalankan_kode_keluar_nol_hanya_bila_semua_sisa_nol(monkeypatch, capsys):
    nol = {"kepala_kosong": 0, "tindakan_admin_kurang": 0, "anak_kurang": 0}
    urutan = _pasang_palsu(monkeypatch, terisi=12, sisa=nol, diperbaiki=4)
    assert asyncio.run(modul.jalankan(object(), 500)) == 0
    assert urutan == ["kepala", "anak", "laporan"]
    keluar = capsys.readouterr().out
    assert "log terisi: 12" in keluar and "log anak diperbaiki: 4" in keluar
    for nama in nol:
        assert f"sisa {nama}: 0" in keluar
    for kunci in nol:
        _pasang_palsu(monkeypatch, terisi=0, sisa={**nol, kunci: 2})
        assert asyncio.run(modul.jalankan(object(), 500)) == 1, kunci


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
