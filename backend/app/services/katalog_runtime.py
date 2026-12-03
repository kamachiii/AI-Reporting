"""Katalog data saat chat berjalan (fase 4 RANCANGAN-DATASET-DAN-METRIK).

Tiga tugas, semuanya deterministik:
1. `muat_katalog_runtime`: dataset aktif + metrik **disahkan** untuk satu sumber, divalidasi ulang terhadap
   skema efektif pengguna (izin role). Dataset yang tabel/kolom/filter-nya di luar izin, atau tidak lagi cocok
   dengan skema, dilewati utuh: filter wajib tidak boleh setengah diterapkan.
2. `teks_prompt`: ringkasan katalog untuk system prompt (nama, grain, tanggal, dimensi, metrik).
3. `perluas_rujukan`: SQL model yang menulis `FROM <kode_dataset>` diganti subquery dataset (proyeksi kolom
   yang diizinkan + filter wajib) **sebelum** verifier. Jadi filter batal/retur tidak bisa terlupa, dan SQL
   hasil perluasan tetap melewati verifier yang sama dengan SQL bebas.

Tanpa rujukan dataset, SQL dikembalikan apa adanya (tidak di-render ulang oleh sqlglot).
"""
from __future__ import annotations

import hashlib
import json
import logging
from collections import OrderedDict
from copy import deepcopy

import sqlglot
from sqlglot import exp

from app.services import katalog_definisi as kd

logger = logging.getLogger(__name__)

MAKS_DATASET_PROMPT = 20
MAKS_METRIK_PER_DATASET = 15
# Batas total teks katalog di system prompt. Dataset yang melewati batas tidak dimuat dan disebut jumlahnya,
# supaya katalog besar tidak menggusur skema efektif dan instruksi lain dari konteks model.
MAKS_KARAKTER_PROMPT = 12000

# Review 3.17: hasil validasi katalog disimpan per (sumber, dialek, skema efektif, tanda versi katalog). Tanda
# versi dibaca tiap permintaan (satu query ringan), jadi perubahan admin langsung berlaku tanpa menunggu kedaluwarsa.
# Setiap UPDATE dataset/metrik menyetel updated_at dan setiap DELETE mengubah jumlah baris (katalog_data.py).
MAKS_CACHE_KATALOG = 64
_cache_katalog: OrderedDict = OrderedDict()

_SQL_TANDA_KATALOG = (
    "SELECT (SELECT count(*) FROM dataset WHERE db_connection_id = $1) AS jumlah_dataset, "
    "(SELECT max(updated_at) FROM dataset WHERE db_connection_id = $1) AS ubah_dataset, "
    "(SELECT count(*) FROM metrik m JOIN dataset d ON d.id = m.dataset_id WHERE d.db_connection_id = $1) "
    "AS jumlah_metrik, "
    "(SELECT max(m.updated_at) FROM metrik m JOIN dataset d ON d.id = m.dataset_id "
    "WHERE d.db_connection_id = $1) AS ubah_metrik")


def _sidik_skema(katalog_skema: dict) -> str:
    return hashlib.sha256(json.dumps(katalog_skema, sort_keys=True, default=str).encode()).hexdigest()


def kosongkan_cache_katalog() -> None:
    _cache_katalog.clear()


def katalog_dari_skema(skema_tabel: dict) -> dict:
    """Skema efektif ({tabel: {columns: [{name}]}}) -> bentuk katalog yang dipakai katalog_definisi."""
    hasil = {}
    for nama, info in (skema_tabel or {}).items():
        kolom = [c.get("name") for c in (info or {}).get("columns") or [] if c.get("name")]
        hasil[str(nama).lower()] = {"nama": nama, "tipe": (info or {}).get("type") or "tabel", "kolom": kolom}
    return hasil


async def muat_katalog_runtime(pool, db_connection_id: int | None, skema_tabel: dict, dialect: str) -> dict:
    """{kode_dataset: {...definisi siap pakai...}}. Gagal baca = katalog kosong (chat tetap jalan)."""
    if not db_connection_id or not skema_tabel:
        return {}
    katalog_skema = katalog_dari_skema(skema_tabel)
    try:
        if not await pool.fetchval("SELECT to_regclass('public.dataset') IS NOT NULL"):
            return {}
        tanda = await pool.fetchrow(_SQL_TANDA_KATALOG, db_connection_id)
        kunci = (db_connection_id, dialect, _sidik_skema(katalog_skema),
                 tuple(str(tanda[k]) for k in ("jumlah_dataset", "ubah_dataset", "jumlah_metrik", "ubah_metrik")))
        if kunci in _cache_katalog:
            _cache_katalog.move_to_end(kunci)
            return deepcopy(_cache_katalog[kunci])
        baris_ds = await pool.fetch(
            "SELECT id, kode, nama, deskripsi, sumber_sql_from, filter_wajib, kolom_tanggal, grain, dimensi, versi "
            "FROM dataset WHERE db_connection_id = $1 AND aktif ORDER BY kode", db_connection_id)
        if not baris_ds:
            _simpan_cache(kunci, {})
            return {}
        baris_m = await pool.fetch(
            "SELECT id, dataset_id, kode, nama, sinonim, deskripsi, ekspresi, aditif, satuan, versi "
            "FROM metrik WHERE dataset_id = ANY($1::int[]) AND aktif AND status = 'disahkan' ORDER BY kode",
            [r["id"] for r in baris_ds])
    except Exception as e:  # katalog adalah tambahan; kegagalan baca dicatat, bukan disamarkan
        logger.warning("Katalog runtime gagal dimuat untuk sumber %s: %s", db_connection_id, type(e).__name__)
        return {}

    from app.services.katalog_data import _json
    metrik_per_ds: dict[int, list] = {}
    for m in baris_m:
        metrik_per_ds.setdefault(m["dataset_id"], []).append(m)

    hasil = {}
    for d in baris_ds:
        mentah = metrik_per_ds.get(d["id"]) or []
        if not mentah:
            continue  # hanya dataset yang punya metrik disahkan yang ditawarkan ke AI
        data = {k: d[k] for k in ("kode", "nama", "deskripsi", "sumber_sql_from", "kolom_tanggal", "grain")}
        data["filter_wajib"] = _json(d["filter_wajib"]) or []
        data["dimensi"] = _json(d["dimensi"]) or []
        try:
            definisi = kd.periksa_dataset(data, katalog_skema, dialect)
            sql = kd.susun_sql_dataset(definisi, dialect)
        except kd.DefinisiTidakValid as e:
            logger.info("Dataset %s dilewati untuk skema efektif ini: %s", d["kode"], e)
            continue
        metrik = []
        for m in mentah:
            try:
                periksa = kd.periksa_metrik({
                    "kode": m["kode"], "nama": m["nama"], "satuan": m["satuan"], "aditif": m["aditif"],
                    "ekspresi": m["ekspresi"], "sinonim": _json(m["sinonim"]) or [],
                    "deskripsi": m["deskripsi"]}, definisi["_kolom"], dialect)
            except kd.DefinisiTidakValid as e:
                logger.info("Metrik %s.%s dilewati: %s", d["kode"], m["kode"], e)
                continue
            metrik.append({**periksa, "id": m["id"], "versi": m["versi"]})
        if not metrik:
            continue
        hasil[definisi["kode"]] = {
            "id": d["id"], "kode": definisi["kode"], "nama": definisi["nama"], "versi": d["versi"],
            "deskripsi": definisi.get("deskripsi") or "", "grain": definisi["grain"],
            "kolom_tanggal": definisi.get("kolom_tanggal"), "dimensi": definisi["dimensi"],
            "filter_wajib": definisi["filter_wajib"], "kolom": [k["nama"] for k in definisi["_kolom"]],
            "sumber": " ".join(str(d["sumber_sql_from"] or "").split()), "sql": sql, "metrik": metrik,
        }
    _simpan_cache(kunci, hasil)
    return hasil


def _simpan_cache(kunci, hasil: dict) -> None:
    _cache_katalog[kunci] = deepcopy(hasil)
    _cache_katalog.move_to_end(kunci)
    while len(_cache_katalog) > MAKS_CACHE_KATALOG:
        _cache_katalog.popitem(last=False)


def _teks_filter(f: dict) -> str:
    op = f["operator"]
    if op == "bukan_benar":
        return f"{f['kolom']} bukan TRUE (NULL dihitung tidak)"
    if op in ("is_null", "is_not_null"):
        return f"{f['kolom']} {'IS NULL' if op == 'is_null' else 'IS NOT NULL'}"
    nilai = f.get("nilai")
    teks = ", ".join(map(str, nilai)) if isinstance(nilai, list) else str(nilai)
    return f"{f['kolom']} {op.replace('_', ' ').upper()} {teks}"


def teks_prompt(katalog: dict) -> str:
    """Bagian system prompt. Stabil per sumber+role, jadi ramah cache."""
    if not katalog:
        return ""
    baris = [
        "",
        "KATALOG DATA RESMI (dataset dan metrik yang disahkan admin; utamakan untuk topik yang tercakup):",
        "- Tulis kode dataset sebagai nama tabel di FROM/JOIN, mis. `FROM <kode_dataset> d`. Aplikasi mengganti "
        "nama itu dengan sumber dan filter wajibnya sebelum query diperiksa. Jangan menulis ulang filter wajib, dan "
        "jangan memakai tabel fisik sumbernya untuk metrik yang sama.",
        "- Kolom dataset dirujuk dengan namanya (lihat daftar kolom di skema sumber; kolom bentrok antar tabel "
        "diberi awalan alias). Periode memakai kolom tanggal dataset.",
        "- Kode metrik BUKAN kolom: tulis ekspresinya lalu beri alias kode, mis. `SUM(hjakhir) AS omzet_penjualan`, "
        "jangan `SUM(omzet_penjualan)`.",
        "- Pakai ekspresi metrik persis seperti tertulis. Metrik tidak aditif jangan dijumlahkan antar kelompok "
        "atau periode; hitung ulang dari baris dataset.",
        "- request_interpretation tetap memakai tabel/kolom fisik sumber dataset (mis. tabel sumber.kolom), bukan kode "
        "dataset; kode dataset hanya untuk SQL.",
        "- Topik di luar katalog: tulis SQL biasa dari skema efektif seperti biasa.",
    ]
    panjang = sum(len(b) + 1 for b in baris)
    daftar = list(katalog.values())[:MAKS_DATASET_PROMPT]
    for urutan, d in enumerate(daftar):
        blok = []
        info = [f"satu baris = {d['grain']}"]
        if d.get("sumber"):
            info.append(f"sumber fisik: {d['sumber']}")
        if d.get("kolom_tanggal"):
            info.append(f"tanggal: {d['kolom_tanggal']}")
        if d["dimensi"]:
            info.append("dimensi: " + ", ".join(
                f"{x['kolom']} ({x['label']})" if x.get("label") else x["kolom"] for x in d["dimensi"]))
        if d["filter_wajib"]:
            info.append("sudah difilter: " + "; ".join(_teks_filter(f) for f in d["filter_wajib"]))
        blok.append(f"* {d['kode']}: {d['nama']}. " + ". ".join(info) + ".")
        if d.get("deskripsi"):
            blok.append(f"  {d['deskripsi'][:300]}")
        for m in d["metrik"][:MAKS_METRIK_PER_DATASET]:
            sinonim = f"; sinonim: {', '.join(m['sinonim'])}" if m.get("sinonim") else ""
            blok.append(f"  - {m['nama']}: `{m['ekspresi']} AS {m['kode']}` "
                        f"[{m['satuan']}, {'aditif' if m['aditif'] else 'tidak aditif'}{sinonim}]")
        tambahan = sum(len(b) + 1 for b in blok)
        if panjang + tambahan > MAKS_KARAKTER_PROMPT:
            baris.append(f"- {len(daftar) - urutan} dataset lain tidak dimuat karena batas panjang katalog; "
                         "untuk topik itu tulis SQL dari skema efektif.")
            break
        baris.extend(blok)
        panjang += tambahan
    return "\n".join(baris) + "\n"


def perluas_rujukan(sql: str, katalog: dict, dialect: str) -> tuple[str, list[dict]]:
    """Ganti rujukan tabel bernama kode dataset dengan subquery dataset.

    Mengembalikan (sql, dataset_dipakai). Tanpa rujukan: SQL asli utuh. Nama yang juga dipakai sebagai CTE,
    atau ditulis dengan skema/katalog (`public.x`), dianggap tabel fisik dan tidak disentuh.
    """
    if not katalog or not sql or not sql.strip():
        return sql, []
    kode = set(katalog)
    if not any(k in sql.lower() for k in kode):
        return sql, []
    try:
        pohon = sqlglot.parse_one(sql, read=dialect)
    except sqlglot.errors.ParseError:
        return sql, []  # biarkan verifier yang menolak SQL yang tidak bisa dibaca
    nama_cte = {c.alias_or_name.lower() for c in pohon.find_all(exp.CTE)}
    dipakai: dict[str, dict] = {}
    for t in list(pohon.find_all(exp.Table)):
        nama = (t.name or "").lower()
        if nama not in kode or nama in nama_cte or t.args.get("db") or t.args.get("catalog"):
            continue
        ds = katalog[nama]
        alias = t.alias or t.name
        sub = exp.Subquery(this=sqlglot.parse_one(ds["sql"], read=dialect),
                           alias=exp.TableAlias(this=exp.to_identifier(alias)))
        t.replace(sub)
        dipakai[nama] = {"dataset_id": ds["id"], "kode": nama, "versi": ds["versi"]}
    if not dipakai:
        return sql, []
    return pohon.sql(dialect=dialect), list(dipakai.values())
