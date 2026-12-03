"""Izin kategori: antarmuka stabil untuk router, engine, dan tes.

Implementasi dipecah menjadi tiga modul:
- `kategori_pohon`: kategori, pemetaan objek, ringkasan sumber, mode sumber.
- `kategori_grant`: pemberian kategori ke role dan resolusi izin efektif.
- `kategori_ai`: topik katalog sebagai konteks KB runtime.
Modul ini menyatukan nama-nama itu supaya pemanggil lama tidak berubah.
"""

from __future__ import annotations

from app.services.kategori_pohon import (  # noqa: F401
    KategoriBentrok,
    KategoriTidakAda,
    KategoriTidakValid,
    buat_kategori,
    cari_objek,
    hapus_kategori,
    hapus_pemetaan,
    jalur_kode,
    jumlah_objek_per_kategori,
    katalog_objek,
        katalog_tabel_sumber,
        logger,
    mode_sumber,
    muat_pohon,
    normalisasi_kode,
    ringkasan_sumber,
    set_mode_sumber,
    skema_tabel_sumber,
    susun_pohon,
    tetapkan_objek,
    ubah_kategori,
    usulkan_kode,
)
from app.services.kategori_grant import (  # noqa: F401
    ambil_izin_kategori,
    buat_role_perusahaan,
    cabang_aktif_ada,
    daftar_sumber_aktif,
    gabung_izin_kategori,
    izin_efektif_sumber,
    muat_grant_role,
    perusahaan_dari_cabang,
    pratinjau_aktivasi,
    role_untuk_perusahaan,
    simpan_grant_role,
)
from app.services.kategori_ai import (  # noqa: F401
    item_kategori_untuk_ai,
)

__all__ = [
    "KategoriBentrok",
    "KategoriTidakAda",
    "KategoriTidakValid",
    "ambil_izin_kategori",
    "buat_kategori",
    "buat_role_perusahaan",
    "cari_objek",
    "gabung_izin_kategori",
    "hapus_kategori",
    "hapus_pemetaan",
    "item_kategori_untuk_ai",
    "izin_efektif_sumber",
    "jalur_kode",
    "jumlah_objek_per_kategori",
    "katalog_objek",
        "katalog_tabel_sumber",
        "logger",
    "mode_sumber",
    "muat_grant_role",
    "muat_pohon",
    "normalisasi_kode",
    "perusahaan_dari_cabang",
    "pratinjau_aktivasi",
    "ringkasan_sumber",
    "role_untuk_perusahaan",
    "set_mode_sumber",
    "simpan_grant_role",
    "skema_tabel_sumber",
    "susun_pohon",
    "tetapkan_objek",
    "ubah_kategori",
    "usulkan_kode",
]
