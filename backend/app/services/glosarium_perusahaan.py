"""Glosarium tingkat perusahaan: definisi yang berlaku untuk semua cabangnya.

Tiga lapisan glosarium, dari yang paling umum: global (platform), perusahaan,
cabang. Lapisan yang lebih sempit menang bila istilahnya sama. Modul ini hanya
mengurus lapisan tengah; penggabungannya dilakukan `muat_kb_gabungan` supaya
satu tempat memutuskan urutan menang.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_SQL_MUAT = ("SELECT istilah, arti FROM glosarium_perusahaan "
             "WHERE company_code = $1 ORDER BY lower(istilah)")


async def muat_glosarium(pool, company_code: str | None) -> dict[str, str]:
    """Istilah -> arti untuk satu perusahaan; kosong bila tabel belum ada.

    Tabel yang belum dimigrasi tidak boleh menjatuhkan jalur chat: glosarium
    perusahaan hanya menambah konteks, bukan syarat izin akses.
    """
    if not company_code:
        return {}
    try:
        rows = await pool.fetch(_SQL_MUAT, company_code)
    except Exception as error:
        logger.warning("Glosarium perusahaan gagal dimuat (%s)", type(error).__name__)
        return {}
    return {r["istilah"]: r["arti"] for r in rows}


async def simpan_glosarium(pool, company_code: str, daftar: list[dict],
                           updated_by: int | None = None) -> int:
    """Ganti seluruh glosarium perusahaan dalam satu transaksi.

    Ganti-seluruh, bukan tambah-satuan: layar admin mengirim keadaan akhir, dan
    istilah yang dihapus di layar harus benar-benar hilang. Sebelum menulis,
    baris lama dikunci supaya dua admin yang menyimpan bersamaan tidak
    menghasilkan gabungan yang tidak pernah dilihat siapa pun.
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "SELECT 1 FROM glosarium_perusahaan WHERE company_code = $1 FOR UPDATE",
                company_code)
            await conn.execute(
                "DELETE FROM glosarium_perusahaan WHERE company_code = $1", company_code)
            for entri in daftar:
                await conn.execute(
                    """INSERT INTO glosarium_perusahaan
                           (company_code, istilah, arti, updated_by)
                       VALUES ($1, $2, $3, $4)""",
                    company_code, entri["istilah"], entri["arti"], updated_by)
    return len(daftar)
