"""Relasi resmi antar dataset (Fase 2.4): usulan, bukti dari data, simpan, dan pengesahan.

Relasi menghubungkan kolom dataset asal ke kolom kunci dataset tujuan, misalnya penjualan → pelanggan.
Fase 2 hanya menyimpan dan memvalidasi relasi. Penolakan JOIN di luar relasi resmi saat chat masuk Fase 3.

Sumber usulan:

- `foreign_key`: foreign key di snapshot (PostgreSQL/SQL Server/MySQL). ClickHouse tidak punya foreign key.
- `profil`: kecocokan nama kolom. Bisa nama yang sama persis dan tidak generik, atau kolom asal yang memuat
  nama entitas tabel tujuan (`kode_customer` → `GlbM_Customer`) dengan kolom tujuan yang berupa kunci.

Usulan baru menjadi relasi setelah dibuktikan dengan data (`bukti`, baca-saja lewat verifier):

- sisi tujuan harus unik pada pasangan kolom (n:1 atau 1:1);
- sebagian nilai kunci asal harus ditemukan di tujuan.

Kardinalitas diambil dari bukti, bukan dari isian admin.
"""
from __future__ import annotations

import json
import re
from typing import Any

from sqlglot import exp

from app.services import katalog_data
from app.services import katalog_definisi as kd
from app.services import profil_data as pd
from app.services.kamus_nama import kamus_nama

MAKS_PASANGAN = 4
STATUS = ("usulan", "disahkan", "ditolak")

# Nama yang ada di hampir semua tabel; kecocokan nama persis pada kolom ini bukan bukti hubungan.
_NAMA_GENERIK = {
    "id", "no", "nomor", "kode", "nama", "keterangan", "catatan", "status", "tanggal", "tgl", "jam", "waktu",
    "batal", "retur", "cetak", "approved", "aktif", "total", "jumlah", "qty", "harga", "diskon", "ppn",
    "alamat", "kota", "telepon", "notelp", "email", "point", "refund", "indirect", "kwitansi",
}
_AWALAN_AUDIT = ("user", "tgl", "tanggal", "created", "updated", "modified", "insert", "edit", "jam")
_KATA_KUNCI = ("kode", "kd", "nomor", "no", "id")
_KUNCI_TUJUAN = {"id", "kode", "kd", "nomor", "no"}


class RelasiTidakValid(ValueError):
    pass


# ---------------------------------------------------------------- murni: kolom dan usulan

def keluarga_tipe(tipe: Any) -> str:
    """Keluarga tipe untuk kecocokan kunci gabung: teks | angka | tanggal | flag | lain."""
    jenis = pd.jenis_kolom(tipe)
    if jenis == "tanggal" or jenis == "flag":
        return jenis
    t = pd.tipe_dasar(tipe)
    if jenis == "nominal" or re.match(r"^(u?int|tinyint|smallint|bigint|integer|serial|bigserial|mediumint)", t):
        return "angka"
    if re.match(r"^(var)?char|^n(var)?char|^text|^ntext|^string|^fixedstring|^character|^uuid|"
                r"^uniqueidentifier|^lowcardinality|^enum|^citext|^tinytext|^mediumtext|^longtext", t):
        return "teks"
    return "lain"


def kolom_dataset(data: dict, skema: dict) -> dict[str, dict]:
    """{nama kolom dataset: {tabel, kolom, keluarga, kunci}} untuk detail dataset (`katalog_data.detail_dataset`)."""
    kamus = kamus_nama(skema)
    hasil = {}
    for k in data.get("kolom") or []:
        info = kamus.info(k["tabel"]) or {}
        tipe = {str(c.get("name")): c.get("type") for c in info.get("columns") or []}
        pk = [str(c).lower() for c in info.get("primary_key") or []]
        hasil[k["nama"]] = {
            "tabel": k["tabel"], "kolom": k["kolom"], "keluarga": keluarga_tipe(tipe.get(k["kolom"])),
            # Kunci tunggal tabel menurut snapshot; PK gabungan bukan kunci kolom ini sendirian.
            "kunci": pk == [str(k["kolom"]).lower()],
            "fk": [fk for fk in info.get("foreign_keys") or [] if str(fk.get("column")) == str(k["kolom"])],
        }
    return hasil


def _entitas(tabel: str) -> str:
    """Nama entitas tabel tanpa awalan modul: GlbM_Customer → customer, SrvT_WO → wo."""
    token = re.split(r"[^0-9a-z]+", tabel.lower())
    token = [t for t in token if t]
    if len(token) > 1:
        token = token[1:]
    return "".join(token)


def _sisa_tanpa_kata_kunci(nama: str) -> str | None:
    """`kode_customer`/`KodeCustomer`/`customer_id` → `customer`; None bila tidak memuat kata kunci."""
    n = re.sub(r"[^0-9a-z]", "", nama.lower())
    for kata in sorted(_KATA_KUNCI, key=len, reverse=True):
        if n.startswith(kata) and len(n) > len(kata):
            return n[len(kata):]
        if n.endswith(kata) and len(n) > len(kata):
            return n[: -len(kata)]
    return None


def _generik(nama: str) -> bool:
    n = nama.lower()
    return n in _NAMA_GENERIK or n.startswith(_AWALAN_AUDIT)


def _kunci_tujuan(nama: str, info: dict) -> bool:
    return info["kunci"] or nama.lower() in _KUNCI_TUJUAN


def usulan_pasangan(dataset: list[dict]) -> list[dict]:
    """Usulan relasi antar dataset. `dataset`: [{id, kode, tabel: set, kolom: {nama: info}}]. Murni."""
    hasil: dict[tuple, dict] = {}

    def tambah(asal, tujuan, ka, kt, sumber, alasan):
        kunci = (asal["id"], tujuan["id"], ka, kt)
        if kunci in hasil or (tujuan["id"], asal["id"], kt, ka) in hasil:
            return
        hasil[kunci] = {"dataset_asal_id": asal["id"], "asal": asal["kode"], "dataset_tujuan_id": tujuan["id"],
                        "tujuan": tujuan["kode"], "pasangan_kolom": [{"asal": ka, "tujuan": kt}],
                        "sumber_usulan": sumber, "alasan": alasan}

    for asal in dataset:
        for tujuan in dataset:
            if asal["id"] == tujuan["id"]:
                continue
            tabel_tujuan = {t.lower() for t in tujuan["tabel"]}
            fisik_tujuan = {(v["tabel"].lower(), v["kolom"].lower()): n for n, v in tujuan["kolom"].items()}
            entitas = {_entitas(t) for t in tujuan["tabel"]}
            for ka, ia in asal["kolom"].items():
                for fk in ia["fk"]:
                    ref = str(fk.get("references_table") or "").split(".")[-1].lower()
                    kt = fisik_tujuan.get((ref, str(fk.get("references_column") or "").lower()))
                    if ref in tabel_tujuan and kt:
                        tambah(asal, tujuan, ka, kt, "foreign_key", f"foreign key {ia['tabel']}.{ia['kolom']}")
                if ia["keluarga"] not in ("teks", "angka"):
                    continue
                sisa = _sisa_tanpa_kata_kunci(ka)
                for kt, it in tujuan["kolom"].items():
                    if it["keluarga"] != ia["keluarga"] or not _kunci_tujuan(kt, it):
                        continue
                    if sisa and sisa in entitas:
                        tambah(asal, tujuan, ka, kt, "profil",
                               f"kolom {ka} merujuk entitas '{sisa}' dan {kt} adalah kunci {tujuan['kode']}")
                    elif ka == kt and not _generik(ka) and it["kunci"]:
                        tambah(asal, tujuan, ka, kt, "profil", f"nama kolom sama ({ka}) dan kunci {tujuan['kode']}")
    return sorted(hasil.values(), key=lambda u: (u["sumber_usulan"] != "foreign_key", u["asal"], u["tujuan"]))


def periksa_pasangan(pasangan: list[dict], kolom_asal: dict, kolom_tujuan: dict) -> list[dict]:
    """Normalisasi pasangan kolom ke nama kolom dataset; tolak kolom yang tidak ada atau berbeda keluarga tipe."""
    if not pasangan or len(pasangan) > MAKS_PASANGAN:
        raise RelasiTidakValid(f"Pilih 1 sampai {MAKS_PASANGAN} pasangan kolom.")
    hasil, dipakai = [], set()
    for p in pasangan:
        ka, kt = str(p.get("asal") or "").strip().lower(), str(p.get("tujuan") or "").strip().lower()
        if ka not in kolom_asal:
            raise RelasiTidakValid(f"Kolom '{ka}' tidak ada di dataset asal.")
        if kt not in kolom_tujuan:
            raise RelasiTidakValid(f"Kolom '{kt}' tidak ada di dataset tujuan.")
        if (ka, kt) in dipakai:
            raise RelasiTidakValid(f"Pasangan {ka} = {kt} ditulis lebih dari sekali.")
        dipakai.add((ka, kt))
        fa, ft = kolom_asal[ka]["keluarga"], kolom_tujuan[kt]["keluarga"]
        if fa != ft or fa in ("tanggal", "flag", "lain"):
            raise RelasiTidakValid(f"Kolom {ka} ({fa}) dan {kt} ({ft}) tidak bisa dijadikan kunci gabung.")
        hasil.append({"asal": ka, "tujuan": kt})
    return hasil


# ---------------------------------------------------------------- murni: SQL bukti

def _sub(sql: str, alias: str, dialect: str) -> exp.Subquery:
    return exp.Subquery(this=kd._parse(sql, dialect, "SQL dataset"), alias=exp.TableAlias(
        this=exp.to_identifier(alias)))


def _bukan_null(alias: str, kolom: list[str]) -> exp.Expression:
    return exp.and_(*[exp.Not(this=exp.Is(this=exp.column(k, table=alias), expression=exp.Null()))
                      for k in kolom])


def susun_sql_kunci(sql_dataset: str, kolom: list[str], dialect: str) -> str:
    """Jumlah baris berkunci lengkap dan jumlah nilai kunci berbeda. Sama berarti kunci unik."""
    dalam = (exp.select(*[exp.column(k, table="x") for k in kolom], exp.Count(this=exp.Star()).as_("n"))
             .from_(_sub(sql_dataset, "x", dialect)).where(_bukan_null("x", kolom))
             .group_by(*[exp.column(k, table="x") for k in kolom]))
    luar = (exp.select(exp.Count(this=exp.Star()).as_("kunci"), exp.Sum(this=exp.column("n", table="g")).as_("baris"))
            .from_(exp.Subquery(this=dalam, alias=exp.TableAlias(this=exp.to_identifier("g")))))
    return luar.sql(dialect=dialect)


def susun_sql_cocok(sql_asal: str, sql_tujuan: str, pasangan: list[dict], dialect: str) -> str:
    """Baris asal yang nilai kuncinya ada di tujuan. INNER JOIN ke kunci tujuan yang di-GROUP BY, supaya hasil
    sama di semua engine (LEFT JOIN ClickHouse mengisi nilai bawaan, bukan NULL)."""
    kt = [p["tujuan"] for p in pasangan]
    tujuan = (exp.select(*[exp.column(k, table="x").as_(f"k{i}") for i, k in enumerate(kt)])
              .from_(_sub(sql_tujuan, "x", dialect)).where(_bukan_null("x", kt))
              .group_by(*[exp.column(k, table="x") for k in kt]))
    on = exp.and_(*[exp.EQ(this=exp.column(p["asal"], table="a"), expression=exp.column(f"k{i}", table="t"))
                    for i, p in enumerate(pasangan)])
    sql = (exp.select(exp.Count(this=exp.Star()).as_("cocok"))
           .from_(_sub(sql_asal, "a", dialect))
           .join(exp.Subquery(this=tujuan, alias=exp.TableAlias(this=exp.to_identifier("t"))), on=on, join_type="inner"))
    return sql.sql(dialect=dialect)


def _angka(nilai) -> int | None:
    try:
        return int(nilai) if nilai is not None else None
    except (TypeError, ValueError):
        return None


def nilai_bukti(asal: dict, tujuan: dict, cocok: int | None) -> dict:
    """Kesimpulan dari hitungan kunci kedua sisi: kardinalitas, persen cocok, dan alasan bila tidak layak."""
    ba, ka, bt, kt = (_angka(asal.get("baris")), _angka(asal.get("kunci")),
                      _angka(tujuan.get("baris")), _angka(tujuan.get("kunci")))
    cocok = _angka(cocok)
    hasil = {"baris_asal": ba, "kunci_asal": ka, "baris_tujuan": bt, "kunci_tujuan": kt, "cocok": cocok,
             "persen_cocok": round(100 * cocok / ba, 2) if ba and cocok is not None else None,
             "kardinalitas": None, "alasan": None}
    if not bt:
        hasil["alasan"] = "Dataset tujuan tidak punya baris dengan kunci terisi."
    elif not ba:
        hasil["alasan"] = "Dataset asal tidak punya baris dengan kunci terisi."
    elif bt != kt:
        hasil["alasan"] = (f"Kunci tujuan tidak unik ({kt} nilai untuk {bt} baris); relasi ini akan menggandakan "
                           "baris asal.")
    elif not cocok:
        hasil["alasan"] = "Tidak ada nilai kunci asal yang ditemukan di tujuan."
    else:
        hasil["kardinalitas"] = "1:1" if ba == ka else "n:1"
    return hasil


# ---------------------------------------------------------------- core DB dan tenant

_KOLOM_RELASI = ("id", "dataset_asal_id", "dataset_tujuan_id", "pasangan_kolom", "kardinalitas", "sumber_usulan",
                 "status", "bukti", "dibuat_oleh", "disahkan_oleh", "disahkan_pada", "created_at", "updated_at")


def _baris(row) -> dict:
    b = {k: row[k] for k in _KOLOM_RELASI}
    for k in ("pasangan_kolom", "bukti"):
        b[k] = katalog_data._json(b[k])
    for k in ("disahkan_pada", "created_at", "updated_at"):
        b[k] = b[k].isoformat() if b[k] else None
    return b


async def _dataset_sumber(core_pool, db_connection_id: int, skema: dict) -> list[dict]:
    hasil = []
    for d in await katalog_data.daftar_dataset(core_pool, db_connection_id):
        detail = await katalog_data.detail_dataset(core_pool, d["id"])
        kolom = kolom_dataset(detail, skema) if not detail.get("galat") else {}
        hasil.append({"id": d["id"], "kode": d["kode"], "nama": d["nama"], "aktif": d["aktif"],
                      "galat": detail.get("galat"), "sql": detail.get("sql"),
                      "tabel": {k["tabel"] for k in detail.get("kolom") or []}, "kolom": kolom})
    return hasil


async def usulan_sumber(core_pool, db_connection_id: int) -> dict:
    """Usulan relasi untuk dataset sumber ini; tidak menyentuh database tenant."""
    _t, skema, _e, _d = await pd._konteks_tenant(core_pool, db_connection_id)
    dataset = [d for d in await _dataset_sumber(core_pool, db_connection_id, skema) if not d["galat"]]
    tersimpan = {(r["dataset_asal_id"], r["dataset_tujuan_id"], json.dumps(katalog_data._json(r["pasangan_kolom"])))
                 for r in await core_pool.fetch(
                     "SELECT r.dataset_asal_id, r.dataset_tujuan_id, r.pasangan_kolom FROM relasi_dataset r "
                     "JOIN dataset d ON d.id = r.dataset_asal_id WHERE d.db_connection_id = $1", db_connection_id)}
    items = [u for u in usulan_pasangan(dataset)
             if (u["dataset_asal_id"], u["dataset_tujuan_id"], json.dumps(u["pasangan_kolom"])) not in tersimpan]
    return {"items": items, "dataset": [{"id": d["id"], "kode": d["kode"], "nama": d["nama"],
                                         "kolom": sorted(d["kolom"])} for d in dataset]}


async def _siapkan(core_pool, db_connection_id: int, payload: dict):
    tenant, skema, _e, dilarang = await pd._konteks_tenant(core_pool, db_connection_id)
    dataset = {d["id"]: d for d in await _dataset_sumber(core_pool, db_connection_id, skema)}
    asal, tujuan = dataset.get(payload.get("dataset_asal_id")), dataset.get(payload.get("dataset_tujuan_id"))
    if asal is None or tujuan is None:
        raise katalog_data.KatalogTidakAda("Dataset asal atau tujuan tidak ada di sumber ini.")
    if asal["id"] == tujuan["id"]:
        raise RelasiTidakValid("Dataset asal dan tujuan harus berbeda.")
    for d in (asal, tujuan):
        if d["galat"]:
            raise RelasiTidakValid(f"Definisi dataset {d['kode']} tidak valid terhadap skema saat ini: {d['galat']}")
    pasangan = periksa_pasangan(payload.get("pasangan_kolom") or [], asal["kolom"], tujuan["kolom"])
    return tenant, skema, dilarang, asal, tujuan, pasangan


async def bukti(core_pool, db_connection_id: int, payload: dict, *, pool_manager=None, jalankan=None) -> dict:
    """Hitung bukti relasi dari data (baca-saja, setiap SQL lewat verifier)."""
    from app.services.database_source import _tenant, current_dialect, source_from_tenant, source_scope

    tenant, skema, dilarang, asal, tujuan, pasangan = await _siapkan(core_pool, db_connection_id, payload)
    if jalankan is None:
        from app.services.query_executor import verify_and_execute as jalankan
    if pool_manager is None:
        from app.services.tenant_pool import get_tenant_pool_manager
        pool_manager = get_tenant_pool_manager()
    hasil: dict[str, dict] = {}
    token = _tenant.set(tenant)
    try:
        with source_scope(source_from_tenant(tenant)):
            dialect = current_dialect()
            tugas = {
                "asal": susun_sql_kunci(asal["sql"], [p["asal"] for p in pasangan], dialect),
                "tujuan": susun_sql_kunci(tujuan["sql"], [p["tujuan"] for p in pasangan], dialect),
                "cocok": susun_sql_cocok(asal["sql"], tujuan["sql"], pasangan, dialect),
            }
            pool_tenant = await pool_manager.get_pool(tenant)
            for nama, sql in tugas.items():
                r = await jalankan(pool_tenant, sql, skema, kb_forbidden=dilarang)
                verdict = r.get("verdict") or {}
                if not verdict.get("ok"):
                    raise RelasiTidakValid(f"Bukti relasi tidak dapat dihitung: verifier menolak "
                                           f"({verdict.get('gate')}): {verdict.get('reason')}")
                baris = pd._baris_dict(r.get("result") or {})
                hasil[nama] = baris[0] if baris else {}
    finally:
        _tenant.reset(token)
    return {"dataset_asal_id": asal["id"], "dataset_tujuan_id": tujuan["id"], "asal": asal["kode"],
            "tujuan": tujuan["kode"], "pasangan_kolom": pasangan,
            **nilai_bukti(hasil["asal"], hasil["tujuan"], hasil["cocok"].get("cocok"))}


async def simpan(core_pool, db_connection_id: int, payload: dict, user_id: int | None, **opsi) -> dict:
    """Buktikan lalu simpan sebagai usulan. Kardinalitas dari bukti; relasi tanpa bukti layak ditolak."""
    b = await bukti(core_pool, db_connection_id, payload, **opsi)
    if b["kardinalitas"] is None:
        raise RelasiTidakValid(b["alasan"])
    terbalik = await core_pool.fetchval(
        "SELECT 1 FROM relasi_dataset WHERE dataset_asal_id = $1 AND dataset_tujuan_id = $2 AND pasangan_kolom = $3::jsonb",
        b["dataset_tujuan_id"], b["dataset_asal_id"],
        json.dumps([{"asal": p["tujuan"], "tujuan": p["asal"]} for p in b["pasangan_kolom"]]))
    if terbalik:
        raise katalog_data.KatalogBentrok("Relasi yang sama dengan arah terbalik sudah tersimpan.")
    sumber = payload.get("sumber_usulan") if payload.get("sumber_usulan") in ("foreign_key", "profil") else "manual"
    bukti_simpan = {k: b[k] for k in ("baris_asal", "kunci_asal", "baris_tujuan", "kunci_tujuan", "cocok",
                                      "persen_cocok")}
    row = await core_pool.fetchrow(
        "INSERT INTO relasi_dataset (dataset_asal_id, dataset_tujuan_id, pasangan_kolom, kardinalitas, sumber_usulan, "
        " bukti, dibuat_oleh) VALUES ($1, $2, $3::jsonb, $4, $5, $6::jsonb, $7) "
        "ON CONFLICT (dataset_asal_id, dataset_tujuan_id, pasangan_kolom) DO NOTHING RETURNING id",
        b["dataset_asal_id"], b["dataset_tujuan_id"], json.dumps(b["pasangan_kolom"]), b["kardinalitas"], sumber,
        json.dumps(bukti_simpan), user_id)
    if row is None:
        raise katalog_data.KatalogBentrok("Relasi ini sudah tersimpan.")
    return await detail(core_pool, row["id"])


async def _ambil(core_pool, relasi_id: int) -> dict:
    row = await core_pool.fetchrow(f"SELECT {', '.join(_KOLOM_RELASI)} FROM relasi_dataset WHERE id = $1", relasi_id)
    if row is None:
        raise katalog_data.KatalogTidakAda("Relasi tidak ditemukan.")
    return _baris(row)


async def detail(core_pool, relasi_id: int) -> dict:
    r = await _ambil(core_pool, relasi_id)
    db = await core_pool.fetchval("SELECT db_connection_id FROM dataset WHERE id = $1", r["dataset_asal_id"])
    for item in (await daftar(core_pool, db))["items"]:
        if item["id"] == relasi_id:
            return item
    return r


async def daftar(core_pool, db_connection_id: int) -> dict:
    """Relasi tersimpan untuk sumber ini, masing-masing diperiksa ulang terhadap definisi dataset saat ini."""
    rows = await core_pool.fetch(
        f"SELECT {', '.join('r.' + k for k in _KOLOM_RELASI)} FROM relasi_dataset r "
        "JOIN dataset d ON d.id = r.dataset_asal_id WHERE d.db_connection_id = $1 ORDER BY r.id", db_connection_id)
    if not rows:
        return {"items": []}
    try:
        _t, skema, _e, _d = await pd._konteks_tenant(core_pool, db_connection_id)
    except (pd.ProfilTidakTersedia, ValueError) as e:
        return {"items": [{**_baris(r), "galat": str(e)} for r in rows]}
    dataset = {d["id"]: d for d in await _dataset_sumber(core_pool, db_connection_id, skema)}
    items = []
    for row in rows:
        r = _baris(row)
        asal, tujuan = dataset.get(r["dataset_asal_id"]), dataset.get(r["dataset_tujuan_id"])
        r["asal"], r["tujuan"] = asal and asal["kode"], tujuan and tujuan["kode"]
        r["galat"] = None
        try:
            if not asal or not tujuan or asal["galat"] or tujuan["galat"]:
                raise RelasiTidakValid("Definisi dataset asal atau tujuan tidak valid terhadap skema saat ini.")
            periksa_pasangan(r["pasangan_kolom"], asal["kolom"], tujuan["kolom"])
        except RelasiTidakValid as e:
            r["galat"] = str(e)
        items.append(r)
    return {"items": items}


async def ubah_status(core_pool, relasi_id: int, status: str, user_id: int | None) -> dict:
    if status not in STATUS:
        raise RelasiTidakValid(f"Status harus salah satu dari: {', '.join(STATUS)}.")
    r = await detail(core_pool, relasi_id)
    if status == "disahkan" and r.get("galat"):
        raise RelasiTidakValid(f"Relasi tidak dapat disahkan: {r['galat']}")
    await core_pool.execute(
        "UPDATE relasi_dataset SET status = $2::varchar, disahkan_oleh = CASE WHEN $2::varchar = 'disahkan' THEN $3::int END, "
        " disahkan_pada = CASE WHEN $2::varchar = 'disahkan' THEN now() END, updated_at = now() WHERE id = $1",
        relasi_id, status, user_id)
    return await detail(core_pool, relasi_id)


async def hapus(core_pool, relasi_id: int) -> None:
    await _ambil(core_pool, relasi_id)
    await core_pool.execute("DELETE FROM relasi_dataset WHERE id = $1", relasi_id)
