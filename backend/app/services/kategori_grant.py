"""Pemberian kategori ke role: simpan/muat grant, resolusi izin efektif
(termasuk pencabutan per cabang), dan pratinjau aktivasi."""

from __future__ import annotations

import logging

from app.services.kategori_pohon import (
    KategoriBentrok,
    KategoriTidakAda,
    KategoriTidakValid,
    _bersihkan_nama,
        mode_sumber,
    muat_pohon,
    normalisasi_kode,
)


logger = logging.getLogger(__name__)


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
    return {"role": role, "company_code": company_code,
                "branch_code": branch_code, "izin_ids": izin,
                "tolak_ids": tolak, "kategori_ids": izin,
                # Dulu berisi peringatan "semua yang diberikan adalah kolom
                # sensitif". Sejak kolom ikut kategori tabelnya, keadaan itu tidak
                # bisa terjadi lagi; kuncinya dipertahankan agar bentuk balasan
                # tidak berubah.
                "peringatan": []}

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
    # Role dasar yang sejak awal tidak dibatasi (admin, user) tetap tanpa batas
    # tabel di mode kategori. Tanpa ini, mengaktifkan mode kategori mengunci
    # mereka dari sumber yang tidak punya baris role_kategori sama sekali.
    if izin_lama is None and role in ("admin", "user"):
        return None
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
                              branch_code: str | None,
                              memo: dict | None = None) -> dict | None:
    """Izin efektif sisi kategori untuk satu (role, sumber, perusahaan, cabang).

    `memo` (opsional) dipakai pemanggil yang menghitung banyak kombinasi dalam satu permintaan baca-saja
    (pratinjau aktivasi): pohon kategori dan daftar objek per himpunan kategori dibaca sekali. Tanpa `memo`
    perilakunya sama seperti dulu (jalur chat tidak memakainya).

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
    if memo is not None and "pohon" in memo:
        pohon = memo["pohon"]
    else:
        pohon = await muat_pohon(pool, hanya_aktif=True)
        if memo is not None:
            memo["pohon"] = pohon
    anak = _peta_anak(pohon)
    izin_ids = _subtree([k for k, v in efek.items() if v == "izin"], anak)
    tolak_ids = _subtree([k for k, v in efek.items() if v == "tolak"], anak)
    izin_ids -= tolak_ids
    kunci_objek = (db_connection_id, tuple(sorted(izin_ids)))
    if memo is not None and kunci_objek in memo.setdefault("objek", {}):
        baris = memo["objek"][kunci_objek]
    else:
        baris = await pool.fetch(_SQL_OBJEK_EFEKTIF, db_connection_id,
                                 sorted(izin_ids))
        if memo is not None:
            memo["objek"][kunci_objek] = baris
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
    memo: dict = {}
    skema_tabel_lower = {k.lower() for k in skema_tabel}
    items = []
    semua_pengguna: set[int] = set()
    for row in role_rows:
        role = row["role"]
        lama_tidak_terbaca = False
        try:
            izin_lama = await ambil_izin_role(pool, role, db_connection_id)
        except Exception as error:
            # Review 3.4: izin lama yang gagal dibaca tidak boleh tampil sebagai "semua tabel".
            logger.warning("pratinjau aktivasi: izin lama role %s tidak terbaca (%s)", role, type(error).__name__)
            izin_lama = None
            lama_tidak_terbaca = True
        if lama_tidak_terbaca:
            lama_set: set[str] = set()
        elif izin_lama is None:
            lama_set = set(skema_tabel.keys())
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
                    company_code=kode, branch_code=cabang, memo=memo)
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
            "lama_tidak_terbaca": lama_tidak_terbaca,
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


# Dipindah dari router admin/kategori (review 4.3).
async def daftar_sumber_aktif(pool) -> list:
    """Sumber data aktif dengan mode izinnya (tanpa kredensial)."""
    return await pool.fetch(
        "SELECT dc.id, dc.name, dc.db_engine, dc.db_name, "
        "       coalesce(s.mode, 'lama') AS mode, s.activated_at "
        "FROM db_connections dc "
        "LEFT JOIN sumber_kategori_aktif s ON s.db_connection_id = dc.id "
        "WHERE dc.is_active = TRUE ORDER BY dc.id")


async def cabang_aktif_ada(pool, branch_code: str) -> bool:
    return bool(await pool.fetchval(
        "SELECT 1 FROM branches WHERE code = $1 AND is_active = TRUE",
        branch_code))
