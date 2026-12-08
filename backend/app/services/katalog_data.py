"""Penyimpanan katalog data buatan admin sistem: deskripsi objek, dataset, metrik (migrasi 043).

Validasi definisi ada di `katalog_definisi` (murni). Modul ini mengatur versi, salinan
definisi per versi (`katalog_versi`), dan pengesahan:
- perubahan definisi dataset menaikkan versi dataset dan mengembalikan metrik yang sudah
  disahkan di atasnya ke draf (angkanya bisa berubah, jadi pengesahan lama tidak berlaku);
- perubahan definisi metrik (ekspresi, aditif, satuan) menaikkan versi dan mengembalikannya ke draf;
- status tidak pernah naik otomatis: pengesahan hanya lewat `sahkan_metrik`.
"""
from __future__ import annotations

import json

from app.services import katalog_definisi as kd
from app.services.galat_domain import Bentrok, TidakDitemukan
from app.services.database_source import ENGINES
from app.services.kategori_pohon import katalog_tabel_sumber


class KatalogTidakAda(TidakDitemukan, LookupError):
    pass


class KatalogBentrok(Bentrok, ValueError):
    pass


_DEFINISI_DATASET = ("sumber_sql_from", "filter_wajib", "kolom_tanggal", "dimensi", "grain")
_DEFINISI_METRIK = ("ekspresi", "aditif", "satuan")
_KOLOM_DATASET = ("id", "db_connection_id", "kode", "nama", "deskripsi", "sumber_sql_from",
                  "filter_wajib", "kolom_tanggal", "grain", "dimensi", "versi", "aktif",
                  "created_at", "updated_at", "domain")
DOMAIN_KESIAPAN = ("penjualan_unit", "pembelian", "servis", "stok")
_KOLOM_METRIK = ("id", "dataset_id", "kode", "nama", "sinonim", "deskripsi", "ekspresi", "aditif",
                 "satuan", "status", "disahkan_oleh", "disahkan_pada", "versi", "aktif",
                 "created_at", "updated_at")


def _json(nilai):
    if isinstance(nilai, str):
        try:
            return json.loads(nilai)
        except ValueError:
            return nilai
    return nilai


def _baris(row, kolom) -> dict:
    hasil = {k: row[k] for k in kolom if k in row.keys()}
    for k in ("filter_wajib", "dimensi", "sinonim"):
        if k in hasil:
            hasil[k] = _json(hasil[k])
    for k in ("created_at", "updated_at", "disahkan_pada"):
        if hasil.get(k) is not None:
            hasil[k] = hasil[k].isoformat()
    return hasil


async def konteks_sumber(pool, db_connection_id: int) -> tuple[dict, str]:
    """(katalog skema, dialek sqlglot) untuk satu sumber; gagal jelas bila belum ada snapshot."""
    engine = await pool.fetchval(
        "SELECT db_engine FROM db_connections WHERE id = $1 AND is_active = TRUE", db_connection_id)
    if engine is None:
        raise KatalogTidakAda("Sumber data tidak ditemukan atau tidak aktif.")
    katalog = await katalog_tabel_sumber(pool, db_connection_id)
    if not katalog:
        raise kd.DefinisiTidakValid(
            "Snapshot skema sumber ini belum ada; muat skema dari menu tenant terlebih dahulu.")
    return katalog, ENGINES[engine]["dialect"]


async def _simpan_versi(conn, entitas: str, entitas_id: int, versi: int, definisi: dict,
                        user_id: int | None) -> None:
    await conn.execute(
        "INSERT INTO katalog_versi (entitas, entitas_id, versi, definisi, dibuat_oleh) "
        "VALUES ($1, $2, $3, $4::jsonb, $5) ON CONFLICT (entitas, entitas_id, versi) DO NOTHING",
        entitas, entitas_id, versi, json.dumps(definisi, ensure_ascii=False, default=str), user_id)


def _definisi_dataset(d: dict) -> dict:
    return {k: d.get(k) for k in ("kode", "nama", "deskripsi", *_DEFINISI_DATASET)}


def _definisi_metrik(m: dict) -> dict:
    return {k: m.get(k) for k in ("kode", "nama", "deskripsi", "sinonim", *_DEFINISI_METRIK)}


# ---------------------------------------------------------------- dataset

async def daftar_dataset(pool, db_connection_id: int) -> list[dict]:
    baris = await pool.fetch(
        f"SELECT {', '.join('d.' + k for k in _KOLOM_DATASET)}, "
        "       count(m.id) AS jumlah_metrik, "
        "       count(m.id) FILTER (WHERE m.status = 'disahkan') AS metrik_disahkan "
        "FROM dataset d LEFT JOIN metrik m ON m.dataset_id = d.id "
        "WHERE d.db_connection_id = $1 GROUP BY d.id ORDER BY d.kode", db_connection_id)
    return [{**_baris(r, _KOLOM_DATASET), "jumlah_metrik": r["jumlah_metrik"],
             "metrik_disahkan": r["metrik_disahkan"]} for r in baris]


async def _ambil_dataset(conn, dataset_id: int) -> dict:
    row = await conn.fetchrow(f"SELECT {', '.join(_KOLOM_DATASET)} FROM dataset WHERE id = $1", dataset_id)
    if row is None:
        raise KatalogTidakAda("Dataset tidak ditemukan.")
    return _baris(row, _KOLOM_DATASET)


async def detail_dataset(pool, dataset_id: int) -> dict:
    """Dataset + kolom keluaran + SQL tersusun + metrik. Definisi lama yang kini tidak cocok
    dengan katalog (mis. kolom dihapus dari sumber) ditandai `galat`, bukan disembunyikan."""
    data = await _ambil_dataset(pool, dataset_id)
    metrik = await pool.fetch(
        f"SELECT {', '.join(_KOLOM_METRIK)} FROM metrik WHERE dataset_id = $1 ORDER BY kode", dataset_id)
    data["metrik"] = [_baris(r, _KOLOM_METRIK) for r in metrik]
    try:
        katalog, dialect = await konteks_sumber(pool, data["db_connection_id"])
        definisi = kd.periksa_dataset({**data, "kode": data["kode"]}, katalog, dialect)
        data["kolom"] = [{"nama": k["nama"], "tabel": k["tabel"], "kolom": k["kolom"]}
                         for k in definisi["_kolom"]]
        data["sql"] = kd.susun_sql_dataset(definisi, dialect)
        data["galat"] = None
    except (kd.DefinisiTidakValid, KatalogTidakAda) as e:
        data["kolom"], data["sql"], data["galat"] = [], None, str(e)
    return data


async def periksa_dataset(pool, db_connection_id: int, payload: dict) -> dict:
    """Validasi tanpa menyimpan: kolom keluaran dan SQL tersusun untuk pratinjau admin."""
    katalog, dialect = await konteks_sumber(pool, db_connection_id)
    definisi = kd.periksa_dataset(payload, katalog, dialect)
    return {"kolom": [{"nama": k["nama"], "tabel": k["tabel"], "kolom": k["kolom"]}
                      for k in definisi["_kolom"]],
            "sql": kd.susun_sql_dataset(definisi, dialect),
            "filter_wajib": definisi["filter_wajib"], "dimensi": definisi["dimensi"],
            "kolom_tanggal": definisi["kolom_tanggal"]}


async def buat_dataset(pool, db_connection_id: int, payload: dict, user_id: int | None) -> dict:
    katalog, dialect = await konteks_sumber(pool, db_connection_id)
    d = kd.periksa_dataset(payload, katalog, dialect)
    async with pool.acquire() as conn:
        async with conn.transaction():
            ada = await conn.fetchval(
                "SELECT 1 FROM dataset WHERE db_connection_id = $1 AND kode = $2",
                db_connection_id, d["kode"])
            if ada:
                raise KatalogBentrok(f"Kode dataset '{d['kode']}' sudah dipakai di sumber ini.")
            dataset_id = await conn.fetchval(
                "INSERT INTO dataset (db_connection_id, kode, nama, deskripsi, sumber_sql_from, "
                " filter_wajib, kolom_tanggal, grain, dimensi, created_by, updated_by, domain) "
                "VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8, $9::jsonb, $10, $10, $11) RETURNING id",
                db_connection_id, d["kode"], d["nama"], d["deskripsi"], d["sumber_sql_from"],
                json.dumps(d["filter_wajib"]), d["kolom_tanggal"], d["grain"],
                json.dumps(d["dimensi"], ensure_ascii=False), user_id, _domain(payload.get("domain")))
            await _simpan_versi(conn, "dataset", dataset_id, 1, _definisi_dataset(d), user_id)
    return await detail_dataset(pool, dataset_id)


async def ubah_dataset(pool, dataset_id: int, payload: dict, user_id: int | None) -> dict:
    """Kode dataset tidak dapat diubah (dirujuk SQL bebas pada fase 4)."""
    lama = await _ambil_dataset(pool, dataset_id)
    katalog, dialect = await konteks_sumber(pool, lama["db_connection_id"])
    gabung = {**lama, **{k: v for k, v in payload.items() if v is not None}, "kode": lama["kode"]}
    d = kd.periksa_dataset(gabung, katalog, dialect)
    definisi_berubah = any(not _setara(d.get(k), lama.get(k)) for k in _DEFINISI_DATASET)
    aktif = lama["aktif"] if payload.get("aktif") is None else bool(payload["aktif"])
    domain = lama.get("domain") if payload.get("domain") is None else _domain(payload["domain"])
    versi = lama["versi"] + 1 if definisi_berubah else lama["versi"]
    async with pool.acquire() as conn:
        async with conn.transaction():
            hasil_update = await conn.execute(
                "UPDATE dataset SET nama = $2, deskripsi = $3, sumber_sql_from = $4, "
                " filter_wajib = $5::jsonb, kolom_tanggal = $6, grain = $7, dimensi = $8::jsonb, "
                " versi = $9, aktif = $10, updated_by = $11, updated_at = CURRENT_TIMESTAMP, domain = $13 "
                "WHERE id = $1 AND versi = $12",
                dataset_id, d["nama"], d["deskripsi"], d["sumber_sql_from"],
                json.dumps(d["filter_wajib"]), d["kolom_tanggal"], d["grain"],
                json.dumps(d["dimensi"], ensure_ascii=False), versi, aktif, user_id, lama["versi"], domain)
            _pastikan_tidak_bentrok(hasil_update)
            turun = 0
            if definisi_berubah:
                await _simpan_versi(conn, "dataset", dataset_id, versi, _definisi_dataset(d), user_id)
                turun = int((await conn.execute(
                    "UPDATE metrik SET status = 'draf', disahkan_oleh = NULL, disahkan_pada = NULL, "
                    " updated_by = $2, updated_at = CURRENT_TIMESTAMP "
                    "WHERE dataset_id = $1 AND status = 'disahkan'", dataset_id, user_id)).split()[-1])
                # Relasi disahkan terhadap definisi lama; kunci gabungnya perlu diperiksa ulang (Fase 2.4).
                await conn.execute(
                    "UPDATE relasi_dataset SET status = 'usulan', disahkan_oleh = NULL, disahkan_pada = NULL, "
                    " updated_at = now() WHERE status = 'disahkan' AND $1 IN (dataset_asal_id, dataset_tujuan_id)",
                    dataset_id)
    hasil = await detail_dataset(pool, dataset_id)
    hasil["metrik_kembali_draf"] = turun
    return hasil


def _domain(nilai) -> str | None:
    """Domain kesiapan dataset (Fase 2.5); "" atau None berarti tidak mewakili domain mana pun."""
    if not nilai:
        return None
    if nilai not in DOMAIN_KESIAPAN:
        raise kd.DefinisiTidakValid(f"Domain harus salah satu dari: {', '.join(DOMAIN_KESIAPAN)}.")
    return nilai


def _pastikan_tidak_bentrok(status_update: str) -> None:
    """UPDATE bersyarat versi lama: 0 baris berarti definisi sudah diubah admin lain sejak dibaca."""
    if str(status_update).split()[-1] == "0":
        raise KatalogBentrok("Definisi sudah diubah admin lain. Muat ulang lalu ulangi perubahan.")


def _setara(a, b) -> bool:
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


async def hapus_dataset(pool, dataset_id: int) -> None:
    await _ambil_dataset(pool, dataset_id)
    jumlah = await pool.fetchval("SELECT count(*) FROM metrik WHERE dataset_id = $1", dataset_id)
    if jumlah:
        raise KatalogBentrok(
            f"Dataset masih memiliki {jumlah} metrik. Hapus metriknya dulu, atau nonaktifkan dataset.")
    await pool.execute("DELETE FROM dataset WHERE id = $1", dataset_id)


# ---------------------------------------------------------------- metrik

async def _ambil_metrik(conn, metrik_id: int) -> dict:
    row = await conn.fetchrow(f"SELECT {', '.join(_KOLOM_METRIK)} FROM metrik WHERE id = $1", metrik_id)
    if row is None:
        raise KatalogTidakAda("Metrik tidak ditemukan.")
    return _baris(row, _KOLOM_METRIK)


async def _kolom_dataset(pool, dataset_id: int) -> tuple[dict, list[dict], str]:
    data = await _ambil_dataset(pool, dataset_id)
    katalog, dialect = await konteks_sumber(pool, data["db_connection_id"])
    definisi = kd.periksa_dataset(data, katalog, dialect)
    return definisi, definisi["_kolom"], dialect


async def buat_metrik(pool, dataset_id: int, payload: dict, user_id: int | None) -> dict:
    definisi, kolom, dialect = await _kolom_dataset(pool, dataset_id)
    m = kd.periksa_metrik(payload, kolom, dialect)
    async with pool.acquire() as conn:
        async with conn.transaction():
            if await conn.fetchval("SELECT 1 FROM metrik WHERE dataset_id = $1 AND kode = $2",
                                   dataset_id, m["kode"]):
                raise KatalogBentrok(f"Kode metrik '{m['kode']}' sudah dipakai di dataset ini.")
            metrik_id = await conn.fetchval(
                "INSERT INTO metrik (dataset_id, kode, nama, sinonim, deskripsi, ekspresi, aditif, "
                " satuan, created_by, updated_by) "
                "VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7, $8, $9, $9) RETURNING id",
                dataset_id, m["kode"], m["nama"], json.dumps(m["sinonim"], ensure_ascii=False),
                m["deskripsi"], m["ekspresi"], m["aditif"], m["satuan"], user_id)
            await _simpan_versi(conn, "metrik", metrik_id, 1, _definisi_metrik(m), user_id)
    return await detail_metrik(pool, metrik_id)


async def detail_metrik(pool, metrik_id: int) -> dict:
    m = await _ambil_metrik(pool, metrik_id)
    try:
        definisi, _, dialect = await _kolom_dataset(pool, m["dataset_id"])
        m["sql"] = kd.susun_sql_metrik(kd.susun_sql_dataset(definisi, dialect), m, dialect)
        m["galat"] = None
    except (kd.DefinisiTidakValid, KatalogTidakAda) as e:
        m["sql"], m["galat"] = None, str(e)
    return m


async def ubah_metrik(pool, metrik_id: int, payload: dict, user_id: int | None) -> dict:
    lama = await _ambil_metrik(pool, metrik_id)
    _, kolom, dialect = await _kolom_dataset(pool, lama["dataset_id"])
    gabung = {**lama, **{k: v for k, v in payload.items() if v is not None}, "kode": lama["kode"]}
    m = kd.periksa_metrik(gabung, kolom, dialect)
    definisi_berubah = any(not _setara(m.get(k), lama.get(k)) for k in _DEFINISI_METRIK)
    berubah_apa_pun = definisi_berubah or any(
        not _setara(m.get(k), lama.get(k)) for k in ("nama", "deskripsi", "sinonim"))
    versi = lama["versi"] + 1 if berubah_apa_pun else lama["versi"]
    aktif = lama["aktif"] if payload.get("aktif") is None else bool(payload["aktif"])
    async with pool.acquire() as conn:
        async with conn.transaction():
            hasil_update = await conn.execute(
                "UPDATE metrik SET nama = $2, sinonim = $3::jsonb, deskripsi = $4, ekspresi = $5, "
                " aditif = $6, satuan = $7, versi = $8, aktif = $9, updated_by = $10, "
                " updated_at = CURRENT_TIMESTAMP, "
                " status = CASE WHEN $11 THEN 'draf' ELSE status END, "
                " disahkan_oleh = CASE WHEN $11 THEN NULL ELSE disahkan_oleh END, "
                " disahkan_pada = CASE WHEN $11 THEN NULL ELSE disahkan_pada END "
                "WHERE id = $1 AND versi = $12",
                metrik_id, m["nama"], json.dumps(m["sinonim"], ensure_ascii=False), m["deskripsi"],
                m["ekspresi"], m["aditif"], m["satuan"], versi, aktif, user_id, definisi_berubah, lama["versi"])
            _pastikan_tidak_bentrok(hasil_update)
            if berubah_apa_pun:
                await _simpan_versi(conn, "metrik", metrik_id, versi, _definisi_metrik(m), user_id)
    hasil = await detail_metrik(pool, metrik_id)
    hasil["kembali_draf"] = definisi_berubah and lama["status"] == "disahkan"
    return hasil


async def sahkan_metrik(pool, metrik_id: int, user_id: int | None) -> dict:
    """Sahkan definisi metrik yang sedang berlaku.

    Baris metrik (FOR UPDATE) dan datasetnya (FOR SHARE) dikunci selama validasi, sehingga suntingan yang
    berjalan bersamaan menunggu dan status disahkan tidak menempel pada definisi yang belum diperiksa.
    """
    await _ambil_metrik(pool, metrik_id)
    async with pool.acquire() as conn:
        async with conn.transaction():
            terkunci = await conn.fetchrow(
                "SELECT m.versi, d.versi AS versi_dataset FROM metrik m "
                "JOIN dataset d ON d.id = m.dataset_id WHERE m.id = $1 FOR UPDATE OF m FOR SHARE OF d",
                metrik_id)
            if terkunci is None:
                raise KatalogTidakAda("Metrik tidak ditemukan.")
            m = await detail_metrik(conn, metrik_id)
            if m["galat"]:
                raise kd.DefinisiTidakValid(f"Metrik tidak dapat disahkan: {m['galat']}")
            if not m["aktif"]:
                raise KatalogBentrok("Metrik nonaktif tidak dapat disahkan.")
            await conn.execute(
                "UPDATE metrik SET status = 'disahkan', disahkan_oleh = $2, disahkan_pada = CURRENT_TIMESTAMP, "
                " updated_by = $2, updated_at = CURRENT_TIMESTAMP WHERE id = $1 AND versi = $3",
                metrik_id, user_id, terkunci["versi"])
    return await detail_metrik(pool, metrik_id)


async def cabut_pengesahan(pool, metrik_id: int, user_id: int | None) -> dict:
    await _ambil_metrik(pool, metrik_id)
    await pool.execute(
        "UPDATE metrik SET status = 'draf', disahkan_oleh = NULL, disahkan_pada = NULL, "
        " updated_by = $2, updated_at = CURRENT_TIMESTAMP WHERE id = $1", metrik_id, user_id)
    return await detail_metrik(pool, metrik_id)


async def hapus_metrik(pool, metrik_id: int) -> None:
    await _ambil_metrik(pool, metrik_id)
    await pool.execute("DELETE FROM metrik WHERE id = $1", metrik_id)


async def riwayat(pool, entitas: str, entitas_id: int) -> list[dict]:
    if entitas not in {"dataset", "metrik"}:
        raise KatalogTidakAda("Jenis riwayat tidak dikenal.")
    baris = await pool.fetch(
        "SELECT kv.versi, kv.definisi, kv.dibuat_pada, u.username AS dibuat_oleh "
        "FROM katalog_versi kv LEFT JOIN users u ON u.id = kv.dibuat_oleh "
        "WHERE kv.entitas = $1 AND kv.entitas_id = $2 ORDER BY kv.versi DESC", entitas, entitas_id)
    return [{"versi": r["versi"], "definisi": _json(r["definisi"]),
             "dibuat_pada": r["dibuat_pada"].isoformat(), "dibuat_oleh": r["dibuat_oleh"]}
            for r in baris]


# ---------------------------------------------------------------- deskripsi objek

async def daftar_deskripsi(pool, db_connection_id: int, tabel: str | None = None) -> list[dict]:
    nilai: list = [db_connection_id]
    kondisi = "db_connection_id = $1"
    if tabel:
        nilai.append(tabel.strip().lower())
        kondisi += " AND lower(objek_tabel) = $2"
    baris = await pool.fetch(
        "SELECT objek_tabel, objek_kolom, deskripsi, updated_at FROM objek_deskripsi "
        f"WHERE {kondisi} ORDER BY lower(objek_tabel), lower(coalesce(objek_kolom, ''))", *nilai)
    return [{"tabel": r["objek_tabel"], "kolom": r["objek_kolom"], "deskripsi": r["deskripsi"],
             "updated_at": r["updated_at"].isoformat()} for r in baris]


def _objek_kanonik(katalog: dict, tabel: str, kolom: str | None) -> tuple[str, str | None]:
    info = katalog.get((tabel or "").strip().lower())
    if info is None:
        raise kd.DefinisiTidakValid(f"Tabel/view '{tabel}' tidak ada di katalog skema sumber ini.")
    if kolom in (None, ""):
        return info["nama"], None
    asli = next((c for c in info["kolom"] if c.lower() == kolom.strip().lower()), None)
    if asli is None:
        raise kd.DefinisiTidakValid(f"Kolom '{kolom}' tidak ada di '{info['nama']}'.")
    return info["nama"], asli


async def simpan_deskripsi(pool, db_connection_id: int, tabel: str, kolom: str | None,
                           deskripsi: str, user_id: int | None) -> dict:
    katalog, _ = await konteks_sumber(pool, db_connection_id)
    tabel, kolom = _objek_kanonik(katalog, tabel, kolom)
    teks = (deskripsi or "").strip()
    if not teks or len(teks) > 1000:
        raise kd.DefinisiTidakValid("Deskripsi wajib diisi (maks 1000 karakter).")
    await pool.execute(
        "INSERT INTO objek_deskripsi (db_connection_id, objek_tabel, objek_kolom, deskripsi, updated_by) "
        "VALUES ($1, $2, $3, $4, $5) "
        "ON CONFLICT (db_connection_id, lower(objek_tabel), lower(coalesce(objek_kolom, ''))) "
        "DO UPDATE SET deskripsi = EXCLUDED.deskripsi, updated_by = EXCLUDED.updated_by, "
        " updated_at = CURRENT_TIMESTAMP",
        db_connection_id, tabel, kolom, teks, user_id)
    return {"tabel": tabel, "kolom": kolom, "deskripsi": teks}


async def hapus_deskripsi(pool, db_connection_id: int, tabel: str, kolom: str | None) -> int:
    hasil = await pool.execute(
        "DELETE FROM objek_deskripsi WHERE db_connection_id = $1 AND lower(objek_tabel) = $2 "
        "AND lower(coalesce(objek_kolom, '')) = $3",
        db_connection_id, (tabel or "").strip().lower(), (kolom or "").strip().lower())
    return int(hasil.split()[-1])


async def objek_tabel(pool, db_connection_id: int, tabel: str) -> dict:
    """Kolom satu tabel/view dari katalog + deskripsinya (untuk formulir admin)."""
    katalog, _ = await konteks_sumber(pool, db_connection_id)
    info = katalog.get((tabel or "").strip().lower())
    if info is None:
        raise KatalogTidakAda(f"Tabel/view '{tabel}' tidak ada di katalog skema sumber ini.")
    deskripsi = {(d["kolom"] or "").lower(): d["deskripsi"]
                 for d in await daftar_deskripsi(pool, db_connection_id, info["nama"])}
    return {"tabel": info["nama"], "tipe": info["tipe"], "deskripsi": deskripsi.get(""),
            "kolom": [{"nama": c, "deskripsi": deskripsi.get(c.lower())} for c in info["kolom"]]}


# ---------------------------------------------------------------- salin lintas sumber (review 4.7)

async def _isi_katalog_sumber(pool, db_connection_id: int) -> tuple[list[dict], list[dict]]:
    """(dataset dengan metriknya, deskripsi objek) milik satu sumber, urut kode."""
    dataset = []
    for d in await daftar_dataset(pool, db_connection_id):
        metrik = await pool.fetch(
            f"SELECT {', '.join(_KOLOM_METRIK)} FROM metrik WHERE dataset_id = $1 ORDER BY kode", d["id"])
        dataset.append({**d, "metrik": [_baris(r, _KOLOM_METRIK) for r in metrik]})
    return dataset, await daftar_deskripsi(pool, db_connection_id)


async def _rencana_salin(pool, sumber_id: int, tujuan_id: int) -> tuple[dict, list[dict]]:
    """Validasi setiap definisi sumber terhadap katalog skema tujuan.

    Status per butir: `siap` (lolos validasi, belum ada di tujuan), `sudah_ada` (kode/objek yang sama sudah ada di
    tujuan; tidak ditimpa), `tidak_valid` (galat validasi terhadap skema tujuan, atau datasetnya tidak valid).
    """
    if sumber_id == tujuan_id:
        raise kd.DefinisiTidakValid("Sumber dan tujuan salinan harus berbeda.")
    _, dialek_sumber = await konteks_sumber(pool, sumber_id)
    katalog, dialect = await konteks_sumber(pool, tujuan_id)
    if dialek_sumber != dialect:
        raise kd.DefinisiTidakValid("Katalog hanya dapat disalin antar sumber dengan jenis database yang sama.")
    dataset_sumber, deskripsi_sumber = await _isi_katalog_sumber(pool, sumber_id)
    dataset_tujuan = {d["kode"]: d for d in await daftar_dataset(pool, tujuan_id)}
    deskripsi_tujuan = {(d["tabel"].lower(), (d["kolom"] or "").lower())
                        for d in await daftar_deskripsi(pool, tujuan_id)}
    butir: list[dict] = []
    for d in deskripsi_sumber:
        b = {"jenis": "deskripsi", "tabel": d["tabel"], "kolom": d["kolom"], "deskripsi": d["deskripsi"]}
        try:
            b["tabel"], b["kolom"] = _objek_kanonik(katalog, d["tabel"], d["kolom"])
            ada = (b["tabel"].lower(), (b["kolom"] or "").lower()) in deskripsi_tujuan
            b["status"] = "sudah_ada" if ada else "siap"
        except kd.DefinisiTidakValid as e:
            b.update(status="tidak_valid", galat=str(e))
        butir.append(b)
    for d in dataset_sumber:
        b = {"jenis": "dataset", "kode": d["kode"], "nama": d["nama"], "aktif": d["aktif"]}
        kolom = None
        try:
            b["definisi"] = kd.periksa_dataset(d, katalog, dialect)
            kolom = b["definisi"]["_kolom"]
            b["status"] = "sudah_ada" if d["kode"] in dataset_tujuan else "siap"
        except kd.DefinisiTidakValid as e:
            b.update(status="tidak_valid", galat=str(e))
        butir.append(b)
        for m in d["metrik"]:
            bm = {"jenis": "metrik", "dataset": d["kode"], "kode": m["kode"], "nama": m["nama"],
                  "aktif": m["aktif"], "status_sumber": m["status"]}
            if b["status"] == "tidak_valid":
                bm.update(status="tidak_valid", galat="Dataset induknya tidak valid di sumber tujuan.")
            elif b["status"] == "sudah_ada":
                bm["status"] = "sudah_ada"
            else:
                try:
                    bm["definisi"] = kd.periksa_metrik(m, kolom, dialect)
                    bm["status"] = "siap"
                except kd.DefinisiTidakValid as e:
                    bm.update(status="tidak_valid", galat=str(e))
            butir.append(bm)
    return katalog, butir


def _laporan_salin(sumber_id: int, tujuan_id: int, butir: list[dict], diterapkan: bool) -> dict:
    ringkas = {s: sum(1 for b in butir if b["status"] == s) for s in ("siap", "sudah_ada", "tidak_valid")}
    return {"sumber_id": sumber_id, "tujuan_id": tujuan_id, "diterapkan": diterapkan, "ringkasan": ringkas,
            "butir": [{k: v for k, v in b.items() if k != "definisi"} for b in butir]}


async def salin_katalog(pool, sumber_id: int, tujuan_id: int, user_id: int | None,
                        terapkan: bool = False) -> dict:
    """Templat katalog lintas sumber: salin deskripsi, dataset, dan metrik ke sumber berskema sama.

    Tanpa `terapkan` hanya pratinjau. Dengan `terapkan`, semua butir harus lolos validasi terhadap skema tujuan
    (satu saja tidak valid, tidak ada yang disimpan). Butir yang sudah ada di tujuan dilewati, tidak ditimpa.
    Metrik masuk sebagai draf: pengesahan berlaku per sumber, jadi pemilik bisnis tujuan mengesahkan ulang.
    """
    import asyncpg

    _, butir = await _rencana_salin(pool, sumber_id, tujuan_id)
    if not terapkan:
        return _laporan_salin(sumber_id, tujuan_id, butir, False)
    if any(b["status"] == "tidak_valid" for b in butir):
        raise kd.DefinisiTidakValid(
            "Ada definisi yang tidak valid di sumber tujuan; tidak ada yang disalin. Periksa pratinjau.")
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                dataset_id = None
                for b in butir:
                    if b["status"] != "siap":
                        continue
                    if b["jenis"] == "deskripsi":
                        await conn.execute(
                            "INSERT INTO objek_deskripsi (db_connection_id, objek_tabel, objek_kolom, deskripsi, "
                            " updated_by) VALUES ($1, $2, $3, $4, $5)",
                            tujuan_id, b["tabel"], b["kolom"], b["deskripsi"], user_id)
                    elif b["jenis"] == "dataset":
                        d = b["definisi"]
                        dataset_id = await conn.fetchval(
                            "INSERT INTO dataset (db_connection_id, kode, nama, deskripsi, sumber_sql_from, "
                            " filter_wajib, kolom_tanggal, grain, dimensi, aktif, created_by, updated_by) "
                            "VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8, $9::jsonb, $10, $11, $11) RETURNING id",
                            tujuan_id, d["kode"], d["nama"], d["deskripsi"], d["sumber_sql_from"],
                            json.dumps(d["filter_wajib"]), d["kolom_tanggal"], d["grain"],
                            json.dumps(d["dimensi"], ensure_ascii=False), bool(b["aktif"]), user_id)
                        await _simpan_versi(conn, "dataset", dataset_id, 1, _definisi_dataset(d), user_id)
                    else:
                        m = b["definisi"]
                        # Metrik `siap` selalu mengikuti dataset `siap` induknya dalam urutan butir.
                        metrik_id = await conn.fetchval(
                            "INSERT INTO metrik (dataset_id, kode, nama, sinonim, deskripsi, ekspresi, aditif, "
                            " satuan, aktif, created_by, updated_by) "
                            "VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7, $8, $9, $10, $10) RETURNING id",
                            dataset_id, m["kode"], m["nama"], json.dumps(m["sinonim"], ensure_ascii=False),
                            m["deskripsi"], m["ekspresi"], m["aditif"], m["satuan"], bool(b["aktif"]), user_id)
                        await _simpan_versi(conn, "metrik", metrik_id, 1, _definisi_metrik(m), user_id)
    except asyncpg.UniqueViolationError as e:
        raise KatalogBentrok(
            "Katalog tujuan berubah selama penyalinan (kode atau deskripsi yang sama baru ditambahkan). "
            "Muat ulang pratinjau lalu ulangi.") from e
    return _laporan_salin(sumber_id, tujuan_id, butir, True)
