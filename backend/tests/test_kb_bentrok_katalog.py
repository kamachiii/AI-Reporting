"""Peringatan KB yang mendefinisikan ulang metrik katalog disahkan (satu rumah per definisi angka)."""
import asyncio
import inspect

import pytest

from app.services import kb_bentrok_katalog as kbk

pytestmark = pytest.mark.contract

METRIK = [{"nama": "Kunjungan servis", "sinonim": '["unit entry", "unit masuk bengkel"]', "dataset": "work_order_valid"},
          {"nama": "Omzet penjualan", "sinonim": ["omzet"], "dataset": "penjualan_unit_valid"}]


def test_glosarium_dan_item_maps_to_yang_sama_dengan_metrik_diperingatkan_sekali():
    kb = {"glossary": [{"istilah": "Unit  Entry", "arti": "COUNT(srvt_wo.nomor)"},
                       {"istilah": "nopol", "arti": "nomor polisi"}],
          "knowledge_items": [{"kind": "text", "content": "omzet maps to SUM(hjakhir)"},
                              {"kind": "text", "content": "unit entry maps to COUNT(nomor)"},
                              {"kind": "example", "content": "omzet maps to x"},
                              {"kind": "text", "content": "Table srvt_wo columns: nomor"}]}
    pesan = kbk.cari_bentrok(kb, METRIK)
    assert len(pesan) == 2
    assert pesan[0].startswith("Istilah 'Unit  Entry' sama dengan metrik katalog 'Kunjungan servis' (work_order_valid)")
    assert "'Omzet penjualan' (penjualan_unit_valid)" in pesan[1]


def test_tanpa_metrik_atau_tanpa_istilah_tidak_ada_peringatan():
    assert kbk.cari_bentrok({"glossary": [{"istilah": "unit entry", "arti": "x"}]}, []) == []
    assert kbk.cari_bentrok({}, METRIK) == []
    assert kbk.istilah_kb({"glossary": [{"istilah": "  "}, "rusak"], "knowledge_items": [None]}) == []


def test_kunci_judul_sama_dengan_saringan_runtime():
    from app.services import katalog_runtime as kr
    assert kbk.kunci_judul(" Unit   ENTRY ") == "unit entry"
    assert kr.kunci_judul is kbk.kunci_judul


class _Pool:
    def __init__(self, baris):
        self.baris, self.args = baris, None

    async def fetch(self, sql, *args):
        self.args = (sql, args)
        return self.baris


def test_metrik_dibaca_dari_sumber_cabang_dan_hanya_yang_disahkan():
    pool = _Pool(METRIK)
    pesan = asyncio.run(kbk.bentrok_kb_tenant(pool, "TST_01", {"glossary": [{"istilah": "omzet", "arti": "x"}]}))
    assert len(pesan) == 1
    sql, args = pool.args
    assert "m.status = 'disahkan'" in sql and "d.db_connection_id = t.db_connection_id" in sql and args == ("TST_01",)


def test_router_kb_mengembalikan_peringatan_saat_simpan_dan_validasi():
    from app.routers.admin import knowledge_base as r
    assert '"peringatan": await bentrok_kb_tenant(pool, branch_code, clean)' in inspect.getsource(r.put_knowledge_base)
    assert '"peringatan": peringatan' in inspect.getsource(r.validate_knowledge_base)


def test_kb_tanpa_istilah_tidak_membaca_core_db():
    pool = _Pool(METRIK)
    assert asyncio.run(kbk.bentrok_kb_tenant(pool, "TST_01", {"knowledge_items": [{"kind": "example"}]})) == []
    assert pool.args is None
