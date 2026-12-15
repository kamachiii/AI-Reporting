"""Pembaca tab Aktivitas, Tindakan Admin, opsi, detail, dan dashboard membaca kolom kepala nyata (Task 5).

Sebelumnya semua itu menurunkan kategori/kelas/hasil dari JSON `ai_json_filter` setiap kali dibaca. Sekarang
mereka membaca kolom `kategori`, `kelas`, `provider`, `model`, `hasil` dan tabel `audit_tindakan_admin` (migrasi 057).
Tes di sini membuktikan jawabannya IDENTIK dengan kueri lama pada data nyata, dengan membangun ulang kueri lama
dari `tests/audit_lama.py` (fotokopi ekspresi lama).

Satu transaksi bersama (modul) yang selalu di-rollback: 057 dipasang bila belum ada dan backfill
`scripts/isi_audit_log.isi_kepala` dijalankan SEKALI di dalamnya (mengisi ~20 ribu baris butuh belasan detik),
lalu setiap tes membaca data itu. Tes yang menambah baris memakai savepoint yang di-rollback. Tidak ada yang
pernah di-commit ke database dev.
"""
import asyncio
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services import admin_dashboard, audit_log_admin, audit_log_data, dashboard_banding
from app.services.audit_log_filter import susun_filter_dasar
from app.services.audit_struktur import objek_dari
from tests.audit_lama import (ADMIN_LAMA, RESULT_STATE_SQL_LAMA, kategori_lama, kelas_lama, result_state_sql_lama)

pytestmark = pytest.mark.integration

AKAR = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("isi_audit_log", AKAR / "scripts" / "isi_audit_log.py")
isi_audit_log = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(isi_audit_log)

_MIGRASI = {
    "kategori_log": AKAR / "sql" / "migrations" / "055_audit_logs_kategori_log.sql",
    "jumlah_baris_sql": AKAR / "sql" / "migrations" / "056_audit_logs_jumlah_baris_log.sql",
    "hasil": AKAR / "sql" / "migrations" / "057_audit_kepala_tindakan_admin.sql",
}
_KOLOM_BARU = ("kategori", "kelas", "provider", "model", "hasil")
LAMA_PROVIDER = "COALESCE(al.ai_json_filter->>'provider', '')"
LAMA_MODEL = "COALESCE(al.ai_json_filter->>'model', '')"
LAMA_AKSI_Q = "COALESCE(al.ai_json_filter->>'aksi', '')"


@pytest.fixture(scope="module")
def db():
    """(loop, koneksi) dalam transaksi snapshot yang di-rollback saat modul selesai; backfill sudah dijalankan."""
    from tests.test_fase1_integrasi import _conn
    loop = asyncio.new_event_loop()
    tampung = {}

    async def buka():
        conn = await _conn()
        tampung["conn"] = conn
        tx = conn.transaction(isolation="repeatable_read")
        await tx.start()
        tampung["tx"] = tx
        for kolom, berkas in _MIGRASI.items():
            if not await conn.fetchval("SELECT 1 FROM information_schema.columns "
                                       "WHERE table_name='audit_logs' AND column_name=$1", kolom):
                await conn.execute(berkas.read_text(encoding="utf-8"))
        await isi_audit_log.isi_kepala(conn)
        assert await conn.fetchval("SELECT count(*) FROM audit_logs "
                                   "WHERE kategori IS NULL OR kelas IS NULL OR hasil IS NULL") == 0

    try:
        loop.run_until_complete(buka())
        yield loop, tampung["conn"]
    finally:
        async def tutup():
            if "tx" in tampung:
                await tampung["tx"].rollback()
            if "conn" in tampung:
                await tampung["conn"].close()
        loop.run_until_complete(tutup())
        loop.close()


def _jalan(db, fungsi):
    loop, conn = db
    return loop.run_until_complete(fungsi(conn))


async def _savepoint(conn, fungsi):
    """Jalankan `fungsi` lalu batalkan semua perubahannya (savepoint di dalam transaksi modul)."""
    sp = conn.transaction()
    await sp.start()
    try:
        return await fungsi()
    finally:
        await sp.rollback()


# ---------------------------------------------------------------------------
# (a) tab Aktivitas dan Tindakan Admin
# ---------------------------------------------------------------------------
_URUT_LAMA = {"created_at": "al.created_at", "user_name": "u.username", "branch_code": "al.branch_code",
              "execution_time_ms": "al.execution_time_ms", "status": "al.status"}


async def _lama_log(conn, *, page, per_page, sumber, sort_by="created_at", sort_dir="desc", result_status=None,
                    category=None, provider=None, q=None):
    """Kueri tab Aktivitas versi LAMA (kategori, kelas, hasil, provider diturunkan dari JSON)."""
    dasar = await susun_filter_dasar(
        conn, alias="al", user_alias="u", company_code=None, branch_codes=None, branch_code=None, bounds=None,
        parsed_from=None, parsed_to=None, q=q, q_ekstra=(LAMA_PROVIDER, LAMA_MODEL))
    where, params, idx = list(dasar.where), list(dasar.params), dasar.next_idx
    if result_status:
        where.append(f"({result_state_sql_lama('al')}) = ANY(${idx}::text[])")
        params.append(result_status)
        idx += 1
    if category:
        where.append(f"{kategori_lama('al')} = ANY(${idx}::text[])")
        params.append(category)
        idx += 1
    elif sumber != "semua":
        where.append(f"{kelas_lama('al')} = '{sumber}'")
    if provider:
        where.append(f"al.ai_json_filter->>'provider' ILIKE ANY(${idx}::text[])")
        params.append([f"%{v}%" for v in provider])
        idx += 1
    klausa = "WHERE " + " AND ".join(where) if where else ""
    dari = f"FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id {klausa}"
    total = await conn.fetchval(f"SELECT COUNT(*) {dari}", *params)
    kolom = kategori_lama("al") if sort_by == "log_category" else _URUT_LAMA[sort_by]
    arah = "ASC" if sort_dir == "asc" else "DESC"
    null_order = " NULLS LAST" if sort_by == "execution_time_ms" and arah == "DESC" else ""
    baris = await conn.fetch(
        f"SELECT al.id, COALESCE(al.ai_json_filter->>'provider', '') AS ai_provider, "
        f"COALESCE(al.ai_json_filter->>'model', '') AS ai_model, {kategori_lama('al')} AS log_category, "
        f"({result_state_sql_lama('al')}) AS result_status {dari} "
        f"ORDER BY {kolom} {arah}{null_order}, al.id DESC LIMIT ${idx} OFFSET ${idx + 1}",
        *params, per_page, (page - 1) * per_page)
    return total, [dict(r) for r in baris]


async def _baru_log(conn, *, page, per_page, sumber, sort_by="created_at", sort_dir="desc", result_status=None,
                    category=None, provider=None, q=None):
    hasil = await audit_log_data.cari_log(
        conn, page=page, per_page=per_page, status=None, result_status=result_status, category=category,
        provider=provider, q=q, branch_code=None, branch_codes=None, company_code=None, bounds=None,
        parsed_from=None, parsed_to=None, sort_by=sort_by, sort_dir=sort_dir, sumber=sumber)
    kunci = ("id", "ai_provider", "ai_model", "log_category", "result_status")
    return hasil["total"], [{k: r[k] for k in kunci} for r in hasil["data"]], hasil["data"]


# Kueri lama membuka JSON seluruh ~20 ribu baris (itulah alasan kolom nyata), sekitar 1-2 detik per kueri;
# kombinasi dipilih agar tiap sumber, arah, awal/tengah/akhir/lewat-akhir halaman, dan ukuran halaman tercakup.
_HALAMAN = ((1, 10), (3, 7), (1, 200), (9999, 10))


def test_tab_aktivitas_dan_admin_identik_dengan_kueri_lama(db):
    async def uji(conn):
        # --- tab Aktivitas: sumber x arah x halaman, urutan default dan kolom urut lain ---
        perbandingan = 0
        for sumber in ("pengguna", "uji", "semua"):
            for arah in ("desc", "asc"):
                for halaman, per in _HALAMAN:
                    kw = dict(page=halaman, per_page=per, sumber=sumber, sort_dir=arah)
                    lama_total, lama_baris = await _lama_log(conn, **kw)
                    baru_total, baru_baris, _ = await _baru_log(conn, **kw)
                    assert (baru_total, baru_baris) == (lama_total, lama_baris), kw
                    perbandingan += 1
        assert lama_total > 0
        # kolom urut lain (ai_provider tidak ikut: satu log nyata punya provider '' yang kini NULL, lihat laporan)
        for sumber in ("semua",):
            for kolom in ("log_category", "execution_time_ms", "status", "branch_code", "user_name"):
                for arah in ("desc", "asc"):
                    kw = dict(page=1, per_page=60, sumber=sumber, sort_by=kolom, sort_dir=arah)
                    lama_total, lama_baris = await _lama_log(conn, **kw)
                    baru_total, baru_baris, _ = await _baru_log(conn, **kw)
                    assert (baru_total, baru_baris) == (lama_total, lama_baris), kw
        # filter hasil, kategori, provider dan pencarian bebas (q mencari juga di provider/model)
        penyedia = [r["provider"] for r in await conn.fetch(
            "SELECT DISTINCT ai_json_filter->>'provider' AS provider FROM audit_logs "
            "WHERE COALESCE(ai_json_filter->>'provider','') <> '' ORDER BY 1 LIMIT 2")]
        model = await conn.fetchval("SELECT ai_json_filter->>'model' FROM audit_logs "
                                    "WHERE COALESCE(ai_json_filter->>'model','') <> '' LIMIT 1")
        filter_ = [
            dict(result_status=["partial", "error"]), dict(result_status=["success"]),
            dict(result_status=["rejected", "other"], sumber="semua"),
            dict(category=["admin", "data_query"]), dict(category=["golden_set_eval"], sumber="pengguna"),
            dict(provider=penyedia), dict(provider=penyedia[:1], sumber="semua", result_status=["success"]),
            dict(q=penyedia[0]), dict(q=model, sumber="semua"), dict(q="tester"),
        ]
        for nomor, tambahan in enumerate(filter_):
            for arah in ("desc", "asc") if nomor < 3 else ("desc",):
                kw = {"page": 1, "per_page": 100, "sumber": "pengguna", "sort_dir": arah, **tambahan}
                lama_total, lama_baris = await _lama_log(conn, **kw)
                baru_total, baru_baris, _ = await _baru_log(conn, **kw)
                assert (baru_total, baru_baris) == (lama_total, lama_baris), kw
        assert perbandingan == 24

        # --- kunci baris respons Aktivitas tidak berubah: kolom kepala baru tidak bocor ---
        _, _, mentah = await _baru_log(conn, page=1, per_page=5, sumber="semua")
        for baris in mentah:
            assert not set(baris) & {"kategori", "kelas", "provider", "model", "hasil", "kategori_log"}, set(baris)
        assert set(mentah[0]) == {"id", "user_id", "branch_code", "prompt_text", "ai_json_filter", "generated_sql",
                                  "execution_time_ms", "status", "error_message", "created_at", "user_name",
                                  "ai_provider", "ai_model", "log_category", "result_status", "jalur_jawaban"}

        # --- tab Tindakan Admin: dict hasil sama persis dengan pemetaan lama ---
        aksi_nyata = [r["aksi"] for r in await conn.fetch(
            "SELECT DISTINCT ai_json_filter->>'aksi' AS aksi FROM audit_logs "
            "WHERE jsonb_typeof(ai_json_filter)='object' AND COALESCE(ai_json_filter->>'aksi','') <> '' "
            "AND ai_json_filter->>'category'='admin' ORDER BY 1")]
        assert aksi_nyata
        kasus_admin = [dict(), dict(aksi=aksi_nyata[:1]), dict(aksi=aksi_nyata[:3]),
                       dict(aksi=["admin_error_incident", "company_admin_assignment"]),
                       dict(result_status=["error"]), dict(result_status=["success", "partial", "error"]),
                       dict(q=aksi_nyata[0].split("-")[0]), dict(q=aksi_nyata[-1].split("-")[-1])]
        for tambahan in kasus_admin:
            for arah, halaman, per in (("desc", 1, 10), ("desc", 2, 10), ("desc", 1, 300), ("asc", 1, 10),
                                       ("asc", 9999, 10)):
                kw = dict(page=halaman, per_page=per, sort_dir=arah, **tambahan)
                lama = await _lama_admin(conn, **kw)
                baru = await audit_log_admin.cari_admin(conn, **kw)
                assert baru["total"] == lama["total"] and baru["data"] == lama["data"], kw
        semua = await audit_log_admin.cari_admin(conn, page=1, per_page=10)
        assert semua["total"] > 0
    _jalan(db, uji)


async def _lama_admin(conn, *, page, per_page, aksi=(), result_status=(), q=None, sort_dir="desc"):
    """Kueri dan pemetaan Tindakan Admin versi LAMA (aksi dari JSON, objek dari prompt_text)."""
    kat = kategori_lama("al")
    dasar = await susun_filter_dasar(
        conn, alias="al", user_alias="u", company_code=None, branch_codes=None, branch_code=None, bounds=None,
        parsed_from=None, parsed_to=None, q=q, q_ekstra=(LAMA_AKSI_Q,))
    where, params, idx = [f"{kelas_lama('al')} = 'admin'", *dasar.where], list(dasar.params), dasar.next_idx
    if aksi:
        where.append(f"COALESCE(NULLIF(al.ai_json_filter->>'aksi', ''), {kat}) = ANY(${idx}::text[])")
        params.append(list(aksi))
        idx += 1
    if result_status:
        where.append(f"({result_state_sql_lama('al')}) = ANY(${idx}::text[])")
        params.append(list(result_status))
        idx += 1
    dari = f"FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id WHERE {' AND '.join(where)}"
    total = await conn.fetchval(f"SELECT COUNT(*) {dari}", *params)
    arah = "ASC" if sort_dir == "asc" else "DESC"
    baris = await conn.fetch(
        f"SELECT al.id, al.created_at, al.user_id, u.username AS user_name, al.branch_code, "
        f"al.ai_json_filter->>'aksi' AS aksi, {kat} AS kategori, al.prompt_text, al.status, "
        f"({result_state_sql_lama('al')}) AS result_status, al.error_message {dari} "
        f"ORDER BY al.created_at {arah}, al.id DESC LIMIT ${idx} OFFSET ${idx + 1}",
        *params, per_page, (page - 1) * per_page)
    data = []
    for r in baris:
        aksi_baris = r["aksi"] if isinstance(r["aksi"], str) and r["aksi"] else None
        data.append({"id": r["id"], "created_at": r["created_at"], "user_id": r["user_id"],
                     "user_name": r["user_name"], "branch_code": r["branch_code"],
                     "aksi": aksi_baris or r["kategori"], "objek": objek_dari(r["prompt_text"]),
                     "status": r["status"], "result_status": r["result_status"],
                     "error_message": r["error_message"]})
    return {"total": total, "data": data}


# ---------------------------------------------------------------------------
# (b) dashboard
# ---------------------------------------------------------------------------
_SEKARANG = datetime(2026, 12, 15, 12, 0, tzinfo=timezone(timedelta(hours=7)))
_WIB = timezone(timedelta(hours=7))


def test_dashboard_angka_identik(db, monkeypatch):
    """Total, sukses, partial, error, rejected, other, admin_actions, chat_*, latensi (aktivitas), pembanding,
    rincian per cabang, garis waktu, dan alasan kegagalan sama persis antara ekspresi lama dan kolom nyata."""
    async def laporan(conn, **kw):
        return await admin_dashboard.dashboard_report(conn, now=_SEKARANG, **kw)

    async def semua_cabang(conn):
        return [r["branch_code"] for r in await conn.fetch(
            "SELECT branch_code FROM audit_logs WHERE branch_code IS NOT NULL AND branch_code <> '' "
            "GROUP BY 1 ORDER BY count(*) DESC LIMIT 2")]

    cabang = _jalan(db, semua_cabang)
    kasus = [dict(period="month"), dict(period="year"), dict(period="7_days"), dict(period="today"),
             dict(period="all"), dict(period="month", offset=0, branch=cabang[0]),
             dict(period="all", branch=cabang[1]),
             dict(period="custom", bounds=(datetime(2026, 9, 1, tzinfo=_WIB), datetime(2026, 10, 15, tzinfo=_WIB))),
             dict(period="custom", bounds=(datetime(2026, 11, 1, tzinfo=_WIB), datetime(2026, 12, 1, tzinfo=_WIB))),
             dict(period="custom", bounds=(datetime(2026, 8, 1, tzinfo=_WIB), datetime(2027, 1, 1, tzinfo=_WIB)),
                  branch_codes=cabang)]
    periksa = []
    for kw in kasus:
        baru = _jalan(db, lambda conn, kw=kw: laporan(conn, **kw))
        with monkeypatch.context() as m:
            m.setattr(admin_dashboard, "_STATE", RESULT_STATE_SQL_LAMA)
            m.setattr(admin_dashboard, "_ADMIN", ADMIN_LAMA)
            m.setattr(dashboard_banding, "RESULT_STATE_SQL", RESULT_STATE_SQL_LAMA)
            m.setattr(dashboard_banding, "ADMIN_SQL", ADMIN_LAMA)
            lama = _jalan(db, lambda conn, kw=kw: laporan(conn, **kw))
        for bagian in ("activity", "comparison", "branch_breakdown", "timeline", "reasons"):
            assert baru[bagian] == lama[bagian], (kw, bagian)
        periksa.append(baru["activity"])
    # bukan perbandingan kosong: data nyata punya semua jenis angka yang dijaga
    gabungan = next(a for kw, a in zip(kasus, periksa) if kw == dict(period="all"))
    for kunci in ("total", "success", "error", "admin_actions", "chat_total", "chat_success"):
        assert gabungan[kunci] > 0, kunci
    assert gabungan["chat_avg_latency_ms"] is not None and gabungan["chat_p95_latency_ms"] is not None
    assert gabungan["admin_actions"] + gabungan["chat_total"] == gabungan["total"]


def test_is_admin_dashboard_hanya_kategori_admin_bukan_kelas_admin(db):
    """Kelas admin juga memuat insiden galat/penugasan/registri/konfigurasi; angka dashboard tidak boleh berubah."""
    async def uji(conn):
        beda = await conn.fetchrow(
            "SELECT count(*) FILTER (WHERE kategori = 'admin') AS kategori_admin, "
            "count(*) FILTER (WHERE kelas = 'admin') AS kelas_admin FROM audit_logs")
        assert beda["kelas_admin"] > beda["kategori_admin"] > 0
        lama = await conn.fetchval(f"SELECT count(*) FROM audit_logs WHERE {ADMIN_LAMA}")
        assert lama == beda["kategori_admin"]
    _jalan(db, uji)


# ---------------------------------------------------------------------------
# (c) LEFT JOIN: log admin tanpa baris anak dan log tanpa pengguna tetap tampil
# ---------------------------------------------------------------------------
async def _semai(conn, cabang, isi, status="success", prompt="[uji-aksi] objek uji", user_id=None):
    import json
    from app.services.audit_struktur import kepala_dari_log, tindakan_admin
    kepala = kepala_dari_log(ai_json=isi, status=status)
    id_log = await conn.fetchval(
        "INSERT INTO audit_logs (branch_code, user_id, prompt_text, ai_json_filter, status, kategori, kelas, "
        "provider, model, jalur_jawaban, hasil) VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7, $8, $9, $10, $11) "
        "RETURNING id", cabang, user_id, prompt, json.dumps(isi), status, kepala.kategori, kepala.kelas,
        kepala.provider, kepala.model, kepala.jalur_jawaban, kepala.hasil)
    return id_log, kepala, tindakan_admin(ai_json=isi, prompt_text=prompt, kategori=kepala.kategori)


async def _cabang_uji(conn):
    from tests.test_fase1_integrasi import _cabang_dan_sumber
    return (await _cabang_dan_sumber(conn))[0]


def test_log_admin_tanpa_baris_tindakan_tetap_tampil(db):
    async def uji(conn):
        cabang = await _cabang_uji(conn)
        ada, _, (aksi, objek) = await _semai(conn, cabang, {"category": "admin", "aksi": "unik-xyz"})
        await conn.execute("INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, $2, $3)",
                           ada, aksi, objek)
        hilang, _, _ = await _semai(conn, cabang, {"category": "admin", "aksi": "unik-xyz"})       # anak gagal tertulis
        kategori_saja, _, _ = await _semai(conn, cabang, {"category": "platform_admin_registry"},
                                           prompt="[x] registri-uji")
        bukan_admin, _, _ = await _semai(conn, cabang, {"category": "data_query"})
        hasil = await audit_log_admin.cari_admin(conn, page=1, per_page=50, branch_code=cabang)
        per_id = {r["id"]: r for r in hasil["data"]}
        assert set(per_id) == {ada, hilang, kategori_saja} and hasil["total"] == 3 and bukan_admin not in per_id
        # dengan anak: aksi/objek dari tabel anak; tanpa anak: aksi = kategori, objek dari prompt_text
        assert per_id[ada]["aksi"] == "unik-xyz" and per_id[ada]["objek"] == "objek uji"
        assert per_id[hilang]["aksi"] == "admin" and per_id[hilang]["objek"] == "objek uji"
        assert per_id[kategori_saja]["aksi"] == "platform_admin_registry"
        assert per_id[kategori_saja]["objek"] == "registri-uji"
        # filter aksi dan pencarian bebas memakai aksi yang sama dengan tampilan
        satu = await audit_log_admin.cari_admin(conn, page=1, per_page=50, branch_code=cabang, aksi=["unik-xyz"])
        assert [r["id"] for r in satu["data"]] == [ada] and satu["total"] == 1
        kat = await audit_log_admin.cari_admin(conn, page=1, per_page=50, branch_code=cabang, aksi=["admin"])
        assert [r["id"] for r in kat["data"]] == [hilang]
        cari = await audit_log_admin.cari_admin(conn, page=1, per_page=50, branch_code=cabang, q="unik-xyz")
        assert [r["id"] for r in cari["data"]] == [ada]
    _jalan(db, lambda conn: _savepoint(conn, lambda: uji(conn)))


def test_log_tanpa_user_id_tetap_tampil_di_aktivitas_dan_admin(db):
    async def uji(conn):
        cabang = await _cabang_uji(conn)
        akun = await conn.fetchval("INSERT INTO users (username, password_hash, role) VALUES ('uji_task5', 'x', "
                                   "'admin') RETURNING id")
        tanpa_user, _, _ = await _semai(conn, cabang, {"category": "data_query"})
        dengan_user, _, _ = await _semai(conn, cabang, {"category": "data_query"}, user_id=akun)
        admin_tanpa_user, _, (aksi, objek) = await _semai(conn, cabang, {"category": "admin", "aksi": "uji-aksi"})
        await conn.execute("INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, $2, $3)",
                           admin_tanpa_user, aksi, objek)
        # cabang uji terpisah dari trafik nyata; saring lewat branch_code
        hasil = await audit_log_data.cari_log(
            conn, page=1, per_page=50, status=None, result_status=None, category=None, provider=None, q=None,
            branch_code=cabang, branch_codes=None, company_code=None, bounds=None, parsed_from=None,
            parsed_to=None, sort_by="created_at", sort_dir="desc", sumber="pengguna")
        per_id = {r["id"]: r for r in hasil["data"]}
        assert set(per_id) == {tanpa_user, dengan_user} and hasil["total"] == 2
        assert per_id[tanpa_user]["user_name"] is None and per_id[dengan_user]["user_name"] == "uji_task5"
        admin = await audit_log_admin.cari_admin(conn, page=1, per_page=50, branch_code=cabang)
        assert [r["id"] for r in admin["data"]] == [admin_tanpa_user]
        assert admin["data"][0]["user_id"] is None and admin["data"][0]["user_name"] is None
        # data nyata: seluruh log tanpa user_id ikut terhitung di tab Aktivitas (sumber semua)
        nyata = await conn.fetchval("SELECT count(*) FROM audit_logs WHERE user_id IS NULL AND kelas <> 'admin'")
        dihitung = await conn.fetchval(
            "SELECT count(*) FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id "
            "WHERE al.user_id IS NULL AND al.kelas <> 'admin'")
        assert nyata == dihitung and nyata > 0
        semua = await audit_log_data.cari_log(
            conn, page=1, per_page=10, status=None, result_status=None, category=None, provider=None, q=None,
            branch_code=None, branch_codes=None, company_code=None, bounds=None, parsed_from=None,
            parsed_to=None, sort_by="created_at", sort_dir="desc", sumber="semua")
        total_semua = await conn.fetchval("SELECT count(*) FROM audit_logs")
        assert semua["total"] == total_semua                       # tidak ada baris hilang karena JOIN
    _jalan(db, lambda conn: _savepoint(conn, lambda: uji(conn)))


# ---------------------------------------------------------------------------
# (d) opsi filter dan detail
# ---------------------------------------------------------------------------
def test_opsi_provider_dan_kategori_sama_dengan_daftar_lama(db):
    async def uji(conn):
        lama_provider = [r["value"] for r in await conn.fetch(
            "SELECT DISTINCT ai_json_filter->>'provider' AS value FROM audit_logs "
            "WHERE COALESCE(ai_json_filter->>'provider','') <> '' ORDER BY value")]
        lama_kategori = [r["value"] for r in await conn.fetch(
            "SELECT DISTINCT COALESCE(ai_json_filter->>'category',ai_json_filter->>'mode','data_query') AS value "
            "FROM audit_logs ORDER BY value")]
        audit_log_data._cache_opsi.clear()
        try:
            opsi = await audit_log_data.opsi_log(conn)
        finally:
            audit_log_data._cache_opsi.clear()
        assert opsi["providers"] == lama_provider and opsi["categories"] == lama_kategori
        assert len(lama_provider) >= 2 and len(lama_kategori) >= 5
        assert "" not in opsi["providers"] and None not in opsi["providers"] and None not in opsi["categories"]
    _jalan(db, uji)


def test_detail_membaca_kolom_nyata_dan_kuncinya_tidak_berubah(db):
    async def uji(conn):
        kolom = {r["column_name"] for r in await conn.fetch(
            "SELECT column_name FROM information_schema.columns WHERE table_name='audit_logs'")}
        diharapkan = (kolom - {"kategori_log", *_KOLOM_BARU}) | {
            "user_name", "ai_provider", "ai_model", "log_category", "result_status", "jalur_jawaban", "insiden"}
        contoh = await conn.fetch(
            "SELECT DISTINCT ON (kategori) id FROM audit_logs ORDER BY kategori, id DESC")
        assert len(contoh) >= 5
        for baris in contoh:
            detail = await audit_log_data.detail_log(conn, baris["id"])
            assert set(detail) == diharapkan, set(detail) ^ diharapkan
            lama = await conn.fetchrow(
                f"SELECT COALESCE(ai_json_filter->>'provider','') AS p, COALESCE(ai_json_filter->>'model','') AS m, "
                f"{kategori_lama()} AS k, ({result_state_sql_lama()}) AS h FROM audit_logs WHERE id = $1", baris["id"])
            assert (detail["ai_provider"], detail["ai_model"], detail["log_category"], detail["result_status"]) \
                == (lama["p"], lama["m"], lama["k"], lama["h"])
    _jalan(db, uji)
