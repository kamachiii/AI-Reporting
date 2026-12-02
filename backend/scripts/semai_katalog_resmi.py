"""Semai dataset + metrik dari docs/METRIK-RESMI.md ke katalog data satu sumber (fase 4).

Hanya definisi yang di dokumen itu berstatus mengikat: penjualan unit, faktur servis, work order, sisa
piutang. Pembelian (menunggu pemilik data) dan laba unit (default sementara) sengaja tidak disemai.

Metrik dibuat berstatus **draf**. `--sahkan` mengesahkannya; itu keputusan admin sistem, jangan dipakai
tanpa persetujuan. Idempotent: dataset/metrik yang kodenya sudah ada dilewati, tidak ditimpa.

Contoh:
  python scripts/semai_katalog_resmi.py --sumber 17 --cek       # validasi saja, tanpa menulis
  python scripts/semai_katalog_resmi.py --sumber 17             # buat sebagai draf
  python scripts/semai_katalog_resmi.py --sumber 17 --sahkan    # buat + sahkan
  python scripts/semai_katalog_resmi.py --sumber 17 --hapus     # hapus hasil semai ini (dan riwayatnya)
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TANPA_BATAL = {"kolom": "batal", "operator": "bukan_benar"}
TANPA_RETUR = {"kolom": "retur", "operator": "bukan_benar"}

DATASET = [
    {"kode": "penjualan_unit_valid", "nama": "Penjualan unit valid", "grain": "satu unit terjual",
     "deskripsi": "Penjualan unit tanpa batal dan retur (METRIK-RESMI: Penjualan unit).",
     "sumber_sql_from": "untt_penjualan", "filter_wajib": [TANPA_BATAL, TANPA_RETUR],
     "kolom_tanggal": "tanggal", "dimensi": [],
     "metrik": [
         {"kode": "omzet_penjualan", "nama": "Omzet penjualan", "ekspresi": "SUM(hjakhir)", "aditif": True,
          "satuan": "rupiah", "sinonim": ["omzet", "nilai penjualan", "penjualan rupiah"],
          "deskripsi": "Harga jual akhir. Bukan hjunit (bruto) atau hjdpp (dasar pajak)."},
         {"kode": "jumlah_unit_terjual", "nama": "Jumlah unit terjual", "ekspresi": "COUNT(nomor)",
          "aditif": True, "satuan": "unit", "sinonim": ["unit terjual", "jumlah penjualan unit"]},
         {"kode": "diskon_penjualan", "nama": "Diskon penjualan", "ekspresi": "SUM(diskon)", "aditif": True,
          "satuan": "rupiah", "sinonim": ["diskon"]},
     ]},
    {"kode": "faktur_servis_valid", "nama": "Faktur servis valid", "grain": "satu faktur servis",
     "deskripsi": "Faktur servis tanpa batal. Nilai tertagih, bukan estimasi WO (METRIK-RESMI: Servis).",
     "sumber_sql_from": "srvt_faktur", "filter_wajib": [TANPA_BATAL], "kolom_tanggal": "tanggal",
     "dimensi": [],
     "metrik": [
         {"kode": "nilai_faktur_servis", "nama": "Nilai faktur servis", "ekspresi": "SUM(grandtotal)",
          "aditif": True, "satuan": "rupiah", "sinonim": ["nilai servis", "pendapatan servis"]},
         {"kode": "jumlah_faktur_servis", "nama": "Jumlah faktur servis", "ekspresi": "COUNT(nomor)",
          "aditif": True, "satuan": "dokumen", "sinonim": ["faktur servis"]},
     ]},
    {"kode": "work_order_valid", "nama": "Work order valid", "grain": "satu work order",
     "deskripsi": "Work order servis tanpa batal. WO dan faktur adalah dokumen berbeda.",
     "sumber_sql_from": "srvt_wo", "filter_wajib": [TANPA_BATAL], "kolom_tanggal": "tanggal", "dimensi": [],
     "metrik": [
         {"kode": "jumlah_wo", "nama": "Jumlah work order", "ekspresi": "COUNT(nomor)", "aditif": True,
          "satuan": "dokumen", "sinonim": ["wo", "work order"]},
         {"kode": "jumlah_wo_close", "nama": "WO sudah close",
          "ekspresi": "COUNT(CASE WHEN tglclosewo IS NOT NULL THEN nomor END)", "aditif": True,
          "satuan": "dokumen", "sinonim": ["wo close", "wo selesai"]},
         {"kode": "pelanggan_servis", "nama": "Pelanggan servis", "ekspresi": "COUNT(DISTINCT nomor_customer)",
          "aditif": False, "satuan": "lainnya", "sinonim": ["jumlah pelanggan servis"],
          "deskripsi": "Pelanggan unik; tidak boleh dijumlahkan antar periode."},
     ]},
    {"kode": "piutang_terbuka", "nama": "Piutang terbuka", "grain": "satu piutang yang belum lunas",
     "deskripsi": "Piutang tanpa batal dan belum lunas (tgllunas kosong). Jangan kurangi dengan nilaimemo.",
     "sumber_sql_from": "untt_piutang", "filter_wajib": [TANPA_BATAL,
                                                         {"kolom": "tgllunas", "operator": "is_null"}],
     "kolom_tanggal": None, "dimensi": [],
     "metrik": [
         {"kode": "sisa_piutang", "nama": "Sisa piutang",
          "ekspresi": "SUM(nilaipiutang - COALESCE(nilaipenerimaan, 0))", "aditif": True, "satuan": "rupiah",
          "sinonim": ["piutang", "outstanding piutang"]},
     ]},
]


async def utama(args) -> int:
    import asyncpg
    from app.core.config import settings as s
    from app.services import katalog_data as svc
    from app.services import katalog_definisi as kd

    pool = await asyncpg.create_pool(host=s.core_db_host, port=s.core_db_port, user=s.core_db_user,
                                     password=s.core_db_password, database=s.core_db_name, min_size=1, max_size=2)
    try:
        if args.hapus:
            for d in DATASET:
                did = await pool.fetchval("SELECT id FROM dataset WHERE db_connection_id=$1 AND kode=$2",
                                          args.sumber, d["kode"])
                if did is None:
                    continue
                mids = [r["id"] for r in await pool.fetch("SELECT id FROM metrik WHERE dataset_id=$1", did)]
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute("DELETE FROM metrik WHERE dataset_id=$1", did)
                    await conn.execute("DELETE FROM katalog_versi WHERE entitas='metrik' AND entitas_id=ANY($1::int[])",
                                       mids)
                    await conn.execute("DELETE FROM dataset WHERE id=$1", did)
                    await conn.execute("DELETE FROM katalog_versi WHERE entitas='dataset' AND entitas_id=$1", did)
                print(f"dihapus {d['kode']} ({len(mids)} metrik)")
            return 0

        katalog, dialect = await svc.konteks_sumber(pool, args.sumber)
        galat = 0
        for d in DATASET:
            data = {k: v for k, v in d.items() if k != "metrik"}
            try:
                definisi = kd.periksa_dataset(data, katalog, dialect)
                for m in d["metrik"]:
                    kd.periksa_metrik(m, definisi["_kolom"], dialect)
            except kd.DefinisiTidakValid as e:
                galat += 1
                print(f"TIDAK VALID {d['kode']}: {e}")
                continue
            print(f"valid {d['kode']}: {len(d['metrik'])} metrik")
            if args.cek:
                continue
            did = await pool.fetchval("SELECT id FROM dataset WHERE db_connection_id=$1 AND kode=$2",
                                      args.sumber, d["kode"])
            if did is None:
                did = (await svc.buat_dataset(pool, args.sumber, data, None))["id"]
                print(f"  dataset dibuat id={did}")
            for m in d["metrik"]:
                mid = await pool.fetchval("SELECT id FROM metrik WHERE dataset_id=$1 AND kode=$2", did, m["kode"])
                if mid is None:
                    mid = (await svc.buat_metrik(pool, did, m, None))["id"]
                    print(f"  metrik {m['kode']} dibuat (draf)")
                if args.sahkan:
                    status = await pool.fetchval("SELECT status FROM metrik WHERE id=$1", mid)
                    if status != "disahkan":
                        await svc.sahkan_metrik(pool, mid, None)
                        print(f"  metrik {m['kode']} disahkan")
        return 1 if galat else 0
    finally:
        await pool.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sumber", type=int, required=True, help="db_connections.id")
    p.add_argument("--cek", action="store_true", help="validasi saja")
    p.add_argument("--sahkan", action="store_true", help="sahkan metrik (keputusan admin)")
    p.add_argument("--hapus", action="store_true", help="hapus dataset hasil semai ini")
    sys.exit(asyncio.run(utama(p.parse_args())))
