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
4. `periksa_tabel_sumber` (review 1.17, CR-H8): gerbang untuk SQL yang membaca tabel fisik sumber dataset. Bila kolom
   metrik dataset dibaca dari tabel itu tanpa semua filter wajibnya, SQL ditolak dan model diarahkan ke kode
   dataset. Tanpa gerbang ini filter batal/retur bisa dilewati cukup dengan `FROM untt_penjualan`.

Nama kolom dataset dihitung dari skema PENUH sumber, bukan skema role (review 1.17, CR-H7). Dengan skema role, kolom
bentrok yang tidak terlihat membuat nama lain bergeser (`s.kode` menjadi `kode`), sehingga filter dan metrik menempel
ke kolom yang salah tanpa galat. Role hanya menentukan kolom mana yang diproyeksikan; dataset yang memakai kolom
tak terlihat (filter, tanggal, dimensi, kondisi JOIN) dilewati utuh.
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
MAKS_KOLOM_PROMPT = 60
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


def _catat_status(status: dict) -> None:
    """Status muat katalog untuk audit permintaan ini (dibaca `chat_pipeline.tulis_audit`)."""
    from app.services.chat_deadline import request_state
    state = request_state.get()
    if state is not None:
        state["katalog_runtime"] = status


def _terlihat(skema_role: dict) -> dict[str, set[str]]:
    return {t: {c.lower() for c in info["kolom"]} for t, info in skema_role.items()}


def _kolom_dipakai_dataset(definisi: dict) -> set[str]:
    """Nama kolom dataset yang dipakai definisi itu sendiri: filter wajib, tanggal, dan dimensi."""
    dipakai = {f["kolom"] for f in definisi["filter_wajib"]} | {d["kolom"] for d in definisi["dimensi"]}
    if definisi.get("kolom_tanggal"):
        dipakai.add(definisi["kolom_tanggal"])
    return dipakai


def _kolom_join_fisik(definisi: dict, dialect: str) -> set[tuple[str, str]]:
    """(tabel, kolom) fisik di kondisi JOIN sumber dataset."""
    sumber = definisi["_sumber"]
    pohon = sqlglot.parse_one(f"SELECT 1 FROM {sumber['sql']}", read=dialect)
    hasil = set()
    for join in pohon.args.get("joins") or []:
        kondisi = join.args.get("on")
        if kondisi is None:
            continue
        for kolom in kondisi.find_all(exp.Column):
            t, asli = kd._resolusi_kolom_sumber(kolom, sumber["tabel"])
            hasil.add((t["nama"].lower(), asli.lower()))
    return hasil


def _batasi_ke_role(definisi: dict, terlihat: dict[str, set[str]], dialect: str) -> dict:
    """Proyeksikan kolom yang terlihat role. Kolom yang dipakai definisi harus terlihat; kalau tidak, tolak utuh."""
    def tampak(tabel: str, kolom: str) -> bool:
        return kolom.lower() in terlihat.get(tabel.lower(), set())

    for t in definisi["_sumber"]["tabel"]:
        if t["nama"].lower() not in terlihat:
            raise kd.DefinisiTidakValid(f"Tabel sumber '{t['nama']}' di luar izin role.")
    per_nama = {k["nama"]: k for k in definisi["_kolom"]}
    for nama in _kolom_dipakai_dataset(definisi):
        k = per_nama[nama]
        if not tampak(k["tabel"], k["kolom"]):
            raise kd.DefinisiTidakValid(f"Kolom '{nama}' yang dipakai dataset di luar izin role.")
    for tabel, kolom in _kolom_join_fisik(definisi, dialect):
        if not tampak(tabel, kolom):
            raise kd.DefinisiTidakValid(f"Kolom JOIN '{tabel}.{kolom}' di luar izin role.")
    return {**definisi, "_kolom": [k for k in definisi["_kolom"] if tampak(k["tabel"], k["kolom"])]}


def _flag_tidak_valid(definisi: dict) -> list[list[str]]:
    """[[tabel_fisik, kolom_fisik]] dari filter wajib `bukan_benar` (penanda baris tidak valid, mis. batal/retur)."""
    kolom = {k["nama"]: k for k in definisi["_kolom"]}
    hasil = []
    for f in definisi["filter_wajib"]:
        k = kolom.get(f["kolom"])
        if f["operator"] == "bukan_benar" and k:
            pasangan = [k["tabel"].lower(), k["kolom"].lower()]
            if pasangan not in hasil:
                hasil.append(pasangan)
    return hasil


def kebijakan_status_transaksi(katalog_runtime: dict | None, cadangan: dict) -> dict[str, tuple[str, ...]]:
    """Kebijakan gerbang transaksi valid (review 4.2): katalog menjadi sumber untuk tabel yang dicakupnya.

    Tabel yang punya dataset di katalog memakai gabungan flag `bukan_benar` semua datasetnya; tabel lain tetap
    memakai kamus `cadangan`. Tabel yang dicakup dataset tanpa filter `bukan_benar` mengikuti cadangan juga, supaya
    dataset yang kebetulan tidak menyebut flag (mis. dataset master) tidak melepas aturan lama.
    """
    hasil = {t: tuple(f) for t, f in cadangan.items()}
    dari_katalog: dict[str, list[str]] = {}
    for ds in (katalog_runtime or {}).values():
        for tabel, kolom in ds.get("flag_tidak_valid") or []:
            daftar = dari_katalog.setdefault(tabel, [])
            if kolom not in daftar:
                daftar.append(kolom)
    hasil.update({t: tuple(f) for t, f in dari_katalog.items()})
    return hasil


async def muat_katalog_runtime(pool, db_connection_id: int | None, skema_tabel: dict, dialect: str,
                               skema_penuh: dict | None = None) -> dict:
    """{kode_dataset: {...definisi siap pakai...}}.

    `skema_tabel` adalah skema efektif role; `skema_penuh` skema sumber tanpa pembatasan role (None = sama dengan
    skema efektif, mis. role tanpa pembatasan). Gagal baca = katalog kosong supaya chat tetap jalan, tetapi
    kegagalannya dicatat ke audit permintaan (review 1.17), bukan disamarkan.
    """
    if not db_connection_id or not skema_tabel:
        return {}
    katalog_skema = katalog_dari_skema(skema_tabel)
    katalog_penuh = katalog_dari_skema(skema_penuh) if skema_penuh else katalog_skema
    try:
        if not await pool.fetchval("SELECT to_regclass('public.dataset') IS NOT NULL"):
            return {}
        tanda = await pool.fetchrow(_SQL_TANDA_KATALOG, db_connection_id)
        kunci = (db_connection_id, dialect, _sidik_skema(katalog_skema), _sidik_skema(katalog_penuh),
                 tuple(str(tanda[k]) for k in ("jumlah_dataset", "ubah_dataset", "jumlah_metrik", "ubah_metrik")))
        if kunci in _cache_katalog:
            _cache_katalog.move_to_end(kunci)
            hasil = deepcopy(_cache_katalog[kunci])
            _catat_status({"status": "dimuat", "db_connection_id": db_connection_id, "dataset": len(hasil),
                           "cache": True})
            return hasil
        baris_ds = await pool.fetch(
            "SELECT id, kode, nama, deskripsi, sumber_sql_from, filter_wajib, kolom_tanggal, grain, dimensi, versi "
            "FROM dataset WHERE db_connection_id = $1 AND aktif ORDER BY kode", db_connection_id)
        if not baris_ds:
            _simpan_cache(kunci, {})
            _catat_status({"status": "kosong", "db_connection_id": db_connection_id})
            return {}
        baris_m = await pool.fetch(
            "SELECT id, dataset_id, kode, nama, sinonim, deskripsi, ekspresi, aditif, satuan, versi "
            "FROM metrik WHERE dataset_id = ANY($1::int[]) AND aktif AND status = 'disahkan' ORDER BY kode",
            [r["id"] for r in baris_ds])
    except Exception as e:  # katalog adalah tambahan; kegagalan baca dicatat, bukan disamarkan
        logger.warning("Katalog runtime gagal dimuat untuk sumber %s: %s", db_connection_id, type(e).__name__)
        _catat_status({"status": "gagal_muat", "db_connection_id": db_connection_id, "galat": type(e).__name__})
        return {}

    from app.services.katalog_data import _json
    metrik_per_ds: dict[int, list] = {}
    for m in baris_m:
        metrik_per_ds.setdefault(m["dataset_id"], []).append(m)

    terlihat = _terlihat(katalog_skema)
    hasil = {}
    for d in baris_ds:
        mentah = metrik_per_ds.get(d["id"]) or []
        if not mentah:
            continue  # hanya dataset yang punya metrik disahkan yang ditawarkan ke AI
        data = {k: d[k] for k in ("kode", "nama", "deskripsi", "sumber_sql_from", "kolom_tanggal", "grain")}
        data["filter_wajib"] = _json(d["filter_wajib"]) or []
        data["dimensi"] = _json(d["dimensi"]) or []
        try:
            definisi = _batasi_ke_role(kd.periksa_dataset(data, katalog_penuh, dialect), terlihat, dialect)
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
            # Nama fisik apa adanya (Fase 1.2): pesan arahan harus bisa ditulis ulang model di sumber
            # case-sensitive (ClickHouse `UntT_Penjualan.Retur`). Pembanding memakai huruf kecil sendiri.
            "tabel_sumber": [t["nama"] for t in definisi["_sumber"]["tabel"]],
            "kolom_fisik": {k["nama"]: k["kolom"] for k in definisi["_kolom"]},
            "flag_tidak_valid": _flag_tidak_valid(definisi),
        }
    _simpan_cache(kunci, hasil)
    _catat_status({"status": "dimuat", "db_connection_id": db_connection_id, "dataset": len(hasil)})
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
        "- Dataset yang sudah difilter `X bukan TRUE` tidak memuat baris X = TRUE. Pertanyaan tentang baris itu "
        "(mis. yang dibatalkan atau diretur) dijawab dari tabel fisik sumbernya dengan `X = TRUE`, bukan dari dataset.",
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
        if d.get("kolom"):
            # Review 1.17 (CR-M9): kolom bentrok diberi awalan alias (mis. s_kode); tanpa daftar ini model menebak.
            kolom = d["kolom"][:MAKS_KOLOM_PROMPT]
            sisa = len(d["kolom"]) - len(kolom)
            blok.append("  kolom: " + ", ".join(kolom) + (f" (+{sisa} lainnya)" if sisa > 0 else ""))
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
    ditulis dengan skema/katalog (`public.x`), atau ber-quote (`"x"`, identifier persis), dianggap objek fisik dan
    tidak disentuh. Alias pengguna dipertahankan utuh, termasuk quote dan daftar kolomnya (`d(a, b)`).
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
        if (nama not in kode or nama in nama_cte or t.args.get("db") or t.args.get("catalog")
                or getattr(t.this, "quoted", False)):
            continue
        ds = katalog[nama]
        alias = t.args.get("alias")
        alias = alias.copy() if alias is not None else exp.TableAlias(this=exp.to_identifier(t.name))
        sub = exp.Subquery(this=sqlglot.parse_one(ds["sql"], read=dialect), alias=alias)
        t.replace(sub)
        dipakai[nama] = {"dataset_id": ds["id"], "kode": nama, "versi": ds["versi"]}
    if not dipakai:
        return sql, []
    return pohon.sql(dialect=dialect), list(dipakai.values())


def _ternormalisasi(node: exp.Expression, dialect: str) -> str:
    salin = node.copy()
    for kolom in salin.find_all(exp.Column):
        kolom.set("table", None)
    # Predikat boolean kanonik (Fase 1.3): TRUE/FALSE dan 1/0 setara untuk pembanding ini, karena MySQL dan
    # ClickHouse menyimpan flag sebagai 0/1 sementara model bisa menulis `= TRUE`. Kedua sisi perbandingan
    # melewati fungsi ini, jadi bentuknya tetap sejajar di semua dialek.
    if isinstance(salin, exp.Boolean):
        salin = exp.Literal.number(1 if salin.this else 0)
    for nilai in list(salin.find_all(exp.Boolean)):
        nilai.replace(exp.Literal.number(1 if nilai.this else 0))
    return " ".join(salin.sql(dialect=dialect).lower().split())


def _konjungsi(node):
    if node is None:
        return
    if isinstance(node, exp.Paren):
        yield from _konjungsi(node.this)
    elif isinstance(node, exp.And):
        yield from _konjungsi(node.left)
        yield from _konjungsi(node.right)
    else:
        yield node


def _memilih_baris_ditandai(kolom: str, konjungsi: set[str], dialect: str) -> bool:
    """True bila WHERE/ON memilih baris ber-flag TRUE (`batal = TRUE`, `batal IS TRUE`, ...).

    Dataset dengan filter `bukan_benar` membuang baris itu, jadi pertanyaan seperti "berapa yang dibatalkan" tidak
    bisa dijawab lewat dataset dan boleh membaca tabel sumber. Hanya bentuk yang jelas memilih TRUE yang diterima;
    bentuk yang memilih FALSE tetap wajib lewat dataset karena penanganan NULL-nya bisa berbeda.
    """
    asli = kd.dari_sqlglot(dialect).boolean_asli
    benar, palsu = ("TRUE", "FALSE") if asli else ("1", "0")
    bentuk = (f"{kolom} = {benar}", f"{benar} = {kolom}", f"{kolom} IS TRUE",
              f"COALESCE({kolom}, {palsu}) = {benar}", f"COALESCE({kolom}, {palsu})", kolom)
    for teks in bentuk:
        try:
            if _ternormalisasi(sqlglot.parse_one(teks, read=dialect), dialect) in konjungsi:
                return True
        except sqlglot.errors.ParseError:
            continue
    return False


def _sumber_langsung(sel: exp.Select) -> list[exp.Expression]:
    """Sumber FROM/JOIN milik SELECT ini saja (bukan subquery di dalamnya)."""
    dari = sel.args.get("from") or sel.args.get("from_")
    sumber = [dari.this] if dari is not None else []
    return sumber + [j.this for j in sel.args.get("joins") or []]


def periksa_kontradiksi_dataset(pohon: exp.Expression, katalog: dict, dialect: str) -> str | None:
    """Alasan penolakan bila SQL memilih baris yang sudah dibuang filter wajib dataset yang dibacanya.

    Contoh eval run #733 kasus 37: `FROM work_order_valid w WHERE w.batal IS TRUE` selalu 0 baris karena dataset itu
    sudah membuang WO batal; jawaban 0 lolos semua gerbang padahal salah. Hanya syarat yang pasti merujuk kolom
    dataset (beralias dataset, atau tanpa alias saat dataset satu-satunya sumber) yang diperiksa.
    """
    nama_cte = {c.alias_or_name.lower() for c in pohon.find_all(exp.CTE)}
    for sel in pohon.find_all(exp.Select):
        sumber = _sumber_langsung(sel)
        alias_ds: dict[str, str] = {}
        for node in sumber:
            nama = (node.name or "").lower() if isinstance(node, exp.Table) else ""
            if (nama in katalog and nama not in nama_cte and not node.args.get("db")
                    and not getattr(node.this, "quoted", False)):
                alias_ds[node.alias_or_name.lower()] = nama
        if not alias_ds:
            continue
        syarat = list(_konjungsi((sel.args.get("where") or exp.Where()).this))
        for j in sel.args.get("joins") or []:
            syarat.extend(_konjungsi(j.args.get("on")))
        for k in syarat:
            if k is None:
                continue
            teks = {_ternormalisasi(k, dialect)}
            for alias, kode in alias_ds.items():
                ds = katalog[kode]
                for f in ds.get("filter_wajib") or []:
                    kolom = str(f.get("kolom") or "").lower()
                    if f.get("operator") != "bukan_benar" or not kolom:
                        continue
                    rujukan = [c for c in k.find_all(exp.Column) if (c.name or "").lower() == kolom]
                    if not rujukan or not all((c.table or "").lower() == alias
                                              or (not c.table and len(sumber) == 1) for c in rujukan):
                        continue
                    if not _memilih_baris_ditandai(kolom, teks, dialect):
                        continue
                    fisik = (ds.get("kolom_fisik") or {}).get(f["kolom"], kolom)
                    tabel = ", ".join(ds.get("tabel_sumber") or []) or "tabel sumbernya"
                    return (f"Dataset {kode} sudah membuang baris {kolom} = TRUE (filter wajib), jadi syarat "
                            f"`{k.sql(dialect=dialect)}` pasti menghasilkan nol baris. Untuk menghitung baris "
                            f"{kolom} = TRUE, baca tabel sumber langsung ({tabel}) dengan syarat `{fisik} = TRUE`, "
                            "bukan lewat dataset.")
    return None


def periksa_tabel_sumber(sql: str, katalog: dict, dialect: str) -> str | None:
    """Alasan penolakan bila SQL membaca kolom metrik dari tabel sumber dataset tanpa semua filter wajibnya.

    Dipanggil pada SQL tulisan model (sebelum perluasan dataset). Rujukan lewat kode dataset tidak dihitung karena
    filternya sudah ditempel `perluas_rujukan`. Filter dianggap ada bila kondisinya muncul utuh sebagai salah satu
    konjungsi WHERE/ON (alias tabel diabaikan). Penulisan lain yang setara ditolak; jalan yang benar adalah
    `FROM <kode_dataset>`.
    """
    if not katalog or not sql or not sql.strip():
        return None
    try:
        pohon = sqlglot.parse_one(sql, read=dialect)
    except sqlglot.errors.ParseError:
        return None  # verifier menolak SQL yang tidak terbaca
    if pohon is None:
        return None
    kontradiksi = periksa_kontradiksi_dataset(pohon, katalog, dialect)
    if kontradiksi:
        return kontradiksi
    nama_cte = {c.alias_or_name.lower() for c in pohon.find_all(exp.CTE)}
    tabel_fisik = set()
    for t in pohon.find_all(exp.Table):
        nama = (t.name or "").lower()
        rujukan_dataset = nama in katalog and not t.args.get("db") and not getattr(t.this, "quoted", False)
        if nama and nama not in nama_cte and not rujukan_dataset:
            tabel_fisik.add(nama)
    kolom_dibaca = {(c.name or "").lower() for c in pohon.find_all(exp.Column)}
    konjungsi = None
    for kode, ds in katalog.items():
        sumber_asli = {str(t).lower(): str(t) for t in ds.get("tabel_sumber") or []}
        sumber = set(sumber_asli)
        if not ds.get("filter_wajib") or not tabel_fisik & sumber:
            continue
        fisik = ds.get("kolom_fisik") or {}
        kolom_metrik = set()
        for m in ds["metrik"]:
            for kolom in sqlglot.parse_one(f"SELECT {m['ekspresi']}", read=dialect).find_all(exp.Column):
                kolom_metrik.add(str(fisik.get(kolom.name.lower(), kolom.name)).lower())
        if not kolom_metrik & kolom_dibaca:
            continue
        if konjungsi is None:
            konjungsi = set()
            for node in pohon.find_all(exp.Where, exp.Join):
                kondisi = node.this if isinstance(node, exp.Where) else node.args.get("on")
                konjungsi |= {_ternormalisasi(k, dialect) for k in _konjungsi(kondisi)}
        # Pertanyaan tentang baris yang justru dibuang dataset (mis. "yang dibatalkan") tidak bisa dijawab lewat
        # dataset itu; tabel sumber boleh dibaca langsung.
        if any(f["operator"] == "bukan_benar"
               and _memilih_baris_ditandai(fisik.get(f["kolom"], f["kolom"]), konjungsi, dialect)
               for f in ds["filter_wajib"]):
            continue
        hilang = []
        for f in ds["filter_wajib"]:
            kondisi = kd._kondisi_filter({**f, "kolom": fisik.get(f["kolom"], f["kolom"])}, dialect)
            if _ternormalisasi(kondisi, dialect) not in konjungsi:
                hilang.append(_teks_filter(f))
        if hilang:
            return (f"Tabel {', '.join(sorted(sumber_asli[t] for t in tabel_fisik & sumber))} adalah sumber "
                    f"dataset resmi {kode}; kolom "
                    f"metriknya wajib dibaca lewat `FROM {kode}` supaya filter wajib ({'; '.join(hilang)}) "
                    "tidak terlewat.")
    return None


def _judul_kunci(teks: str) -> str:
    return " ".join(str(teks or "").lower().split())


def saring_kb_tercakup_katalog(item_kb: list[dict], katalog: dict) -> list[dict]:
    """Buang item glosarium KB yang mendefinisikan ulang metrik katalog yang disahkan.

    Katalog adalah satu-satunya rumah definisi angka resmi saat runtime katalog aktif; salinan di KB
    (sering dengan rumus berbeda) hanya menambah prompt dan bisa bertentangan. Pencocokan sengaja
    sempit: judul item harus sama persis dengan nama atau sinonim metrik. Item `selalu` tidak disentuh.
    """
    if not katalog:
        return item_kb
    kunci: set[str] = set()
    for d in katalog.values():
        for m in d.get("metrik") or []:
            kunci.add(_judul_kunci(m.get("nama")))
            kunci.update(_judul_kunci(s) for s in m.get("sinonim") or [])
    kunci.discard("")
    return [i for i in item_kb
            if i.get("selalu") or i.get("jenis") != "glosarium" or _judul_kunci(i.get("judul")) not in kunci]
