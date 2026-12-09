"""Katalog data saat chat berjalan (fase 4 RANCANGAN-DATASET-DAN-METRIK).

Tiga tugas, semuanya deterministik:
1. `muat_katalog_runtime`: dataset aktif + metrik **disahkan** untuk satu sumber, divalidasi ulang terhadap
   skema efektif pengguna (izin role). Dataset yang tabel/kolom/filter-nya di luar izin, atau tidak lagi cocok
   dengan skema, dilewati utuh: filter wajib tidak boleh setengah diterapkan.
2. `teks_prompt`: definisi resmi untuk system prompt dalam kosakata fisik yang sama dengan skema dan gerbang:
   tabel sumber, syarat wajib sebagai kondisi SQL, kolom tanggal, dimensi, dan ekspresi metrik. Model menulis SQL
   langsung dari tabel fisik; tidak ada nama dataset yang perlu diterjemahkan (pendekatan B, 9 Des 2026: nama
   alias `FROM <kode_dataset>` menambah satu panggilan AI per pertanyaan dan galat rujukan di metadata).
3. `periksa_tabel_sumber` (review 1.17, CR-H8): SQL yang membaca kolom metrik dari tabel sumber dataset wajib
   memuat semua syarat wajibnya; bila ada yang hilang, tolakan menyebut kondisi persis yang harus ditambahkan.
4. `dataset_dibaca`: kode dataset yang tabel sumbernya dibaca SQL, untuk audit pemakaian katalog.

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
from app.services.kb_bentrok_katalog import kunci_judul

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


def _peta_fisik(ds: dict) -> dict:
    return {str(k).lower(): v for k, v in (ds.get("kolom_fisik") or {}).items()}


def _kolom_fisik(nama: str, ds: dict) -> str:
    return _peta_fisik(ds).get(str(nama).lower(), nama)


def syarat_fisik(f: dict, ds: dict, dialect: str) -> str:
    """Satu syarat wajib sebagai kondisi SQL pada kolom fisik, tanpa alias tabel."""
    kondisi = kd._kondisi_filter({**f, "kolom": _kolom_fisik(f["kolom"], ds)}, dialect)
    for kolom in kondisi.find_all(exp.Column):
        kolom.set("table", None)
    return kondisi.sql(dialect=dialect)


def ekspresi_fisik(ekspresi: str, ds: dict, dialect: str) -> str:
    """Ekspresi metrik dengan nama kolom dataset diganti nama kolom fisik (identik untuk dataset satu tabel)."""
    peta = _peta_fisik(ds)
    # Perbandingan peka huruf: di ClickHouse `grandtotal` dan `GrandTotal` adalah kolom berbeda (LCL_CH_02).
    if all(str(k) == str(v) for k, v in peta.items()):
        return ekspresi
    try:
        node = sqlglot.parse_one(ekspresi, read=dialect)
    except sqlglot.errors.ParseError:
        return ekspresi
    for kolom in node.find_all(exp.Column):
        fisik = peta.get((kolom.name or "").lower())
        if fisik and fisik != kolom.name:
            kolom.set("this", exp.to_identifier(fisik))
    return node.sql(dialect=dialect)


def teks_prompt(katalog: dict, dialect: str = "postgres") -> str:
    """Bagian system prompt dalam kosakata fisik. Stabil per sumber+role, jadi ramah cache."""
    if not katalog:
        return ""
    baris = [
        "",
        "KATALOG DATA RESMI (definisi angka yang disahkan admin; wajib dipakai untuk topik yang tercakup):",
        "- Tulis SQL langsung dari tabel sumber fisik di bawah. Untuk metrik katalog, pakai ekspresinya persis dan "
        "masukkan SEMUA syarat wajib dataset ke WHERE (boleh diberi alias tabel). Periode memakai kolom tanggalnya.",
        "- Beri alias kode metrik pada ekspresinya, mis. `SUM(hjakhir) AS omzet_penjualan`. Metrik tidak aditif "
        "jangan dijumlahkan antar kelompok atau periode; hitung ulang dari baris sumber.",
        "- Pertanyaan tentang baris yang dibuang syarat wajib (mis. yang dibatalkan atau diretur) memakai kondisi "
        "kebalikannya, mis. `batal = TRUE`, tanpa syarat wajib itu.",
        "- Daftar atau rincian baris (mis. 5 faktur terbesar) menampilkan kolom fisik per baris tanpa SUM/COUNT dan "
        "tanpa GROUP BY; syarat wajib tetap di WHERE. Ekspresi agregat metrik hanya untuk total atau per kelompok.",
        "- Perbandingan beberapa periode ditulis dalam satu SQL dengan kolom periode (mis. tahun atau bulan) di "
        "SELECT dan GROUP BY, bukan SQL terpisah per periode tanpa label periode.",
        "- Topik di luar katalog: tulis SQL dari skema efektif seperti biasa.",
    ]
    panjang = sum(len(b) + 1 for b in baris)
    daftar = list(katalog.values())[:MAKS_DATASET_PROMPT]
    for urutan, d in enumerate(daftar):
        info = [f"sumber: {d.get('sumber') or ', '.join(d.get('tabel_sumber') or [])}",
                f"satu baris = {d['grain']}"]
        if d.get("kolom_tanggal"):
            info.append(f"tanggal: {_kolom_fisik(d['kolom_tanggal'], d)}")
        if d["dimensi"]:
            info.append("dimensi: " + ", ".join(
                f"{_kolom_fisik(x['kolom'], d)} ({x['label']})" if x.get("label") else _kolom_fisik(x["kolom"], d)
                for x in d["dimensi"]))
        blok = [f"* {d['nama']} ({d['kode']}): " + "; ".join(info) + "."]
        if d["filter_wajib"]:
            blok.append("  syarat wajib: " + " AND ".join(syarat_fisik(f, d, dialect) for f in d["filter_wajib"]))
        if d.get("deskripsi"):
            blok.append(f"  {d['deskripsi'][:300]}")
        for m in d["metrik"][:MAKS_METRIK_PER_DATASET]:
            sinonim = f"; sinonim: {', '.join(m['sinonim'])}" if m.get("sinonim") else ""
            blok.append(f"  - {m['nama']}: `{ekspresi_fisik(m['ekspresi'], d, dialect)} AS {m['kode']}` "
                        f"[{m['satuan']}, {'aditif' if m['aditif'] else 'tidak aditif'}{sinonim}]")
        tambahan = sum(len(b) + 1 for b in blok)
        if panjang + tambahan > MAKS_KARAKTER_PROMPT:
            baris.append(f"- {len(daftar) - urutan} dataset lain tidak dimuat karena batas panjang katalog; "
                         "untuk topik itu tulis SQL dari skema efektif.")
            break
        baris.extend(blok)
        panjang += tambahan
    return "\n".join(baris) + "\n"


def dataset_dibaca(sql: str, katalog: dict, dialect: str) -> list[dict]:
    """Dataset katalog yang tabel sumbernya dibaca SQL (untuk audit; tidak memutuskan apa pun)."""
    if not katalog or not sql:
        return []
    try:
        tabel = {(t.name or "").lower() for t in sqlglot.parse_one(sql, read=dialect).find_all(exp.Table)}
    except sqlglot.errors.ParseError:
        return []
    return [{"dataset_id": ds["id"], "kode": kode, "versi": ds["versi"]} for kode, ds in katalog.items()
            if tabel & {str(t).lower() for t in ds.get("tabel_sumber") or []}]


def _ternormalisasi(node: exp.Expression, dialect: str) -> str:
    salin = node.copy()
    for kolom in salin.find_all(exp.Column):
        kolom.set("table", None)
    # Kutip identifier tidak mengubah makna di pembanding ini (`Batal` = Batal); prompt ClickHouse menyuruh backtick
    # (eval #1085 kasus #95 ditolak walau kedua syarat ada).
    for nama in salin.find_all(exp.Identifier):
        nama.set("quoted", False)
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


def _bentuk_setara(f: dict, kolom: str, dialect: str) -> set[str]:
    """Bentuk ternormalisasi yang dianggap memenuhi satu syarat wajib.

    `bukan_benar` berarti nilai salah ATAU kosong; selain bentuk kanonik `COALESCE(x, FALSE) = FALSE` diterima
    `x IS NOT TRUE`, `NOT COALESCE(x, FALSE)`, dan `x IS DISTINCT FROM TRUE` yang memperlakukan NULL sama.
    `x = FALSE` tidak diterima karena membuang baris NULL.
    """
    bentuk = {_ternormalisasi(kd._kondisi_filter({**f, "kolom": kolom}, dialect), dialect)}
    if f.get("operator") == "bukan_benar":
        palsu = "FALSE" if kd.dari_sqlglot(dialect).boolean_asli else "0"
        benar = "TRUE" if palsu == "FALSE" else "1"
        for teks in (f"{kolom} IS NOT TRUE", f"NOT COALESCE({kolom}, {palsu})",
                     f"{kolom} IS DISTINCT FROM {benar}", f"COALESCE({kolom}, {palsu}) <> {benar}"):
            try:
                bentuk.add(_ternormalisasi(sqlglot.parse_one(teks, read=dialect), dialect))
            except sqlglot.errors.ParseError:
                continue
    return bentuk


def periksa_tabel_sumber(sql: str, katalog: dict, dialect: str) -> str | None:
    """Alasan penolakan bila SQL membaca kolom metrik dari tabel sumber dataset tanpa semua syarat wajibnya.

    Syarat dianggap ada bila kondisinya (atau bentuk setara yang memperlakukan NULL sama, lihat `_bentuk_setara`)
    muncul utuh sebagai salah satu konjungsi WHERE/ON, alias tabel diabaikan. Tolakan menyebut kondisi persis yang
    belum ada supaya model bisa menambahkannya pada percobaan berikutnya.
    """
    if not katalog or not sql or not sql.strip():
        return None
    try:
        pohon = sqlglot.parse_one(sql, read=dialect)
    except sqlglot.errors.ParseError:
        return None  # verifier menolak SQL yang tidak terbaca
    if pohon is None:
        return None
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
        hilang = [syarat_fisik(f, ds, dialect) for f in ds["filter_wajib"]
                  if not _bentuk_setara(f, fisik.get(f["kolom"], f["kolom"]), dialect) & konjungsi]
        if hilang:
            return (f"Tabel {', '.join(sorted(sumber_asli[t] for t in tabel_fisik & sumber))} adalah sumber "
                    f"dataset resmi {kode} ({ds['nama']}); metriknya wajib memakai semua syarat wajib. Tambahkan "
                    f"ke WHERE: {' AND '.join(hilang)}.")
    return None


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
            kunci.add(kunci_judul(m.get("nama")))
            kunci.update(kunci_judul(s) for s in m.get("sinonim") or [])
    kunci.discard("")
    # Definisi bawaan aplikasi dan kalimat "transaksi valid" untuk tabel sumber dataset berbermetrik sudah ada di
    # katalog (rumus + syarat wajib); sisakan hanya `isi_bila_katalog` (nuansa di luar katalog) bila ada.
    tabel = {str(t).casefold() for d in katalog.values() if d.get("metrik") for t in d.get("tabel_sumber") or []}
    hasil = []
    for i in item_kb:
        tercakup = bool(tabel) and bool(i.get("tabel")) and all(str(t).casefold() in tabel for t in i["tabel"])
        if "isi_bila_katalog" in i and tercakup:
            if i["isi_bila_katalog"]:
                hasil.append({**i, "isi": i["isi_bila_katalog"]})
            continue
        if i.get("kalimat_tabel"):
            isi = i["isi"]
            for t, kalimat in i["kalimat_tabel"].items():
                if str(t).casefold() in tabel:
                    isi = isi.replace(kalimat, "")
            i = {**i, "isi": isi}
        if i.get("selalu") or i.get("jenis") != "glosarium" or kunci_judul(i.get("judul")) not in kunci:
            hasil.append(i)
    return hasil
