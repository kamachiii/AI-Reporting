"""Konteks AI dari katalog kategori: topik tabel dan kolom untuk KB runtime."""

from __future__ import annotations


from app.services.kategori_pohon import (
    muat_pohon,
)


_MAKS_TABEL_PER_KATEGORI_AI = 40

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
