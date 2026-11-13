"""Katalog kategori & izin akses berbasis kategori (migrasi 033).

Modul ini menyatukan tiga lapis:

1. **Katalog** — validasi pohon kategori (kedalaman bebas, kode jalur stabil)
   dan operasi pemetaan objek per sumber database (tabel/view/kolom).
2. **Pemberian kategori ke role** — per (role, perusahaan), opsional per
   cabang; role yang sama boleh punya hak berbeda di cabang berbeda.
3. **Resolver izin efektif** — memetakan pemberian kategori menjadi bentuk
   izin yang SAMA dengan `role_guard.ambil_izin_role`
   (permission_mode/allowed_tables/denied_tables/denied_columns/
   allowed_branches_mode) sehingga `komposisikan_izin` dan
   `_siapkan_skema_efektif` bekerja tanpa perubahan.

Prinsip yang diikat (keputusan pemilik 2026-11-12/13):

- fail-closed: objek tanpa kategori TIDAK pernah masuk `allowed_tables`
  saat sumber ber-mode 'kategori' (migrasi bertahap per sumber);
- union: objek di beberapa kategori boleh dipakai bila SALAH SATU kategori
  yang memberinya sudah diberikan ke role;
- kategori induk yang diberikan mencakup turunannya saat evaluasi;
- deny lama (kolom/tabel dari role_permissions) tetap MENANG di atas
  kategori — dipakai lewat `gabung_izin_kategori`.

Modul ini tidak pernah mengeksekusi SQL tenant dan tidak menyentuh kredensial.
"""

from __future__ import annotations

import re

import logging

logger = logging.getLogger(__name__)


# ===========================================================================
# Exception domain (router memetakan ke HTTP)
# ===========================================================================
class KategoriTidakValid(ValueError):
    """Input kategori/pemetaan tidak valid (400)."""


class KategoriTidakAda(Exception):
    """Kategori/objek/role yang dituju tidak ditemukan (404/409)."""


class KategoriBentrok(Exception):
    """Operasi tidak boleh dilakukan karena masih dipakai (409)."""


# ===========================================================================
# Validasi & util murni
# ===========================================================================
_KODE_RE = re.compile(r"^[a-z0-9][a-z0-9/_-]{0,118}$")
_KODE_TANPA_KARAKTER_AKHIR_RE = re.compile(r"[^a-z0-9]+")
_RENTANG = ("tabel", "view", "kolom")


def usulkan_kode(nama: str, *, prefiks: str = "kustom") -> str:
    """Usulan kode jalur stabil dari nama bebas (dipakai form admin).

    Selalu diawali prefiks (`kustom/…`) supaya tidak bertabrakan dengan kode
    hasil import taksonomi resmi.
    """
    dasar = _KODE_TANPA_KARAKTER_AKHIR_RE.sub("-", (nama or "").strip().lower())
    dasar = dasar.strip("-")[:60] or "kategori-baru"
    return f"{prefiks}/{dasar}"


def normalisasi_kode(kode: str) -> str:
    """Kode jalur: huruf kecil, tanpa spasi; '/' sebagai pemisah level."""
    bersih = (kode or "").strip().lower()
    bersih = re.sub(r"\s+", "-", bersih)
    if not _KODE_RE.fullmatch(bersih):
        raise KategoriTidakValid(
            "Kode kategori hanya boleh huruf kecil/angka/'/'/'-'/'_' "
            "(contoh: unit/spk-unit).")
    return bersih


def _bersihkan_nama(nama: str) -> str:
    """Nama kategori = teks biasa, tanpa emoji.

    Emoji dibuang supaya label di panel admin dan konteks AI tetap teks biasa.
    """
    bersih = _POLA_EMOJI.sub("", nama or "")
    bersih = re.sub(r"\s{2,}", " ", bersih).strip()
    if not bersih or len(bersih) > 160:
        raise KategoriTidakValid("Nama kategori wajib diisi (maks 160 huruf).")
    return bersih


def _normalisasi_objek(objek: dict) -> dict:
    """Normalisasi satu objek pemetaan {tipe, tabel, kolom?}."""
    if not isinstance(objek, dict):
        raise KategoriTidakValid("Objek pemetaan harus berupa dict.")
    tipe = str(objek.get("tipe") or "").strip().lower()
    tabel = str(objek.get("tabel") or "").strip()
    kolom = objek.get("kolom")
    kolom = str(kolom).strip() if kolom is not None else None
    if tipe not in _RENTANG:
        raise KategoriTidakValid(f"Tipe objek tidak dikenal: {tipe!r}.")
    if not tabel or len(tabel) > 160:
        raise KategoriTidakValid("Nama tabel wajib diisi (maks 160 huruf).")
    if tipe == "kolom":
        if not kolom or len(kolom) > 160:
            raise KategoriTidakValid("Objek kolom wajib punya nama kolom.")
    elif kolom:
        raise KategoriTidakValid("Objek tabel/view tidak boleh punya kolom.")
    return {"tipe": tipe, "tabel": tabel, "kolom": kolom}


# ===========================================================================
# Katalog kategori
# ===========================================================================
_SQL_POHON = (
    "SELECT id, kode, nama, deskripsi, parent_id, urutan, is_active "
    "FROM kategori ORDER BY urutan, kode")

# Nama kategori adalah teks biasa: emoji dibuang saat simpan.
_POLA_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")


async def muat_pohon(pool, *, hanya_aktif: bool = False) -> list[dict]:
    """Seluruh kategori (datar); pemanggil menyusun pohon dari parent_id."""
    rows = await pool.fetch(_SQL_POHON)
    hasil = [dict(row) for row in rows]
    if hanya_aktif:
        hasil = [row for row in hasil if row.get("is_active")]
    return hasil


def susun_pohon(rows: list[dict]) -> list[dict]:
    """Datar -> pohon (list akar dengan 'children'); yatim ikut jadi akar."""
    simpul = {row["id"]: {**row, "children": []} for row in rows}
    akar: list[dict] = []
    for row in rows:
        induk = simpul.get(row.get("parent_id"))
        if induk is not None and induk is not row:
            induk["children"].append(simpul[row["id"]])
        else:
            akar.append(simpul[row["id"]])
    return akar


def jalur_kode(pohon: list[dict], kategori_id: int) -> str | None:
    """Kode jalur lengkap node (kode kategori memang sudah berupa jalur)."""
    def cari(nodes):
        for node in nodes:
            if node["id"] == kategori_id:
                return node["kode"]
            hasil = cari(node.get("children") or [])
            if hasil:
                return hasil
        return None
    return cari(pohon)


async def _ambil_kategori(pool, kategori_id: int) -> dict:
    row = await pool.fetchrow(
        "SELECT id, kode, nama, parent_id, is_active FROM kategori WHERE id = $1",
        kategori_id)
    if not row:
        raise KategoriTidakAda(f"Kategori id {kategori_id} tidak ditemukan.")
    return dict(row)


async def _cek_siklus(pool, kategori_id: int, parent_id: int | None) -> None:
    """Parent tidak boleh dirinya sendiri atau turunannya."""
    if parent_id is None:
        return
    if parent_id == kategori_id:
        raise KategoriTidakValid("Kategori tidak boleh menjadi induk dirinya sendiri.")
    baris = await pool.fetch(
        "WITH RECURSIVE atas AS ("
        "  SELECT id, parent_id FROM kategori WHERE id = $1 "
        "  UNION ALL "
        "  SELECT k.id, k.parent_id FROM kategori k JOIN atas a ON k.id = a.parent_id"
        ") SELECT id FROM atas WHERE id = $2",
        parent_id, kategori_id)
    if baris:
        raise KategoriTidakValid(
            "Induk yang dipilih berada di bawah kategori ini (siklus).")


async def buat_kategori(pool, *, kode: str, nama: str, deskripsi: str = "",
                        parent_id: int | None = None, urutan: int = 0,
                        user_id: int | None = None) -> dict:
    kode_bersih = normalisasi_kode(kode)
    nama_bersih = _bersihkan_nama(nama)
    if parent_id is not None:
        induk = await _ambil_kategori(pool, parent_id)
        if not induk["is_active"]:
            raise KategoriTidakValid("Kategori induk sedang nonaktif.")
    sudah = await pool.fetchval("SELECT 1 FROM kategori WHERE kode = $1", kode_bersih)
    if sudah:
        raise KategoriBentrok(f"Kode kategori '{kode_bersih}' sudah dipakai.")
    row = await pool.fetchrow(
        "INSERT INTO kategori (kode, nama, deskripsi, parent_id, urutan, updated_by) "
        "VALUES ($1, $2, $3, $4, $5, $6) "
        "RETURNING id, kode, nama, deskripsi, parent_id, urutan, is_active",
        kode_bersih, nama_bersih, (deskripsi or "").strip(), parent_id,
        int(urutan or 0), user_id)
    return dict(row)


async def ubah_kategori(pool, *, kategori_id: int, nama: str | None = None,
                        deskripsi: str | None = None,
                        parent_id: int | None = None, ubah_parent: bool = False,
                        urutan: int | None = None, is_active: bool | None = None,
                        user_id: int | None = None) -> dict:
    """Ubah atribut kategori. `ubah_parent=True` memindahkan node di pohon."""
    await _ambil_kategori(pool, kategori_id)
    bagian, nilai = [], []

    def tambah(fragmen: str, value) -> None:
        nilai.append(value)
        bagian.append(f"{fragmen} = ${len(nilai)}")

    if nama is not None:
        tambah("nama", _bersihkan_nama(nama))
    if deskripsi is not None:
        tambah("deskripsi", str(deskripsi).strip())
    if ubah_parent:
        if parent_id is not None:
            induk = await _ambil_kategori(pool, parent_id)
            if not induk["is_active"]:
                raise KategoriTidakValid("Kategori induk sedang nonaktif.")
            await _cek_siklus(pool, kategori_id, parent_id)
        tambah("parent_id", parent_id)
    if urutan is not None:
        tambah("urutan", int(urutan))
    if is_active is not None:
        tambah("is_active", bool(is_active))
    if not bagian:
        row = await _ambil_kategori(pool, kategori_id)
        return row
    nilai.append(kategori_id)
    posisi_id = len(nilai)
    if user_id is not None:
        nilai.append(user_id)
        bagian.append(f"updated_by = ${len(nilai)}")
    bagian.append("updated_at = CURRENT_TIMESTAMP")
    row = await pool.fetchrow(
        f"UPDATE kategori SET {', '.join(bagian)} WHERE id = ${posisi_id} "
        "RETURNING id, kode, nama, deskripsi, parent_id, urutan, is_active",
        *nilai)
    return dict(row)


async def hapus_kategori(pool, *, kategori_id: int) -> None:
    """Hapus PERMANEN — hanya untuk kategori kosong (tanpa anak/pemetaan/grant)."""
    await _ambil_kategori(pool, kategori_id)
    anak = await pool.fetchval(
        "SELECT 1 FROM kategori WHERE parent_id = $1 LIMIT 1", kategori_id)
    if anak:
        raise KategoriBentrok(
            "Kategori masih punya sub-kategori. Pindahkan atau hapus sub-nya dulu.")
    dipakai = await pool.fetchval(
        "SELECT 1 FROM kategori_objek WHERE kategori_id = $1 LIMIT 1", kategori_id)
    if dipakai:
        raise KategoriBentrok(
            "Kategori masih dipakai di pemetaan objek. Lepas pemetaannya dulu.")
    diberikan = await pool.fetchval(
        "SELECT 1 FROM role_kategori WHERE kategori_id = $1 LIMIT 1", kategori_id)
    if diberikan:
        raise KategoriBentrok(
            "Kategori masih diberikan ke role. Cabut pemberiannya dulu.")
    await pool.execute("DELETE FROM kategori WHERE id = $1", kategori_id)


# ===========================================================================
# Pemetaan objek per sumber
# ===========================================================================
async def _cek_ukuran_dan_keunikan(objek_list: list[dict]) -> list[dict]:
    if not objek_list:
        raise KategoriTidakValid("Tidak ada objek yang dikirim.")
    if len(objek_list) > 5000:
        raise KategoriTidakValid("Maksimal 5000 objek per permintaan.")
    bersih = [_normalisasi_objek(objek) for objek in objek_list]
    kunci = {(o["tipe"], o["tabel"].lower(), (o["kolom"] or "").lower())
             for o in bersih}
    if len(kunci) != len(bersih):
        raise KategoriTidakValid("Ada objek duplikat dalam permintaan.")
    return bersih


async def tetapkan_objek(pool, *, db_connection_id: int, kategori_id: int,
                         objek_list: list[dict], user_id: int | None = None,
                         ganti: bool = True) -> dict:
    """Petakan objek ke kategori (bulk). `ganti=True` mengganti kategori lama.

    Idempotent: objek yang sudah berada di kategori ini dilewati.
    """
    bersih = await _cek_ukuran_dan_keunikan(objek_list)
    await _ambil_kategori(pool, kategori_id)
    sumber = await pool.fetchval(
        "SELECT 1 FROM db_connections WHERE id = $1 AND is_active = TRUE",
        db_connection_id)
    if not sumber:
        raise KategoriTidakAda("Sumber database aktif tidak ditemukan.")

    masuk = 0
    ganti_jumlah = 0
    async with pool.acquire() as conn:
        async with conn.transaction():
            if ganti:
                for tipe, tabel, kolom in (
                        (o["tipe"], o["tabel"], o["kolom"]) for o in bersih):
                    hasil = await conn.execute(
                        "DELETE FROM kategori_objek WHERE db_connection_id = $1 "
                        "AND objek_tipe = $2 AND lower(objek_tabel) = lower($3) "
                        "AND coalesce(lower(objek_kolom), '') = coalesce(lower($4), '')",
                        db_connection_id, tipe, tabel, kolom)
                    if isinstance(hasil, str) and hasil.startswith("DELETE "):
                        try:
                            ganti_jumlah += int(hasil.split()[1])
                        except (IndexError, ValueError):
                            pass
            for tipe, tabel, kolom in (
                    (o["tipe"], o["tabel"], o["kolom"]) for o in bersih):
                hasil = await conn.execute(
                    "INSERT INTO kategori_objek "
                    "(kategori_id, db_connection_id, objek_tipe, objek_tabel, "
                    " objek_kolom, created_by) "
                    "VALUES ($1, $2, $3, $4, $5, $6) "
                    "ON CONFLICT (kategori_id, db_connection_id, objek_tipe, "
                    "             lower(objek_tabel), lower(coalesce(objek_kolom, ''))) "
                    "DO NOTHING",
                    kategori_id, db_connection_id, tipe, tabel, kolom, user_id)
                if isinstance(hasil, str) and hasil.startswith("INSERT "):
                    masuk += 1
    return {"diminta": len(bersih), "dipetakan": masuk, "diganti": ganti_jumlah}


async def hapus_pemetaan(pool, *, db_connection_id: int,
                         objek_list: list[dict]) -> int:
    """Lepas pemetaan objek (semua kategori) pada satu sumber."""
    bersih = await _cek_ukuran_dan_keunikan(objek_list)
    total = 0
    async with pool.acquire() as conn:
        async with conn.transaction():
            for o in bersih:
                hasil = await conn.execute(
                    "DELETE FROM kategori_objek WHERE db_connection_id = $1 "
                    "AND objek_tipe = $2 AND lower(objek_tabel) = lower($3) "
                    "AND coalesce(lower(objek_kolom), '') = coalesce(lower($4), '')",
                    db_connection_id, o["tipe"], o["tabel"], o["kolom"])
                if isinstance(hasil, str) and hasil.startswith("DELETE "):
                    try:
                        total += int(hasil.split()[1])
                    except (IndexError, ValueError):
                        pass
    return total


async def jumlah_objek_per_kategori(pool) -> dict:
    """Jumlah objek terpetakan per kategori (badge pohon admin)."""
    baris = await pool.fetch(
        "SELECT kategori_id, count(*) AS jumlah FROM kategori_objek "
        "GROUP BY kategori_id")
    return {row["kategori_id"]: int(row["jumlah"]) for row in baris}


async def katalog_tabel_sumber(pool, db_connection_id: int) -> dict[str, dict]:
    """{nama_lower: {nama, tipe, kolom}} dari snapshot skema tenant."""
    snapshot = await pool.fetchval(
        "SELECT schema_config_json FROM tenants WHERE db_connection_id = $1 "
        "AND is_active = TRUE ORDER BY updated_at DESC LIMIT 1", db_connection_id)
    hasil: dict[str, dict] = {}
    if not snapshot:
        return hasil
    data = snapshot if isinstance(snapshot, dict) else None
    if data is None:
        import json as _json
        if not isinstance(snapshot, (str, bytes, bytearray)):
            return hasil
        try:
            data = _json.loads(snapshot)
        except (TypeError, ValueError):
            return hasil
    if not isinstance(data, dict):
        return hasil
    for kunci, tipe in (("tables", "tabel"), ("views", "view")):
        bagian = data.get(kunci)
        if not isinstance(bagian, dict):
            continue
        for nama, info in bagian.items():
            kolom: list[str] = []
            for c in (((info or {}) if isinstance(info, dict) else {}).get("columns") or []):
                if isinstance(c, dict) and c.get("name"):
                    kolom.append(str(c["name"]))
            hasil[str(nama).lower()] = {"nama": str(nama), "tipe": tipe,
                                        "kolom": kolom}
    return hasil


async def skema_tabel_sumber(pool, db_connection_id: int) -> dict[str, list[str]]:
    """{nama objek: [kolom]} dari snapshot skema tenant (tables + views)."""
    katalog = await katalog_tabel_sumber(pool, db_connection_id)
    return {info["nama"]: info["kolom"] for info in katalog.values()}


async def ringkasan_sumber(pool, db_connection_id: int) -> dict:
    """Statistik pemetaan satu sumber: objek dipetakan vs belum.

    Katalog objek berisi: (a) katalog dari snapshot skema tenant
    (tables + views, bila ada) dan (b) objek yang sudah dipetakan —
    supaya objek di luar snapshot (mis. tabel baru) tetap terlihat.
    """
    baris = await pool.fetch(
        "SELECT objek_tipe, count(*) AS jumlah FROM kategori_objek "
        "WHERE db_connection_id = $1 GROUP BY objek_tipe", db_connection_id)
    jumlah = {row["objek_tipe"]: int(row["jumlah"]) for row in baris}
    snapshot = await pool.fetchval(
        "SELECT schema_config_json FROM tenants WHERE db_connection_id = $1 "
        "AND is_active = TRUE ORDER BY updated_at DESC LIMIT 1", db_connection_id)
    katalog: set[str] = set()
    if snapshot:
        import json as _json
        data = snapshot if isinstance(snapshot, dict) else None
        if data is None:
            if not isinstance(snapshot, (str, bytes, bytearray)):
                return {"katalog_tabel": 0, "dipetakan": jumlah, "tabel_dipetakan": 0,
                        "belum_dipetakan": 0, "belum_dipetakan_contoh": [],
                        "siap_aktivasi": False, "katalog_tersedia": False}
            try:
                data = _json.loads(snapshot)
            except (TypeError, ValueError):
                data = None
        if isinstance(data, dict):
            for kunci in ("tables", "views"):
                bagian = data.get(kunci)
                if isinstance(bagian, dict):
                    katalog.update(str(nama).lower() for nama in bagian.keys())
    dipetakan_tabel = await pool.fetch(
        "SELECT DISTINCT lower(objek_tabel) AS nama FROM kategori_objek "
        "WHERE db_connection_id = $1 AND objek_tipe IN ('tabel','view')",
        db_connection_id)
    dipetakan = {row["nama"] for row in dipetakan_tabel}
    katalog |= dipetakan
    belum = sorted(katalog - dipetakan)
    return {
        "katalog_tabel": len(katalog),
        "dipetakan": jumlah,
        "tabel_dipetakan": len(dipetakan),
        "belum_dipetakan": len(belum),
        "belum_dipetakan_contoh": belum[:50],
        "katalog_tersedia": bool(katalog),
        "siap_aktivasi": bool(katalog) and not belum,
    }


async def katalog_objek(pool, *, db_connection_id: int,
                        cari: str | None = None, hanya_belum: bool = False,
                        tipe: str | None = None,
                        limit: int = 200, offset: int = 0) -> dict:
    """Katalog objek sumber + status pemetaan (alat bantu admin sistem)."""
    katalog = await katalog_tabel_sumber(pool, db_connection_id)
    baris = await pool.fetch(
        "SELECT DISTINCT lower(ko.objek_tabel) AS nama, k.kode AS kategori_kode "
        "FROM kategori_objek ko JOIN kategori k ON k.id = ko.kategori_id "
        "WHERE ko.db_connection_id = $1 AND ko.objek_tipe IN ('tabel','view')",
        db_connection_id)
    peta: dict[str, list[str]] = {}
    for row in baris:
        peta.setdefault(row["nama"], []).append(row["kategori_kode"])
    pola = (cari or "").strip().lower()
    items = []
    for nama_lower, info in katalog.items():
        if pola and pola not in nama_lower:
            continue
        if tipe and info["tipe"] != tipe:
            continue
        kode = sorted(peta.get(nama_lower) or [])
        if hanya_belum and kode:
            continue
        items.append({"tabel": info["nama"], "tipe": info["tipe"],
                      "kategori_kode": kode, "jumlah_kolom": len(info["kolom"])})
    items.sort(key=lambda item: item["tabel"].lower())
    total = len(items)
    return {"items": items[offset:offset + max(1, min(limit, 1000))],
            "total": total,
            "terpetakan": sum(1 for i in items if i["kategori_kode"]),
            "belum": sum(1 for i in items if not i["kategori_kode"])}


async def cari_objek(pool, *, db_connection_id: int, cari: str | None = None,
                     kategori_id: int | None = None,
                     kategori_ids: list[int] | None = None,
                     tipe: str | None = None,
                     limit: int = 200, offset: int = 0) -> dict:
    """Telusuri objek terpetakan pada satu sumber (untuk alat bantu admin)."""
    kondisi = ["ko.db_connection_id = $1"]
    nilai: list = [db_connection_id]
    if cari:
        nilai.append(f"%{(cari or '').strip().lower()}%")
        kondisi.append(
            f"(lower(ko.objek_tabel) LIKE ${len(nilai)} "
            f"OR lower(coalesce(ko.objek_kolom, '')) LIKE ${len(nilai)})")
    if kategori_ids:
        nilai.append(sorted({int(k) for k in kategori_ids}))
        kondisi.append(f"ko.kategori_id = ANY(${len(nilai)}::int[])")
    elif kategori_id is not None:
        nilai.append(kategori_id)
        kondisi.append(f"ko.kategori_id = ${len(nilai)}")
    if tipe:
        if tipe not in _RENTANG:
            raise KategoriTidakValid(f"Tipe objek tidak dikenal: {tipe!r}.")
        nilai.append(tipe)
        kondisi.append(f"ko.objek_tipe = ${len(nilai)}")
    nilai.append(max(1, min(int(limit or 200), 1000)))
    batas = len(nilai)
    nilai.append(max(0, int(offset or 0)))
    baris = await pool.fetch(
        "SELECT ko.objek_tipe, ko.objek_tabel, ko.objek_kolom, "
        "       ko.kategori_id, k.kode AS kategori_kode, k.nama AS kategori_nama "
        "FROM kategori_objek ko JOIN kategori k ON k.id = ko.kategori_id "
        f"WHERE {' AND '.join(kondisi)} "
        "ORDER BY lower(ko.objek_tabel), lower(coalesce(ko.objek_kolom, '')) "
        f"LIMIT ${batas} OFFSET ${batas + 1}",
        *nilai)
    total = await pool.fetchval(
        "SELECT count(*) FROM kategori_objek ko "
        f"WHERE {' AND '.join(kondisi)}", *nilai[:-2])
    return {"items": [dict(row) for row in baris], "total": int(total or 0)}


# ===========================================================================
# Pemberian kategori ke role (role x perusahaan x cabang)
# ===========================================================================
async def muat_grant_role(pool, *, role: str, company_code: str) -> dict:
    """Kategori per cakupan: {'semua_cabang': {...}, 'per_cabang': {...}}.

    Tiap cakupan berisi {'izin': [id], 'tolak': [id]}. Baris cabang menimpa
    baris perusahaan untuk kategori yang sama (cabang boleh mencabut).
    """
    baris = await pool.fetch(
        "SELECT branch_code, kategori_id, efek FROM role_kategori "
        "WHERE role = $1 AND company_code = $2 "
        "ORDER BY branch_code, kategori_id", role, company_code)
    hasil = {"semua_cabang": {"izin": [], "tolak": []}, "per_cabang": {}}
    for row in baris:
        efek = "tolak" if row["efek"] == "tolak" else "izin"
        if row["branch_code"] is None:
            wadah = hasil["semua_cabang"]
        else:
            wadah = hasil["per_cabang"].setdefault(
                row["branch_code"], {"izin": [], "tolak": []})
        wadah[efek].append(row["kategori_id"])
    return hasil


def lapisan_kategori(kode: str | None) -> str:
    """Lapisan kategori: 'topik' (data bisnis) atau 'kolom' (kolom sensitif).

    Kolom sensitif bukan topik: memberikannya hanya membuka kolom pada tabel
    yang sudah diizinkan topiknya, jadi di UI dipisahkan dari pohon topik.
    """
    kode = (kode or "").strip().lower()
    return "kolom" if kode == "kol" or kode.startswith("kol/") else "topik"


async def simpan_grant_role(pool, *, role: str, company_code: str,
                            branch_code: str | None,
                            kategori_ids: list[int] | None = None,
                            izin_ids: list[int] | None = None,
                            tolak_ids: list[int] | None = None,
                            user_id: int | None = None) -> dict:
    """Ganti SELURUH pemberian kategori untuk (role, perusahaan, cabang).

    `branch_code=None` berarti berlaku untuk semua cabang perusahaan.
    `izin_ids` = kategori yang diberikan, `tolak_ids` = kategori yang dicabut
    untuk cabang itu (pencabutan hanya berlaku per cabang). Mengirim daftar
    kosong = mencabut semua (efek: role tidak dapat data saat sumber ber-mode
    kategori — fail-closed). `kategori_ids` dipertahankan untuk kompatibilitas
    dan diperlakukan sebagai izin.
    """
    izin = sorted({int(k) for k in (
        izin_ids if izin_ids is not None else (kategori_ids or []))})
    tolak = sorted({int(k) for k in (tolak_ids or [])})
    if tolak and branch_code is None:
        raise KategoriTidakValid(
            "Pencabutan kategori berlaku per cabang; pilih cabang lebih dulu.")
    bentrok = set(izin) & set(tolak)
    if bentrok:
        raise KategoriTidakValid(
            "Kategori tidak boleh diberikan dan dicabut sekaligus: "
            f"{sorted(bentrok)[:10]}.")
    role_aktif = await pool.fetchval(
        "SELECT 1 FROM role_registry WHERE role = $1 AND is_active = TRUE", role)
    if not role_aktif:
        raise KategoriTidakAda(f"Role '{role}' tidak terdaftar atau nonaktif.")
    perusahaan = await pool.fetchval(
        "SELECT 1 FROM companies WHERE code = $1 AND is_active = TRUE",
        company_code)
    if not perusahaan:
        raise KategoriTidakAda(f"Perusahaan '{company_code}' tidak aktif.")
    if branch_code is not None:
        cabang = await pool.fetchval(
            "SELECT 1 FROM branches WHERE code = $1 AND company_code = $2 "
            "AND is_active = TRUE", branch_code, company_code)
        if not cabang:
            raise KategoriTidakValid(
                f"Cabang '{branch_code}' bukan milik {company_code} atau nonaktif.")
    ids = sorted(set(izin) | set(tolak))
    if len(ids) > 500:
        raise KategoriTidakValid("Maksimal 500 kategori per role per lokasi.")
    if ids:
        baris = await pool.fetch(
            "SELECT id FROM kategori WHERE id = ANY($1::int[]) AND is_active = TRUE",
            ids)
        dikenal = {row["id"] for row in baris}
        hilang = [i for i in ids if i not in dikenal]
        if hilang:
            raise KategoriTidakValid(
                f"Kategori tidak ditemukan/nonaktif: {hilang[:10]}.")
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "DELETE FROM role_kategori WHERE role = $1 AND company_code = $2 "
                "AND branch_code IS NOT DISTINCT FROM $3",
                role, company_code, branch_code)
            for kategori_id, efek in [(k, "izin") for k in izin] + [
                    (k, "tolak") for k in tolak]:
                await conn.execute(
                    "INSERT INTO role_kategori "
                    "(role, company_code, branch_code, kategori_id, efek, created_by) "
                    "VALUES ($1, $2, $3, $4, $5, $6)",
                    role, company_code, branch_code, kategori_id, efek, user_id)
    peringatan: list[str] = []
    if izin:
        kode_izin = await pool.fetch(
            "SELECT kode FROM kategori WHERE id = ANY($1::int[])", izin)
        if kode_izin and all(lapisan_kategori(r["kode"]) == "kolom"
                             for r in kode_izin):
            peringatan.append(
                "Semua kategori yang diberikan adalah kolom sensitif. Itu tidak "
                "memberi akses tabel; pasangkan dengan kategori topik tabelnya.")
    return {"role": role, "company_code": company_code,
            "branch_code": branch_code, "izin_ids": izin,
            "tolak_ids": tolak, "kategori_ids": izin,
            "peringatan": peringatan}


async def role_untuk_perusahaan(pool, company_code: str) -> list[dict]:
    """Role yang boleh dikelola admin perusahaan: role platform + miliknya."""
    baris = await pool.fetch(
        "SELECT r.role, r.label, r.description, r.company_code, r.is_builtin, "
        "       r.requires_source_mapping "
        "FROM role_registry r "
        "WHERE r.is_active = TRUE AND (r.company_code IS NULL OR r.company_code = $1) "
        "ORDER BY r.company_code NULLS FIRST, r.label", company_code)
    return [dict(row) for row in baris]


async def buat_role_perusahaan(pool, *, role: str, label: str,
                               deskripsi: str = "", company_code: str,
                               user_id: int | None = None) -> dict:
    """Admin perusahaan membuat role lokal (kepemilikan = perusahaannya)."""
    role_bersih = normalisasi_kode(role).replace("/", "_")
    if role_bersih in {"admin", "user"} or len(role_bersih) < 2:
        raise KategoriTidakValid("Nama role tersebut dicadangkan/terlalu pendek.")
    label_bersih = _bersihkan_nama(label)
    perusahaan = await pool.fetchval(
        "SELECT 1 FROM companies WHERE code = $1 AND is_active = TRUE",
        company_code)
    if not perusahaan:
        raise KategoriTidakAda(f"Perusahaan '{company_code}' tidak aktif.")
    sudah = await pool.fetchval("SELECT 1 FROM role_registry WHERE role = $1",
                                role_bersih)
    if sudah:
        raise KategoriBentrok(f"Role '{role_bersih}' sudah terdaftar.")
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "INSERT INTO role_registry "
                "(role, label, description, is_builtin, requires_source_mapping, "
                " company_code) "
                "VALUES ($1, $2, $3, FALSE, TRUE, $4)",
                role_bersih, label_bersih, (deskripsi or "").strip(), company_code)
            await conn.execute(
                "INSERT INTO role_permissions "
                "(role, permission_mode, allowed_tables, denied_tables, "
                " denied_columns, allowed_branches_mode) "
                "VALUES ($1, 'unrestricted', '{}', '{}', '{}', 'own')",
                role_bersih)
    return {"role": role_bersih, "label": label_bersih,
            "company_code": company_code}


# ===========================================================================
# Mode per sumber + pratinjau aktivasi
# ===========================================================================
async def mode_sumber(pool, db_connection_id: int) -> str:
    """'kategori' bila sumber sudah diaktifkan; selain itu 'lama' (default)."""
    return await pool.fetchval(
        "SELECT mode FROM sumber_kategori_aktif WHERE db_connection_id = $1",
        db_connection_id) or "lama"


async def set_mode_sumber(pool, *, db_connection_id: int, mode: str,
                          user_id: int | None = None) -> dict:
    """Aktifkan/hentikan mode kategori untuk satu sumber.

    Aktivasi ('kategori') menuntut mapping tuntas: 0 objek belum dipetakan.
    """
    if mode not in {"lama", "kategori"}:
        raise KategoriTidakValid("Mode sumber harus 'lama' atau 'kategori'.")
    sumber = await pool.fetchval(
        "SELECT 1 FROM db_connections WHERE id = $1 AND is_active = TRUE",
        db_connection_id)
    if not sumber:
        raise KategoriTidakAda("Sumber database aktif tidak ditemukan.")
    if mode == "kategori":
        ringkas = await ringkasan_sumber(pool, db_connection_id)
        if not ringkas.get("katalog_tersedia"):
            raise KategoriBentrok(
                "Katalog skema sumber belum tersedia. Panen skema dulu agar "
                "mode kategori tidak mengunci seluruh akses tanpa dasar.")
        if ringkas["belum_dipetakan"] > 0:
            raise KategoriBentrok(
                f"Masih ada {ringkas['belum_dipetakan']} objek belum dipetakan. "
                "Lengkapi pemetaan sebelum mengaktifkan mode kategori.")
    if mode == "kategori":
        await pool.execute(
            "INSERT INTO sumber_kategori_aktif "
            "(db_connection_id, mode, activated_at, activated_by) "
            "VALUES ($1, 'kategori', CURRENT_TIMESTAMP, $2) "
            "ON CONFLICT (db_connection_id) DO UPDATE SET mode = 'kategori', "
            "activated_at = CURRENT_TIMESTAMP, activated_by = EXCLUDED.activated_by, "
            "updated_at = CURRENT_TIMESTAMP",
            db_connection_id, user_id)
    else:
        await pool.execute(
            "INSERT INTO sumber_kategori_aktif (db_connection_id, mode) "
            "VALUES ($1, 'lama') "
            "ON CONFLICT (db_connection_id) DO UPDATE SET mode = 'lama', "
            "updated_at = CURRENT_TIMESTAMP",
            db_connection_id)
    return {"db_connection_id": db_connection_id, "mode": mode}


# ===========================================================================
# Resolver izin efektif (dipakai jalur chat/ekspor saat sumber aktif)
# ===========================================================================
_SQL_OBJEK_EFEKTIF = (
    "SELECT ko.objek_tipe, ko.objek_tabel, ko.objek_kolom, "
    "       (ko.kategori_id = ANY($2::int[])) AS diizinkan "
    "FROM kategori_objek ko "
    "WHERE ko.db_connection_id = $1 "
    "  AND (ko.kategori_id = ANY($2::int[]) OR ko.objek_tipe = 'kolom')"
)


def _peta_anak(pohon: list[dict]) -> dict:
    anak: dict = {}
    for row in pohon:
        anak.setdefault(row.get("parent_id"), []).append(row["id"])
    return anak


def _subtree(akar, anak: dict) -> set[int]:
    """Diri sendiri + seluruh turunan."""
    hasil: set[int] = set()
    tumpuk = list(akar)
    while tumpuk:
        kini = tumpuk.pop()
        if kini in hasil:
            continue
        hasil.add(kini)
        tumpuk.extend(anak.get(kini, []))
    return hasil


async def perusahaan_dari_cabang(pool, branch_code: str | None) -> str | None:
    """Kode perusahaan pemilik cabang (None bila cabang tak dikenal)."""
    if not branch_code:
        return None
    return await pool.fetchval(
        "SELECT company_code FROM branches WHERE code = $1", branch_code)


async def izin_efektif_sumber(pool, *, role: str, db_connection_id: int | None,
                              branch_code: str | None,
                              izin_lama: dict | None,
                              nama_tabel_skema) -> dict | None:
    """Pilih izin efektif menurut mode sumber (migrasi bertahap).

    - Mode 'lama' / sumber tak dikenal: izin lama apa adanya.
    - Mode 'kategori': izin pohon kategori untuk (role, perusahaan, cabang)
      digabung dengan izin lama (deny lama menang). Tanpa pemberian
      kategori -> RolePermissionUnavailable (fail-closed, bukan akses penuh).
    """
    if not db_connection_id:
        return izin_lama
    if await mode_sumber(pool, db_connection_id) != "kategori":
        return izin_lama
    perusahaan = await perusahaan_dari_cabang(pool, branch_code)
    izin_kat = await ambil_izin_kategori(
        pool, role=role, db_connection_id=db_connection_id,
        company_code=perusahaan, branch_code=branch_code)
    if izin_kat is None:
        from app.services.role_guard import RolePermissionUnavailable
        raise RolePermissionUnavailable(role, "category_grant_missing")
    return gabung_izin_kategori(izin_kat, izin_lama, nama_tabel_skema)


async def _efek_per_kategori(pool, *, role: str, company_code: str,
                             branch_code: str | None) -> dict[int, str] | None:
    """Efek per kategori untuk satu cabang: baris cabang menimpa perusahaan."""
    baris = await pool.fetch(
        "SELECT branch_code, kategori_id, efek FROM role_kategori "
        "WHERE role = $1 AND company_code = $2 "
        "  AND (branch_code IS NULL OR branch_code = $3)",
        role, company_code, branch_code or "")
    if not baris:
        return None
    efek: dict[int, str] = {}
    khusus: dict[int, str] = {}
    for row in baris:
        wadah = efek if row["branch_code"] is None else khusus
        wadah[row["kategori_id"]] = "tolak" if row["efek"] == "tolak" else "izin"
    efek.update(khusus)
    return efek


async def ambil_izin_kategori(pool, *, role: str, db_connection_id: int,
                              company_code: str,
                              branch_code: str | None) -> dict | None:
    """Izin efektif sisi kategori untuk satu (role, sumber, perusahaan, cabang).

    Bentuk hasil = bentuk `role_guard.ambil_izin_role` agar dapat langsung
    dikomposisikan. `None` bila tidak ada satu pun baris pemberian kategori
    untuk kombinasi ini (pemanggil memutuskan fail-closed di jalur data).

    Pencabutan per cabang (migrasi 035): baris cabang menimpa baris
    perusahaan, lalu subtree kategori yang dicabut ditutup. Pencabutan selalu
    menang (fail-closed), termasuk atas izin yang lebih spesifik.
    """
    efek = await _efek_per_kategori(
        pool, role=role, company_code=company_code, branch_code=branch_code)
    if efek is None:
        return None
    pohon = await muat_pohon(pool, hanya_aktif=True)
    anak = _peta_anak(pohon)
    izin_ids = _subtree([k for k, v in efek.items() if v == "izin"], anak)
    tolak_ids = _subtree([k for k, v in efek.items() if v == "tolak"], anak)
    izin_ids -= tolak_ids
    baris = await pool.fetch(_SQL_OBJEK_EFEKTIF, db_connection_id,
                             sorted(izin_ids))
    allowed: set[str] = set()
    ditutup: set[str] = set()
    for row in baris:
        tipe = row["objek_tipe"]
        tabel = row["objek_tabel"]
        kolom = row["objek_kolom"]
        if tipe in ("tabel", "view"):
            if row["diizinkan"]:
                allowed.add(tabel)
        elif tipe == "kolom" and not row["diizinkan"]:
            ditutup.add(f"{tabel}.{kolom}")
    return {
        "permission_mode": "allow",
        "allowed_tables": sorted(allowed),
        "denied_tables": [],
        "denied_columns": sorted(ditutup),
        "allowed_branches_mode": "own",
        "kategori_izin": sorted(k for k, v in efek.items() if v == "izin"),
        "kategori_tolak": sorted(k for k, v in efek.items() if v == "tolak"),
    }


def gabung_izin_kategori(izin_kategori: dict, izin_lama: dict | None,
                         nama_tabel_skema) -> dict:
    """Gabung izin kategori dengan izin lama: DENY LAMA SELALU MENANG.

    - Tabel: allowlist kategori dikurangi tabel terlarang pola izin lama
      (mode deny); mode lain tidak mengurangi.
    - Kolom: kolom tertutup kategori + pola denied_columns lama.
    - allowed_branches_mode diambil dari izin lama bila ada (tidak diubah
      oleh kategori).
    """
    allowed = list(izin_kategori.get("allowed_tables") or [])
    denied_columns = list(izin_kategori.get("denied_columns") or [])
    mode_cabang = (izin_lama or {}).get("allowed_branches_mode") or "own"
    if izin_lama:
        pola_tabel = izin_lama.get("denied_tables") or []
        if izin_lama.get("permission_mode") == "deny" and pola_tabel:
            potong: set[str] = set()
            for entri in pola_tabel:
                if entri.endswith("_*") and entri.count("*") == 1:
                    awalan = entri[:-1]
                    potong.update(t for t in nama_tabel_skema
                                  if t.lower().startswith(awalan.lower()))
                else:
                    potong.add(entri)
            allowed = [t for t in allowed if t not in potong
                       and t.lower() not in {p.lower() for p in potong}]
        denied_columns += list(izin_lama.get("denied_columns") or [])
    hasil = {
        "permission_mode": "allow",
        "allowed_tables": allowed,
        "denied_tables": [],
        "denied_columns": sorted(set(denied_columns)),
        "allowed_branches_mode": mode_cabang,
    }
    # Jejak diagnostik: kategori yang memberi dan yang dicabut di cabang ini.
    for kunci in ("kategori_izin", "kategori_tolak"):
        if kunci in izin_kategori:
            hasil[kunci] = izin_kategori[kunci]
    return hasil


async def pratinjau_aktivasi(pool, *, db_connection_id: int,
                             skema_tabel: dict[str, list[str]],
                             branch_code: str | None = None) -> dict:
    """Bandingkan izin lama vs kategori untuk semua role (tanpa ubah apa pun).

    Dipakai admin sebelum mengaktifkan mode kategori pada satu sumber:
    menampilkan role yang aksesnya menyempit/meluas (nama tabel, dibatasi).

    Karena cabang boleh mencabut kategori, angka tingkat perusahaan tidak
    mewakili cabang. Bila `branch_code` diisi, hitungan memakai cabang itu;
    bila kosong, setiap role juga membawa `per_cabang` berisi cabang yang
    hasilnya berbeda dari tingkat perusahaan (pencabutan aktif).
    """
    from app.services.role_guard import ambil_izin_role, komposisikan_izin
    role_rows = await pool.fetch(
        "SELECT role FROM role_registry WHERE is_active = TRUE ORDER BY role")
    pengguna_rows = await pool.fetch(
        "SELECT DISTINCT ucr.role, ucr.user_id FROM user_company_roles ucr "
        "JOIN users u ON u.id = ucr.user_id AND u.is_active = TRUE")
    pengguna_per_role: dict[str, set[int]] = {}
    for row in pengguna_rows:
        pengguna_per_role.setdefault(row["role"], set()).add(row["user_id"])
    cabang_rows = await pool.fetch(
        "SELECT code, company_code, name FROM branches WHERE is_active = TRUE "
        "ORDER BY company_code, code")
    cabang_per_perusahaan: dict[str, list[dict]] = {}
    for row in cabang_rows:
        cabang_per_perusahaan.setdefault(row["company_code"], []).append(dict(row))
    batas_teks = 50
    skema_tabel_lower = {k.lower() for k in skema_tabel}
    items = []
    semua_pengguna: set[int] = set()
    for row in role_rows:
        role = row["role"]
        try:
            izin_lama = await ambil_izin_role(pool, role, db_connection_id)
        except Exception:
            izin_lama = None
        if izin_lama is None:
            lama_set: set[str] = set(skema_tabel.keys())
        else:
            try:
                diizinkan, _, _ = komposisikan_izin([], [], izin_lama, skema_tabel)
                lama_set = set(diizinkan)
            except Exception:
                lama_set = set()
        perusahaan_rows = await pool.fetch(
            "SELECT DISTINCT company_code FROM user_company_roles WHERE role = $1",
            role)
        perusahaan = [r["company_code"] for r in perusahaan_rows]
        if not perusahaan:
            perusahaan = [r["code"] for r in await pool.fetch(
                "SELECT code FROM companies WHERE is_active = TRUE")]

        async def _set_untuk(cabang: str | None) -> set[str]:
            kumpulan: set[str] = set()
            for kode in perusahaan:
                izin_new = await ambil_izin_kategori(
                    pool, role=role, db_connection_id=db_connection_id,
                    company_code=kode, branch_code=cabang)
                if izin_new is None:
                    continue
                kumpulan.update(izin_new["allowed_tables"])
            return kumpulan

        def _hitung(baru: set[str]) -> dict:
            aktual = {t for t in baru if t.lower() in skema_tabel_lower}
            ditutup = sorted(lama_set - aktual)
            dibuka = sorted(aktual - lama_set)
            return {"jumlah": len(aktual), "ditutup_total": len(ditutup),
                    "dibuka_total": len(dibuka), "ditutup": ditutup[:200],
                    "ditutup_lebih": max(0, len(ditutup) - 200),
                    "dibuka": dibuka[:batas_teks],
                    "dibuka_lebih": max(0, len(dibuka) - batas_teks)}

        ringkas_perusahaan = _hitung(await _set_untuk(None))
        if branch_code is not None:
            terpilih = _hitung(await _set_untuk(branch_code))
        else:
            terpilih = ringkas_perusahaan
        per_cabang = []
        if branch_code is None:
            for kode in perusahaan:
                for cabang in cabang_per_perusahaan.get(kode, [])[:20]:
                    hasil = _hitung(await _set_untuk(cabang["code"]))
                    if hasil["jumlah"] == ringkas_perusahaan["jumlah"]:
                        continue
                    per_cabang.append({
                        "branch_code": cabang["code"],
                        "branch_name": cabang["name"],
                        "kategori_jumlah": hasil["jumlah"],
                        "ditutup_total": hasil["ditutup_total"],
                        "dibuka_total": hasil["dibuka_total"],
                        "ditutup": hasil["ditutup"][:batas_teks],
                        "ditutup_lebih": max(0, hasil["ditutup_total"] - batas_teks),
                    })
        pengguna = pengguna_per_role.get(role, set())
        semua_pengguna |= pengguna
        item = {
            "role": role,
            "pengguna": len(pengguna),
            "lama_jumlah": len(lama_set),
            "kategori_jumlah": terpilih["jumlah"],
            "ditutup_total": terpilih["ditutup_total"],
            "baru_dibuka_total": terpilih["dibuka_total"],
            "baru_dibuka": terpilih["dibuka"],
            "baru_dibuka_lebih": terpilih["dibuka_lebih"],
            "ditutup": terpilih["ditutup"],
            "ditutup_lebih": terpilih["ditutup_lebih"],
            "perusahaan_jumlah": ringkas_perusahaan["jumlah"],
            "per_cabang": per_cabang[:30],
            "per_cabang_lebih": max(0, len(per_cabang) - 30),
        }
        items.append(item)
    menyempit = [i for i in items if i["lama_jumlah"] > i["kategori_jumlah"]]
    meluas = [i for i in items if i["lama_jumlah"] < i["kategori_jumlah"]]
    return {"items": items, "ringkas": {
        "role": len(items), "menyempit": len(menyempit), "meluas": len(meluas),
        "pengguna": len(semua_pengguna),
        "ditutup": sum(i["ditutup_total"] for i in items),
        "dibuka": sum(i["baru_dibuka_total"] for i in items),
        "objek_skema": len(skema_tabel),
        "cabang_terdampak": sum(len(i["per_cabang"]) for i in items),
        "branch_code": branch_code,
    }, "cabang": [dict(r) for r in cabang_rows[:200]]}


# Batas nama tabel yang dicantumkan per kategori di konteks AI. Sisanya tetap
# bisa ditemukan AI lewat tool KB dengan menyebut nama tabel.
_MAKS_TABEL_PER_KATEGORI_AI = 40
# Batas kolom per kategori kolom di konteks AI.
_MAKS_KOLOM_PER_KATEGORI_AI = 40


async def item_kategori_untuk_ai(pool, *, db_connection_id: int | None,
                                 tabel_efektif,
                                 kolom_efektif: dict | None = None) -> list[dict]:
    """Item konteks KB runtime: peta 'topik bisnis -> tabel/kolom' kategori.

    Nama tabel fisik (mis. untt_penjualan) tidak menjelaskan isinya. Kategori
    memberi AI petunjuk letak data per topik, dan kategori kolom memberi arti
    bisnis kolom (mis. "harga pokok" -> untt_pembelian.hpunit). Hanya objek
    yang ADA di skema efektif (sudah lolos izin role) yang dicantumkan, jadi
    daftar ini tidak bisa membocorkan tabel/kolom yang ditutup role.

    `kolom_efektif` = {nama_tabel_lower: set(kolom_lower)}; bila tidak diberi,
    hanya item tabel yang dibuat.

    Gagal apa pun -> daftar kosong (konteks AI jalan seperti sebelumnya).
    """
    if not db_connection_id:
        return []
    try:
        efektif = {str(n).lower(): str(n) for n in tabel_efektif}
        if not efektif:
            return []
        kolom_peta = {str(t).lower(): {str(c).lower() for c in (cols or ())}
                      for t, cols in (kolom_efektif or {}).items()}
        pohon = await muat_pohon(pool, hanya_aktif=True)
        induk = {r["id"]: r for r in pohon}
        rows = await pool.fetch(
            "SELECT kategori_id, objek_tipe, objek_tabel, objek_kolom "
            "FROM kategori_objek WHERE db_connection_id = $1", db_connection_id)
        per_kategori: dict[int, list[tuple[str, str]]] = {}
        kolom_kategori: dict[int, list[tuple[str, str]]] = {}
        for r in rows:
            kid = r["kategori_id"]
            if kid not in induk:
                continue
            tabel_lower = str(r["objek_tabel"]).lower()
            if r["objek_tipe"] == "kolom":
                if not r["objek_kolom"]:
                    continue
                fisik_tabel = efektif.get(tabel_lower)
                if fisik_tabel is None:
                    continue
                if str(r["objek_kolom"]).lower() not in kolom_peta.get(tabel_lower, set()):
                    continue
                kolom_kategori.setdefault(kid, []).append(
                    (fisik_tabel, str(r["objek_kolom"])))
                continue
            if r["objek_tipe"] not in ("tabel", "view"):
                continue
            fisik = efektif.get(tabel_lower)
            if fisik is None:
                continue
            per_kategori.setdefault(kid, []).append((r["objek_tipe"], fisik))
        hasil: list[dict] = []
        for kid, daftar in per_kategori.items():
            node = induk[kid]
            # Hanya nama node sendiri: nama induk ikut ke semua anak dan
            # membuat satu kata umum (mis. "servis") memilih semua anak.
            nama_jalur = node["nama"]
            unik = sorted(set(daftar), key=lambda x: (x[0] != "tabel", x[1].lower()))
            tampil = [n for _, n in unik[:_MAKS_TABEL_PER_KATEGORI_AI]]
            sisa = len(unik) - len(tampil)
            isi = (f"Topik data '{nama_jalur}' (kode {node['kode']}) berisi "
                   f"{len(unik)} tabel/view yang boleh dipakai pengguna ini: "
                   + ", ".join(tampil)
                   + (f", dan {sisa} lainnya" if sisa > 0 else "")
                   + ". Daftar ini hanya petunjuk letak data. Ambil kolom dan "
                   "relasi dari skema tabel lewat tool KB, jangan menebak kolom.")
            hasil.append({
                "id": f"kategori:{node['kode']}", "jenis": "glosarium",
                "judul": f"Topik data: {nama_jalur}", "isi": isi, "tabel": [],
                # Penanda: satu kata topik sudah cukup memilih item ini
                # (nama tabel fisik tidak memuat kata bisnis).
                "kategori_topik": True, "sumber": "katalog_kategori"})
        for kid, daftar in kolom_kategori.items():
            node = induk[kid]
            unik = sorted(set(daftar), key=lambda x: (x[0].lower(), x[1].lower()))
            tampil = [f"{t}.{k}" for t, k in unik[:_MAKS_KOLOM_PER_KATEGORI_AI]]
            sisa = len(unik) - len(tampil)
            isi = (f"Kolom bertopik '{node['nama']}' (kode {node['kode']}): "
                   + ", ".join(tampil)
                   + (f", dan {sisa} kolom lain" if sisa > 0 else "")
                   + ". Pakai kolom di atas bila pertanyaan menyebut topik ini, "
                   "tetapi tetap verifikasi tipe dan relasinya dari skema tabel "
                   "lewat tool KB.")
            hasil.append({
                "id": f"kategori_kolom:{node['kode']}", "jenis": "glosarium",
                "judul": f"Kolom bertopik: {node['nama']}", "isi": isi,
                # Sengaja tanpa acuan tabel: acuan akan menarik item ini ke
                # setiap pertanyaan yang menyebut salah satu tabel domain,
                # sehingga semua topik kolom ikut masuk konteks.
                "tabel": [], "kategori_topik": True,
                "sumber": "katalog_kategori"})
        hasil.sort(key=lambda i: i["id"])
        return hasil
    except Exception:
        return []
