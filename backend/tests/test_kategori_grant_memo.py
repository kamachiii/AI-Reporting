"""Pratinjau aktivasi membaca pohon kategori dan objek efektif sekali per himpunan, bukan per kombinasi."""
from __future__ import annotations

import pytest

from app.services import kategori_grant as kg

POHON = [
    {"id": 1, "kode": "finance", "nama": "Keuangan", "deskripsi": "", "parent_id": None, "urutan": 0,
     "is_active": True},
    {"id": 2, "kode": "unit", "nama": "Unit", "deskripsi": "", "parent_id": None, "urutan": 0,
     "is_active": True},
]
OBJEK = [
    {"objek_tipe": "tabel", "objek_tabel": "Jurnal", "objek_kolom": None, "diizinkan": True},
    {"objek_tipe": "kolom", "objek_tabel": "Jurnal", "objek_kolom": "Rahasia", "diizinkan": False},
]


class PoolHitung:
    def __init__(self, efek):
        self.efek = efek
        self.panggilan = {"pohon": 0, "objek": 0, "efek": 0}

    async def fetch(self, sql, *args):
        if "FROM role_kategori" in sql:
            self.panggilan["efek"] += 1
            return self.efek
        if "FROM kategori_objek" in sql:
            self.panggilan["objek"] += 1
            return OBJEK
        if "FROM kategori" in sql:
            self.panggilan["pohon"] += 1
            return POHON
        return []


async def _semua(pool, memo):
    hasil = []
    for role in ("a", "b", "c"):
        for cabang in (None, "X1", "X2"):
            hasil.append(await kg.ambil_izin_kategori(
                pool, role=role, db_connection_id=9, company_code="C1", branch_code=cabang, memo=memo))
    return hasil


@pytest.mark.anyio
async def test_memo_menghasilkan_izin_yang_sama_dengan_query_lebih_sedikit():
    efek = [{"branch_code": None, "kategori_id": 1, "efek": "izin"}]
    tanpa, dengan = PoolHitung(efek), PoolHitung(efek)
    assert await _semua(tanpa, None) == await _semua(dengan, {})
    assert tanpa.panggilan == {"pohon": 9, "objek": 9, "efek": 9}
    assert dengan.panggilan == {"pohon": 1, "objek": 1, "efek": 9}


@pytest.mark.anyio
async def test_memo_memisahkan_himpunan_kategori_yang_berbeda():
    """Cabang yang mencabut kategori punya himpunan objek sendiri; memo tidak boleh menyamakannya."""
    efek = [{"branch_code": None, "kategori_id": 1, "efek": "izin"},
            {"branch_code": None, "kategori_id": 2, "efek": "izin"}]
    pool = PoolHitung(efek)
    memo: dict = {}
    await kg.ambil_izin_kategori(pool, role="a", db_connection_id=9, company_code="C1", branch_code=None, memo=memo)
    pool.efek = [{"branch_code": None, "kategori_id": 1, "efek": "izin"}]
    await kg.ambil_izin_kategori(pool, role="a", db_connection_id=9, company_code="C1", branch_code="X1", memo=memo)
    assert pool.panggilan["objek"] == 2
