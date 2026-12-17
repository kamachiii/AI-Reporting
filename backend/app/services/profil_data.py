"""Profil data baca-saja per sumber (Fase 2.1).

Dasar usulan definisi (2.2): tabel mana yang berisi transaksi, berapa barisnya per tahun, dan bagaimana sebaran
flag-nya. Kolom diklasifikasi dari tipe di snapshot skema (tanpa daftar nama tabel tenant mana pun):

- tanggal: date/datetime/timestamp (termasuk `Nullable(DateTime64(3))`, `Date32`);
- nominal: numeric/decimal/float/money (bilangan bulat tidak dihitung: biasanya id atau kuantitas);
- flag: boolean/bool/bit.

Jenis baris profil: `tabel` (jumlah baris), `tanggal` (terisi/min/maks per kolom tanggal), `nominal`
(terisi/total/min/maks), `per_tahun` (baris dan total nominal per tahun kolom tanggal utama), `flag` (sebaran
true/false/null per tahun).

Tabel kandidat punya kolom tanggal dan minimal satu kolom nominal atau flag. Profil satu tabel terdiri dari
beberapa SQL agregat yang disusun sebagai AST sqlglot dari nama fisik di snapshot, lalu dijalankan lewat
`verify_and_execute` (verifier keamanan penuh, EXPLAIN, batas baris dan waktu yang sama dengan chat). SQL yang
ditolak verifier dicatat sebagai `ditolak` dengan alasannya, bukan dicoba jalur lain.

Hasil disimpan di core DB (`profil_data`, migrasi 052) bersama `revisi_skema`: sidik kolom tabel saat diprofil.
Bila snapshot skema berubah, profil lama ditandai basi.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Awaitable, Callable

from sqlglot import exp

from app.services.galat_domain import Bentrok
from app.services.kamus_nama import kamus_nama

logger = logging.getLogger(__name__)

MAKS_TABEL_PER_PANGGILAN = 10
MAKS_FLAG_PER_TABEL = 12
MAKS_NOMINAL_PER_TABEL = 20
MAKS_TAHUN = 60

_PEMBUNGKUS = re.compile(r"^(?:nullable|lowcardinality)\((.*)\)$")
_TANGGAL_TIDAK_UTAMA = ("update", "create", "input", "edit", "modif", "entry", "insert", "cetak", "print",
                        "login", "sync", "approve", "posting", "batal", "hapus", "delete")
_TANGGAL_UTAMA = ("tanggal", "tgl", "date")


class ProfilTidakTersedia(Bentrok):
    """Sumber atau snapshot skema tidak tersedia untuk diprofil (409)."""


def tipe_dasar(tipe: Any) -> str:
    t = str(tipe or "").strip().lower()
    while True:
        m = _PEMBUNGKUS.match(t)
        if not m:
            return t
        t = m.group(1).strip()


def jenis_kolom(tipe: Any) -> str | None:
    """'tanggal' | 'nominal' | 'flag' | None dari tipe kolom snapshot (semua engine)."""
    t = tipe_dasar(tipe)
    if not t:
        return None
    if t in ("boolean", "bool", "bit"):
        return "flag"
    if (t.startswith("date") or t.startswith("timestamp") or t in ("smalldatetime", "datetimeoffset")
            or t.startswith("datetime")):
        return "tanggal"
    if (t.startswith(("numeric", "decimal", "float", "money", "smallmoney", "real", "double"))
            or t == "number"):
        return "nominal"
    return None


def tanggal_utama(kolom_tanggal: list[str]) -> str | None:
    """Kolom tanggal transaksi: nama bertanda tanggal yang bukan tanggal audit (update/create/...)."""
    if not kolom_tanggal:
        return None

    def bukan_audit(nama: str) -> bool:
        n = nama.lower()
        return not any(k in n for k in _TANGGAL_TIDAK_UTAMA)

    for nama in kolom_tanggal:
        if bukan_audit(nama) and any(k in nama.lower() for k in _TANGGAL_UTAMA):
            return nama
    for nama in kolom_tanggal:
        if bukan_audit(nama):
            return nama
    return kolom_tanggal[0]


def revisi_tabel(info: dict | None) -> str:
    """Sidik kolom tabel (nama dan tipe, urut nama). Berubah bila kolom ditambah, dihapus, atau berganti tipe."""
    kolom = sorted(f"{c.get('name')}:{tipe_dasar(c.get('type'))}"
                   for c in (info or {}).get("columns") or [] if c.get("name"))
    return hashlib.sha256("\n".join(kolom).encode("utf-8")).hexdigest()[:32]


def struktur_tabel(nama: str, info: dict | None) -> dict:
    kelompok: dict[str, list[str]] = {"tanggal": [], "nominal": [], "flag": []}
    for c in (info or {}).get("columns") or []:
        jenis = jenis_kolom(c.get("type"))
        if jenis and c.get("name"):
            kelompok[jenis].append(str(c["name"]))
    return {"tabel": nama, **kelompok, "tanggal_utama": tanggal_utama(kelompok["tanggal"]),
            "revisi": revisi_tabel(info)}


def kandidat_tabel(skema: dict) -> list[dict]:
    """Tabel ber-kolom tanggal dan minimal satu kolom nominal atau flag, urut nama. Tanpa akses database."""
    hasil = []
    for nama, info in sorted((skema.get("tables") or {}).items(), key=lambda kv: str(kv[0]).lower()):
        s = struktur_tabel(str(nama), info)
        if s["tanggal"] and (s["nominal"] or s["flag"]):
            hasil.append(s)
    return hasil


# ---------------------------------------------------------------- penyusunan SQL

def _kolom(nama: str) -> exp.Column:
    return exp.column(nama, quoted=True)


def _tabel(nama: str) -> exp.Table:
    return exp.Table(this=exp.to_identifier(nama, quoted=True))


def susun_sql_profil(struktur: dict, dialect: str) -> list[tuple[str, str | None, str]]:
    """[(jenis, kolom, sql)] untuk satu tabel; kolom None berarti profil tingkat tabel."""
    tabel = struktur["tabel"]
    utama = struktur["tanggal_utama"]
    nominal = struktur["nominal"][:MAKS_NOMINAL_PER_TABEL]
    keluaran: list[tuple[str, str | None, str]] = []

    pilih = [exp.Count(this=exp.Star()).as_("jumlah_baris")]
    for i, t in enumerate(struktur["tanggal"]):
        pilih += [exp.Count(this=_kolom(t)).as_(f"t{i}_terisi"), exp.Min(this=_kolom(t)).as_(f"t{i}_min"),
                  exp.Max(this=_kolom(t)).as_(f"t{i}_maks")]
    keluaran.append(("tabel", None, exp.select(*pilih).from_(_tabel(tabel)).sql(dialect=dialect)))

    if nominal:
        pilih = []
        for i, n in enumerate(nominal):
            pilih += [exp.Count(this=_kolom(n)).as_(f"n{i}_terisi"), exp.Sum(this=_kolom(n)).as_(f"n{i}_total"),
                      exp.Min(this=_kolom(n)).as_(f"n{i}_min"), exp.Max(this=_kolom(n)).as_(f"n{i}_maks")]
        keluaran.append(("nominal", None, exp.select(*pilih).from_(_tabel(tabel)).sql(dialect=dialect)))

    if utama:
        tahun = exp.Year(this=_kolom(utama))
        pilih = [tahun.copy().as_("tahun"), exp.Count(this=exp.Star()).as_("jumlah")]
        pilih += [exp.Sum(this=_kolom(n)).as_(f"n{i}_total") for i, n in enumerate(nominal)]
        sql = exp.select(*pilih).from_(_tabel(tabel)).group_by(tahun.copy()).limit(MAKS_TAHUN + 1)
        keluaran.append(("per_tahun", utama, sql.sql(dialect=dialect)))
        for f in struktur["flag"][:MAKS_FLAG_PER_TABEL]:
            sql = (exp.select(tahun.copy().as_("tahun"), _kolom(f).as_("nilai"),
                              exp.Count(this=exp.Star()).as_("jumlah"))
                   .from_(_tabel(tabel)).group_by(tahun.copy(), _kolom(f)).limit(MAKS_TAHUN * 3 + 1))
            keluaran.append(("flag", f, sql.sql(dialect=dialect)))
    return keluaran


# ---------------------------------------------------------------- pembacaan hasil

def _baris_dict(hasil: dict) -> list[dict]:
    kolom = hasil.get("columns") or []
    return [dict(zip(kolom, baris, strict=True)) for baris in hasil.get("rows") or []]


def _angka(nilai):
    if nilai is None or isinstance(nilai, (int, float)):
        return nilai
    try:
        teks = str(nilai)
        return int(teks) if re.fullmatch(r"-?\d+", teks) else float(teks)
    except (TypeError, ValueError):
        return nilai


def _tahun(nilai) -> int | None:
    try:
        return int(float(nilai))
    except (TypeError, ValueError):
        return None


def _nilai_flag(nilai) -> str:
    if nilai is None:
        return "null"
    if isinstance(nilai, bool):
        return "true" if nilai else "false"
    teks = str(nilai).strip().lower()
    if teks in ("1", "true", "t"):
        return "true"
    if teks in ("0", "false", "f"):
        return "false"
    return teks


def baca_hasil(jenis: str, kolom: str | None, struktur: dict, hasil: dict) -> list[dict]:
    """Ubah hasil SQL profil menjadi baris `profil_data` {jenis, kolom, statistik}."""
    baris = _baris_dict(hasil)
    if jenis == "tabel":
        b = baris[0] if baris else {}
        keluaran = [{"jenis": "tabel", "kolom": None, "statistik": {
            "jumlah_baris": _angka(b.get("jumlah_baris")), "tanggal_utama": struktur["tanggal_utama"],
            "kolom_tanggal": struktur["tanggal"], "kolom_nominal": struktur["nominal"],
            "kolom_flag": struktur["flag"]}}]
        for i, t in enumerate(struktur["tanggal"]):
            keluaran.append({"jenis": "tanggal", "kolom": t, "statistik": {
                "terisi": _angka(b.get(f"t{i}_terisi")), "min": b.get(f"t{i}_min"), "maks": b.get(f"t{i}_maks")}})
        return keluaran
    if jenis == "nominal":
        b = baris[0] if baris else {}
        return [{"jenis": "nominal", "kolom": n, "statistik": {
            "terisi": _angka(b.get(f"n{i}_terisi")), "total": _angka(b.get(f"n{i}_total")),
            "min": _angka(b.get(f"n{i}_min")), "maks": _angka(b.get(f"n{i}_maks"))}}
            for i, n in enumerate(struktur["nominal"][:MAKS_NOMINAL_PER_TABEL])]
    if jenis == "per_tahun":
        per_tahun = {}
        for b in baris:
            th = _tahun(b.get("tahun"))
            per_tahun["null" if th is None else str(th)] = {
                "jumlah": _angka(b.get("jumlah")),
                "nominal": {n: _angka(b.get(f"n{i}_total"))
                            for i, n in enumerate(struktur["nominal"][:MAKS_NOMINAL_PER_TABEL])}}
        return [{"jenis": "per_tahun", "kolom": kolom, "statistik": {
            "per_tahun": per_tahun, "terpotong": len(baris) > MAKS_TAHUN}}]
    # flag
    per_tahun: dict[str, dict[str, int]] = {}
    for b in baris:
        th = _tahun(b.get("tahun"))
        sel = per_tahun.setdefault("null" if th is None else str(th), {})
        kunci = _nilai_flag(b.get("nilai"))
        sel[kunci] = sel.get(kunci, 0) + (_angka(b.get("jumlah")) or 0)
    return [{"jenis": "flag", "kolom": kolom, "statistik": {
        "tanggal_utama": struktur["tanggal_utama"], "per_tahun": per_tahun,
        "terpotong": len(baris) > MAKS_TAHUN * 3}}]


Jalankan = Callable[..., Awaitable[dict]]


async def profil_satu_tabel(struktur: dict, *, pool_tenant, schema_config: dict, kb_forbidden,
                            dialect: str, jalankan: Jalankan) -> list[dict]:
    """Jalankan SQL profil satu tabel lewat `jalankan` (verify_and_execute). Tidak pernah melempar galat SQL:
    penolakan verifier dicatat `ditolak`, galat eksekusi dicatat `galat` dengan nama jenis galatnya."""
    keluaran: list[dict] = []
    for jenis, kolom, sql in susun_sql_profil(struktur, dialect):
        try:
            hasil = await jalankan(pool_tenant, sql, schema_config, kb_forbidden=kb_forbidden)
        except Exception as e:  # galat driver per engine beragam; dicatat per SQL, profil tabel lain jalan terus
            logger.warning("profil %s.%s (%s) gagal: %s", struktur["tabel"], kolom or "*", jenis, type(e).__name__)
            keluaran.append({"jenis": jenis, "kolom": kolom, "status": "galat",
                             "alasan": f"Eksekusi gagal ({type(e).__name__}).", "statistik": {"sql": sql}})
            continue
        verdict = hasil.get("verdict") or {}
        if not verdict.get("ok"):
            keluaran.append({"jenis": jenis, "kolom": kolom, "status": "ditolak",
                             "alasan": f"Verifier menolak ({verdict.get('gate')}): {verdict.get('reason')}",
                             "statistik": {"sql": sql}})
            continue
        for b in baca_hasil(jenis, kolom, struktur, hasil.get("result") or {}):
            keluaran.append({**b, "status": "ok", "alasan": None})
    return keluaran


# ---------------------------------------------------------------- core DB

_SQL_TENANT_SUMBER = (
    "SELECT branch_code FROM tenants WHERE db_connection_id = $1 AND is_active = TRUE "
    "ORDER BY updated_at DESC LIMIT 1")

_SQL_SIMPAN = """
INSERT INTO profil_data (db_connection_id, tabel, kolom, jenis, statistik, status, alasan, revisi_skema,
                         diprofil_oleh, diprofil_pada)
VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7, $8, $9, now())
ON CONFLICT (db_connection_id, tabel, (coalesce(kolom, '')), jenis) DO UPDATE SET
    statistik = EXCLUDED.statistik, status = EXCLUDED.status, alasan = EXCLUDED.alasan,
    revisi_skema = EXCLUDED.revisi_skema, diprofil_oleh = EXCLUDED.diprofil_oleh, diprofil_pada = now()
"""


def _json_aman(nilai):
    return json.dumps(nilai, default=str, ensure_ascii=False)


async def _konteks_tenant(core_pool, db_connection_id: int):
    from app.services.chat_pipeline import TenantTidakAda, _parse_schema_config, _siapkan_skema_efektif, \
        resolve_tenant
    from app.services.database_source import validate_snapshot
    from app.services.knowledge_base import parse_stored_kb

    branch = await core_pool.fetchval(_SQL_TENANT_SUMBER, db_connection_id)
    if branch is None:
        raise ProfilTidakTersedia("Sumber data tidak dipakai tenant aktif mana pun.")
    try:
        tenant = await resolve_tenant(core_pool, branch)
    except TenantTidakAda as e:
        raise ProfilTidakTersedia(str(e)) from e
    skema = _parse_schema_config(tenant.get("schema_config_json"))
    if not skema.get("tables"):
        raise ProfilTidakTersedia("Snapshot skema sumber ini belum ada; muat skema dari menu tenant terlebih dahulu.")
    validate_snapshot(tenant, skema)
    kb = parse_stored_kb(tenant.get("knowledge_base"))
    dilarang = kb.get("tabel_dilarang") or []
    # Seperti katalog admin: seluruh snapshot, bukan allowlist chat (`tabel_diizinkan` membatasi prompt model).
    # `tabel_dilarang` dan `kolom_dikecualikan` tetap dibuang, jadi tidak diprofil dan ditolak verifier.
    skema_efektif, _ = _siapkan_skema_efektif(skema, dilarang, [], kb.get("kolom_dikecualikan") or [],
                                              allow_large_schema=True)
    return tenant, skema_efektif, skema_efektif, dilarang


async def kandidat_sumber(core_pool, db_connection_id: int) -> list[dict]:
    """Kandidat tabel dari snapshot skema terbaru, tanpa menyentuh database tenant."""
    _tenant, skema, _efektif, _dilarang = await _konteks_tenant(core_pool, db_connection_id)
    return kandidat_tabel(skema)


async def jalankan_profil(core_pool, db_connection_id: int, tabel: list[str], user_id: int | None, *,
                          pool_manager=None, jalankan: Jalankan | None = None) -> dict:
    """Profil tabel yang diminta (maks MAKS_TABEL_PER_PANGGILAN), simpan, dan kembalikan ringkasannya."""
    from app.services.database_source import _tenant, current_dialect, source_from_tenant, source_scope

    if not tabel:
        raise ValueError("Pilih minimal satu tabel untuk diprofil.")
    if len(tabel) > MAKS_TABEL_PER_PANGGILAN:
        raise ValueError(f"Paling banyak {MAKS_TABEL_PER_PANGGILAN} tabel per permintaan.")
    tenant, skema, skema_efektif, dilarang = await _konteks_tenant(core_pool, db_connection_id)
    kamus = kamus_nama(skema)
    fisik = []
    for nama in tabel:
        f = kamus.tabel(nama)
        if f is None:
            raise ValueError(f"Tabel '{nama}' tidak ada di snapshot skema sumber ini (atau namanya ambigu).")
        fisik.append(f)
    if jalankan is None:
        from app.services.query_executor import verify_and_execute as jalankan
    if pool_manager is None:
        from app.services.tenant_pool import get_tenant_pool_manager
        pool_manager = get_tenant_pool_manager()

    ringkasan = []
    token = _tenant.set(tenant)
    try:
        with source_scope(source_from_tenant(tenant)):
            dialect = current_dialect()
            pool_tenant = await pool_manager.get_pool(tenant)
            for nama in dict.fromkeys(fisik):
                struktur = struktur_tabel(nama, kamus.info(nama))
                baris = await profil_satu_tabel(struktur, pool_tenant=pool_tenant, schema_config=skema_efektif,
                                                kb_forbidden=dilarang, dialect=dialect, jalankan=jalankan)
                async with core_pool.acquire() as conn:
                    async with conn.transaction():
                        await conn.execute("DELETE FROM profil_data WHERE db_connection_id = $1 AND tabel = $2",
                                           db_connection_id, nama)
                        for b in baris:
                            await conn.execute(_SQL_SIMPAN, db_connection_id, nama, b["kolom"], b["jenis"],
                                               _json_aman(b["statistik"]), b["status"], b["alasan"],
                                               struktur["revisi"], user_id)
                ringkasan.append({"tabel": nama, "ok": sum(b["status"] == "ok" for b in baris),
                                  "ditolak": sum(b["status"] == "ditolak" for b in baris),
                                  "galat": sum(b["status"] == "galat" for b in baris)})
    finally:
        _tenant.reset(token)
    return {"db_connection_id": db_connection_id, "tabel": ringkasan}


async def daftar_profil(core_pool, db_connection_id: int, tabel: str | None = None) -> list[dict]:
    """Profil tersimpan; `basi` True bila kolom tabel di snapshot skema terbaru sudah berbeda."""
    _tenant, skema, _efektif, _dilarang = await _konteks_tenant(core_pool, db_connection_id)
    kamus = kamus_nama(skema)
    if tabel is not None:
        fisik = kamus.tabel(tabel)
        if fisik is None:
            raise ValueError(f"Tabel '{tabel}' tidak ada di snapshot skema sumber ini (atau namanya ambigu).")
        rows = await core_pool.fetch(
            "SELECT tabel, kolom, jenis, statistik, status, alasan, revisi_skema, diprofil_pada FROM profil_data "
            "WHERE db_connection_id = $1 AND tabel = $2 ORDER BY jenis, kolom NULLS FIRST", db_connection_id, fisik)
    else:
        rows = await core_pool.fetch(
            "SELECT tabel, kolom, jenis, statistik, status, alasan, revisi_skema, diprofil_pada FROM profil_data "
            "WHERE db_connection_id = $1 ORDER BY tabel, jenis, kolom NULLS FIRST", db_connection_id)
    revisi = {}
    hasil = []
    for r in rows:
        d = dict(r)
        if d["tabel"] not in revisi:
            info = kamus.info(d["tabel"])
            revisi[d["tabel"]] = revisi_tabel(info) if info is not None else None
        if isinstance(d["statistik"], str):
            d["statistik"] = json.loads(d["statistik"])
        d["basi"] = d.pop("revisi_skema") != revisi[d["tabel"]]
        d["diprofil_pada"] = d["diprofil_pada"].isoformat() if d["diprofil_pada"] else None
        hasil.append(d)
    return hasil
