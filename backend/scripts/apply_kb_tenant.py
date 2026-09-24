"""Bootstrap & sinkronisasi KB tenant dari snapshot terkontrol (FAIL-CLOSED).

KB tenant (`tenants.knowledge_base`: `tabel_diizinkan`, `catatan_kolom`,
`glossary`, relasi) adalah DATA PRODUKSI yang dikelola lewat admin panel
(`PUT /admin/tenants/{branch}/knowledge-base`, tervalidasi + teraudit) dan alur
promosi KB. `seed_kb_3s.py` TIDAK menyentuh KB tenant sama sekali.

Skrip ini satu-satunya jalur non-panel, khusus untuk BOOTSTRAP tenant baru atau
menyamakan KB dengan snapshot yang disengaja. Aturan fail-closed:

| Kondisi KB live                        | Tindakan                        |
|----------------------------------------|---------------------------------|
| baris tenant tidak ada                 | tidak ada aksi (exit 2)         |
| KB kosong / NULL (tenant baru)         | tulis snapshot (bootstrap)      |
| KB identik dengan snapshot             | tulis ulang (idempoten)         |
| KB BERISI tetapi BEDA dari snapshot    | SKIP + log ERROR (exit 1)       |

Baris terakhir itu intinya: begitu admin mengedit KB, edit itu TIDAK PERNAH
dihapus oleh skrip ini. Untuk menyerap edit tersebut, re-snapshot dulu
(read-only) lalu tempel hasilnya ke SNAPSHOT per cabang di file ini:
    python scripts/apply_kb_tenant.py --branch TST_01 --dump

Pemakaian (dari folder `backend/`):
    python scripts/apply_kb_tenant.py --branch TST_01             # dry-run (default)
    python scripts/apply_kb_tenant.py --branch TST_01 --confirm   # tulis bila aman
    python scripts/apply_kb_tenant.py --branch TST_01 --dump      # cetak snapshot dari KB live

Exit code: 0 = ditulis / dry-run, 1 = dilewati karena konflik, 2 = tenant atau
snapshot tidak ada.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import pprint
import sys
from pathlib import Path
from typing import Any

import asyncpg

# Skrip ini ada di backend/scripts/, sedangkan package `app` ada di backend/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.services.knowledge_base import parse_stored_kb  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Status hasil (dipakai juga oleh test).
STATUS_DITULIS = "ditulis"
STATUS_DRY_RUN = "dry-run"
STATUS_DILEWATI = "dilewati-konflik"
STATUS_TENANT_TIDAK_ADA = "tenant-tidak-ada"
STATUS_TANPA_SNAPSHOT = "tanpa-snapshot"
STATUS_DUMP = "dump"

# >>> SNAPSHOT (auto-generated, jangan edit manual tanpa alasan)
# Sumber: tenants.knowledge_base cabang TST_01 pada core DB (19 tabel allowlist, 50 catatan kolom). Re-snapshot: `--dump`.
SNAPSHOT_TST_01: dict[str, Any] = {
    "tabel_diizinkan": [
        'untt_penjualan',
        'untt_pembelian',
        'untt_pesanankendaraan',
        'untt_datakendaraan',
        'untm_tipe',
        'glbm_customer',
        'untm_model',
        'srvt_wo',
        'srvt_wodetail',
        'srvt_stockparts',
        'glbm_cabang',
        'vw_untt_penjualan',
        'srvt_faktur',
        'srv_vw_daftarumurpiutang',
        'srv_vw_daftarumurhutang',
        'srvt_stockbahan',
        'srvm_parts',
        'glbm_bank',
        'untt_pesananaccessories',
    ],
    "tabel_dilarang": [],
    "kolom_dikecualikan": [],
    "catatan_kolom": {
        "glbm_cabang.kode": 'Kode cabang dealer',
        "glbm_cabang.nama": 'Nama cabang dealer',
        "glbm_customer.kota": 'Kota domisili customer',
        "glbm_customer.nama": 'Nama lengkap customer / perusahaan',
        "glbm_customer.nomor": 'Nomor ID customer unik',
        "srvt_stockparts.cogs": 'Harga pokok penjualan (HPP) / cost of goods sold per unit sparepart',
        "srvt_stockparts.keluar": 'Jumlah pengeluaran/terjual suku cadang dari gudang',
        "srvt_stockparts.kode_parts": 'Kode unik suku cadang di gudang bengkel',
        "srvt_stockparts.masuk": 'Jumlah penerimaan/masuk suku cadang ke gudang',
        "srvt_stockparts.stockawal": 'Jumlah stok awal suku cadang periode berjalan',
        "srvt_wo.batal": 'boolean, filter work order bengkel yang valid: batal = false',
        "srvt_wo.nomor": 'Nomor Work Order (PKB) servis bengkel',
        "srvt_wo.nomor_customer": 'Nomor referensi customer yang servis kendaraan (FK ke glbm_customer.nomor)',
        "srvt_wo.nopolisi": 'Nomor polisi kendaraan yang diservis',
        "srvt_wo.norangka": 'Nomor rangka kendaraan yang diservis (FK ke untt_datakendaraan.norangka)',
        "srvt_wo.tanggal": 'timestamp tanggal masuk kendaraan / buka WO servis',
        "srvt_wo.totalestimasibiaya": 'Nilai total estimasi biaya servis / faktur WO bengkel',
        "srvt_wodetail.bahan": 'Nilai moneter pemakaian bahan (oli, cat, grease) di bengkel',
        "srvt_wodetail.jasa": 'Nilai moneter ongkos jasa servis bengkel (SUM(jasa) WHERE jasa > 0)',
        "srvt_wodetail.nama_tasklist": 'Nama pekerjaan perbaikan, keluhan, atau nama suku cadang yang dipasang',
        "srvt_wodetail.nomor_wo": 'Nomor WO referensi ke srvt_wo.nomor',
        "srvt_wodetail.part": 'Nilai moneter pemakaian suku cadang bengkel (SUM(part) WHERE part > 0)',
        "untm_model.kode": 'kode model kendaraan',
        "untm_model.nama": 'nama model kendaraan (misal: BR-V, HR-V, CR-V, BRIO)',
        "untm_tipe.aktif": 'boolean, tipe aktif jika aktif = true',
        "untm_tipe.kode": 'kode tipe kendaraan (misal: 3K6A)',
        "untm_tipe.nama": 'nama lengkap tipe kendaraan (misal: WR-V 1.5 E MT)',
        "untt_datakendaraan.kode_tipe": 'Kode tipe kendaraan (FK ke untm_tipe.kode)',
        "untt_datakendaraan.norangka": 'Nomor rangka kendaraan / VIN',
        "untt_datakendaraan.thnpembuatan": "Tahun perakitan/pembuatan unit kendaraan (tipe varchar string tahun seperti '2025'/'2026', BUKAN tanggal transaksi)",
        "untt_pembelian.hpdpp": 'Harga beli kendaraan sebelum pajak / DPP (Dasar Pengenaan Pajak)',
        "untt_pembelian.hpppn": 'Nilai PPN pembelian unit kendaraan',
        "untt_pembelian.hpunit": 'Harga total pembelian unit kendaraan (total harga beli setelah DPP + PPN)',
        "untt_pembelian.nomor": 'Nomor faktur pembelian unit kendaraan',
        "untt_pembelian.tanggal": 'Tanggal pembelian unit kendaraan (tipe timestamp)',
        "untt_pembelian.tglinvoice": 'Tanggal invoice/transaksi pembelian kendaraan (tipe timestamp, kolom utama untuk filter waktu pembelian/transaksi)',
        "untt_penjualan.batal": 'boolean, filter penjualan sah: batal = false',
        "untt_penjualan.diskon": 'Nilai potongan diskon penjualan unit',
        "untt_penjualan.hargajual": 'Harga jual bruto kendaraan',
        "untt_penjualan.hjakhir": 'Total omzet / harga jual akhir kendaraan',
        "untt_penjualan.hjpokok": 'Harga pokok penjualan kendaraan',
        "untt_penjualan.nomor": 'Nomor faktur penjualan kendaraan',
        "untt_penjualan.nomor_pesanan": 'Nomor pesanan kendaraan / SPK yang mendasari transaksi penjualan',
        "untt_penjualan.retur": 'boolean, filter penjualan sah: retur = false',
        "untt_penjualan.tanggal": 'timestamp tanggal transaksi penjualan',
        "untt_pesanankendaraan.batal": 'boolean, filter SPK sah: batal = false',
        "untt_pesanankendaraan.nomor": 'Nomor SPK / Surat Pesanan Kendaraan',
        "untt_pesanankendaraan.nomor_customer": 'Nomor referensi customer yang memesan unit kendaraan',
        "vw_untt_penjualan.namacustomer": 'Nama customer pembeli unit kendaraan',
        "vw_untt_penjualan.nomor": 'Nomor faktur / penjualan unit kendaraan',
    },
    "relasi_tabel": [
        {
            "kolom": 'nomor_pesanan',
            "tabel": 'untt_penjualan',
            "merujuk_kolom": 'nomor',
            "merujuk_tabel": 'untt_pesanankendaraan',
        },
        {
            "kolom": 'nomor_customer',
            "tabel": 'untt_pesanankendaraan',
            "merujuk_kolom": 'nomor',
            "merujuk_tabel": 'glbm_customer',
        },
        {
            "kolom": 'norangka',
            "tabel": 'untt_penjualan',
            "merujuk_kolom": 'norangka',
            "merujuk_tabel": 'untt_datakendaraan',
        },
        {
            "kolom": 'norangka',
            "tabel": 'untt_pembelian',
            "merujuk_kolom": 'norangka',
            "merujuk_tabel": 'untt_datakendaraan',
        },
        {
            "kolom": 'kode_tipe',
            "tabel": 'untt_datakendaraan',
            "merujuk_kolom": 'kode',
            "merujuk_tabel": 'untm_tipe',
        },
        {
            "kolom": 'kode_model',
            "tabel": 'untm_tipe',
            "merujuk_kolom": 'kode',
            "merujuk_tabel": 'untm_model',
        },
        {
            "kolom": 'nomor_customer',
            "tabel": 'srvt_wo',
            "merujuk_kolom": 'nomor',
            "merujuk_tabel": 'glbm_customer',
        },
        {
            "kolom": 'norangka',
            "tabel": 'srvt_wo',
            "merujuk_kolom": 'norangka',
            "merujuk_tabel": 'untt_datakendaraan',
        },
        {
            "kolom": 'nomor_wo',
            "tabel": 'srvt_wodetail',
            "merujuk_kolom": 'nomor',
            "merujuk_tabel": 'srvt_wo',
        },
        {
            "kolom": 'kode_cabang',
            "tabel": 'untt_penjualan',
            "merujuk_kolom": 'kode',
            "merujuk_tabel": 'glbm_cabang',
        },
        {
            "kolom": 'kode_cabang',
            "tabel": 'srvt_wo',
            "merujuk_kolom": 'kode',
            "merujuk_tabel": 'glbm_cabang',
        },
    ],
    "glossary": [
        {
            "arti": 'Performa operasional gabungan: Penjualan Unit (untt_penjualan), Servis Bengkel (srvt_wo), dan Suku Cadang Bengkel (srvt_wodetail.part > 0)',
            "istilah": 'performa divisi',
        },
        {
            "arti": 'Jumlah kunjungan servis / unit mobil masuk bengkel: COUNT(srvt_wo.nomor) WHERE batal = false',
            "istilah": 'unit entry',
        },
        {
            "arti": 'Total pendapatan jasa servis bengkel: SUM(srvt_wodetail.jasa) atau SUM(srvt_wo.totalestimasibiaya)',
            "istilah": 'omzet jasa servis',
        },
        {
            "arti": 'Total penjualan sparepart pada pekerjaan bengkel: SUM(srvt_wodetail.part) WHERE part > 0',
            "istilah": 'penjualan sparepart bengkel',
        },
        {
            "arti": 'Sisa fisik sparepart di gudang: (stockawal + masuk - keluar) dari srvt_stockparts',
            "istilah": 'sisa stok sparepart',
        },
        {
            "arti": 'untt_pembelian.hpunit (nilai total DPP + PPN)',
            "istilah": 'harga total pembelian',
        },
        {
            "arti": 'untt_pembelian.hpdpp',
            "istilah": 'harga beli sebelum pajak',
        },
        {
            "arti": 'Data customer pembeli unit terhubung melalui untt_penjualan.nomor_pesanan -> untt_pesanankendaraan.nomor, lalu untt_pesanankendaraan.nomor_customer -> glbm_customer.nomor, atau view vw_untt_penjualan.namacustomer',
            "istilah": 'customer penjualan',
        },
    ],
    "nilai_map": {},
    "contoh_tanya": [
        {
            "tanya": 'Bandingkan performa tiap divisi dalam tiap tahunnya',
        },
        {
            "tanya": 'Tren penjualan unit dan omzet per bulan',
        },
        {
            "tanya": 'Unit entry dan pendapatan jasa servis bengkel per bulan',
        },
        {
            "tanya": 'Top 10 sparepart dengan nilai penjualan tertinggi di bengkel',
        },
        {
            "tanya": 'Top 10 customer dengan pembelian unit terbanyak',
        },
        {
            "tanya": 'Bandingkan pembelian unit kendaraan tahun 2025 dan 2026',
        },
        {
            "tanya": 'Stok unit kendaraan per tipe mobil',
        },
        {
            "tanya": 'Stok sparepart bengkel yang menipis',
        },
    ],
}

# Sumber: tenants.knowledge_base cabang TST_02 pada core DB (19 tabel allowlist, 50 catatan kolom,
# 9 glossary). Struktur identik TST_01; bedanya HANYA urutan allowlist + glossary `service 20000km`.
# Re-snapshot: `--dump`.
SNAPSHOT_TST_02: dict[str, Any] = {
    "tabel_diizinkan": [
        'untt_penjualan',
        'untt_pembelian',
        'untt_pesanankendaraan',
        'untt_datakendaraan',
        'untm_tipe',
        'untm_model',
        'srvt_wo',
        'srvt_wodetail',
        'srvt_stockparts',
        'glbm_customer',
        'glbm_cabang',
        'vw_untt_penjualan',
        'srvt_faktur',
        'srv_vw_daftarumurpiutang',
        'srv_vw_daftarumurhutang',
        'srvt_stockbahan',
        'srvm_parts',
        'glbm_bank',
        'untt_pesananaccessories',
    ],
    "tabel_dilarang": [],
    "kolom_dikecualikan": [],
    "catatan_kolom": {
        "glbm_cabang.kode": 'Kode cabang dealer',
        "glbm_cabang.nama": 'Nama cabang dealer',
        "glbm_customer.kota": 'Kota domisili customer',
        "glbm_customer.nama": 'Nama lengkap customer / perusahaan',
        "glbm_customer.nomor": 'Nomor ID customer unik',
        "srvt_stockparts.cogs": 'Harga pokok penjualan (HPP) / cost of goods sold per unit sparepart',
        "srvt_stockparts.keluar": 'Jumlah pengeluaran/terjual suku cadang dari gudang',
        "srvt_stockparts.kode_parts": 'Kode unik suku cadang di gudang bengkel',
        "srvt_stockparts.masuk": 'Jumlah penerimaan/masuk suku cadang ke gudang',
        "srvt_stockparts.stockawal": 'Jumlah stok awal suku cadang periode berjalan',
        "srvt_wo.batal": 'boolean, filter work order bengkel yang valid: batal = false',
        "srvt_wo.nomor": 'Nomor Work Order (PKB) servis bengkel',
        "srvt_wo.nomor_customer": 'Nomor referensi customer yang servis kendaraan (FK ke glbm_customer.nomor)',
        "srvt_wo.nopolisi": 'Nomor polisi kendaraan yang diservis',
        "srvt_wo.norangka": 'Nomor rangka kendaraan yang diservis (FK ke untt_datakendaraan.norangka)',
        "srvt_wo.tanggal": 'timestamp tanggal masuk kendaraan / buka WO servis',
        "srvt_wo.totalestimasibiaya": 'Nilai total estimasi biaya servis / faktur WO bengkel',
        "srvt_wodetail.bahan": 'Nilai moneter pemakaian bahan (oli, cat, grease) di bengkel',
        "srvt_wodetail.jasa": 'Nilai moneter ongkos jasa servis bengkel (SUM(jasa) WHERE jasa > 0)',
        "srvt_wodetail.nama_tasklist": 'Nama pekerjaan perbaikan, keluhan, atau nama suku cadang yang dipasang',
        "srvt_wodetail.nomor_wo": 'Nomor WO referensi ke srvt_wo.nomor',
        "srvt_wodetail.part": 'Nilai moneter pemakaian suku cadang bengkel (SUM(part) WHERE part > 0)',
        "untm_model.kode": 'kode model kendaraan',
        "untm_model.nama": 'nama model kendaraan (misal: BR-V, HR-V, CR-V, BRIO)',
        "untm_tipe.aktif": 'boolean, tipe aktif jika aktif = true',
        "untm_tipe.kode": 'kode tipe kendaraan (misal: 3K6A)',
        "untm_tipe.nama": 'nama lengkap tipe kendaraan (misal: WR-V 1.5 E MT)',
        "untt_datakendaraan.kode_tipe": 'Kode tipe kendaraan (FK ke untm_tipe.kode)',
        "untt_datakendaraan.norangka": 'Nomor rangka kendaraan / VIN',
        "untt_datakendaraan.thnpembuatan": "Tahun perakitan/pembuatan unit kendaraan (tipe varchar string tahun seperti '2025'/'2026', BUKAN tanggal transaksi)",
        "untt_pembelian.hpdpp": 'Harga beli kendaraan sebelum pajak / DPP (Dasar Pengenaan Pajak)',
        "untt_pembelian.hpppn": 'Nilai PPN pembelian unit kendaraan',
        "untt_pembelian.hpunit": 'Harga total pembelian unit kendaraan (total harga beli setelah DPP + PPN)',
        "untt_pembelian.nomor": 'Nomor faktur pembelian unit kendaraan',
        "untt_pembelian.tanggal": 'Tanggal pembelian unit kendaraan (tipe timestamp)',
        "untt_pembelian.tglinvoice": 'Tanggal invoice/transaksi pembelian kendaraan (tipe timestamp, kolom utama untuk filter waktu pembelian/transaksi)',
        "untt_penjualan.batal": 'boolean, filter penjualan sah: batal = false',
        "untt_penjualan.diskon": 'Nilai potongan diskon penjualan unit',
        "untt_penjualan.hargajual": 'Harga jual bruto kendaraan',
        "untt_penjualan.hjakhir": 'Total omzet / harga jual akhir kendaraan',
        "untt_penjualan.hjpokok": 'Harga pokok penjualan kendaraan',
        "untt_penjualan.nomor": 'Nomor faktur penjualan kendaraan',
        "untt_penjualan.nomor_pesanan": 'Nomor pesanan kendaraan / SPK yang mendasari transaksi penjualan',
        "untt_penjualan.retur": 'boolean, filter penjualan sah: retur = false',
        "untt_penjualan.tanggal": 'timestamp tanggal transaksi penjualan',
        "untt_pesanankendaraan.batal": 'boolean, filter SPK sah: batal = false',
        "untt_pesanankendaraan.nomor": 'Nomor SPK / Surat Pesanan Kendaraan',
        "untt_pesanankendaraan.nomor_customer": 'Nomor referensi customer yang memesan unit kendaraan',
        "vw_untt_penjualan.namacustomer": 'Nama customer pembeli unit kendaraan',
        "vw_untt_penjualan.nomor": 'Nomor faktur / penjualan unit kendaraan',
    },
    "relasi_tabel": [
        {
            "kolom": 'nomor_pesanan',
            "tabel": 'untt_penjualan',
            "merujuk_kolom": 'nomor',
            "merujuk_tabel": 'untt_pesanankendaraan',
        },
        {
            "kolom": 'nomor_customer',
            "tabel": 'untt_pesanankendaraan',
            "merujuk_kolom": 'nomor',
            "merujuk_tabel": 'glbm_customer',
        },
        {
            "kolom": 'norangka',
            "tabel": 'untt_penjualan',
            "merujuk_kolom": 'norangka',
            "merujuk_tabel": 'untt_datakendaraan',
        },
        {
            "kolom": 'norangka',
            "tabel": 'untt_pembelian',
            "merujuk_kolom": 'norangka',
            "merujuk_tabel": 'untt_datakendaraan',
        },
        {
            "kolom": 'kode_tipe',
            "tabel": 'untt_datakendaraan',
            "merujuk_kolom": 'kode',
            "merujuk_tabel": 'untm_tipe',
        },
        {
            "kolom": 'kode_model',
            "tabel": 'untm_tipe',
            "merujuk_kolom": 'kode',
            "merujuk_tabel": 'untm_model',
        },
        {
            "kolom": 'nomor_customer',
            "tabel": 'srvt_wo',
            "merujuk_kolom": 'nomor',
            "merujuk_tabel": 'glbm_customer',
        },
        {
            "kolom": 'norangka',
            "tabel": 'srvt_wo',
            "merujuk_kolom": 'norangka',
            "merujuk_tabel": 'untt_datakendaraan',
        },
        {
            "kolom": 'nomor_wo',
            "tabel": 'srvt_wodetail',
            "merujuk_kolom": 'nomor',
            "merujuk_tabel": 'srvt_wo',
        },
        {
            "kolom": 'kode_cabang',
            "tabel": 'untt_penjualan',
            "merujuk_kolom": 'kode',
            "merujuk_tabel": 'glbm_cabang',
        },
        {
            "kolom": 'kode_cabang',
            "tabel": 'srvt_wo',
            "merujuk_kolom": 'kode',
            "merujuk_tabel": 'glbm_cabang',
        },
    ],
    "glossary": [
        {
            "arti": 'Performa operasional gabungan: Penjualan Unit (untt_penjualan), Servis Bengkel (srvt_wo), dan Suku Cadang Bengkel (srvt_wodetail.part > 0)',
            "istilah": 'performa divisi',
        },
        {
            "arti": 'Jumlah kunjungan servis / unit mobil masuk bengkel: COUNT(srvt_wo.nomor) WHERE batal = false',
            "istilah": 'unit entry',
        },
        {
            "arti": 'Total pendapatan jasa servis bengkel: SUM(srvt_wodetail.jasa) atau SUM(srvt_wo.totalestimasibiaya)',
            "istilah": 'omzet jasa servis',
        },
        {
            "arti": 'Total penjualan sparepart pada pekerjaan bengkel: SUM(srvt_wodetail.part) WHERE part > 0',
            "istilah": 'penjualan sparepart bengkel',
        },
        {
            "arti": 'Sisa fisik sparepart di gudang: (stockawal + masuk - keluar) dari srvt_stockparts',
            "istilah": 'sisa stok sparepart',
        },
        {
            "arti": 'untt_pembelian.hpunit (nilai total DPP + PPN)',
            "istilah": 'harga total pembelian',
        },
        {
            "arti": 'untt_pembelian.hpdpp',
            "istilah": 'harga beli sebelum pajak',
        },
        {
            "arti": 'Data customer pembeli unit terhubung melalui untt_penjualan.nomor_pesanan -> untt_pesanankendaraan.nomor, lalu untt_pesanankendaraan.nomor_customer -> glbm_customer.nomor, atau view vw_untt_penjualan.namacustomer',
            "istilah": 'customer penjualan',
        },
        {
            "arti": "Servis berkala kelipatan 20.000 KM. PENTING: di database tertulis bertitik '20.000 KM' atau 'KM 20K', TIDAK PERNAH '20000'. Filter: srvt_wodetail.nama_tasklist ILIKE '%20.000%' OR nama_tasklist ILIKE '%20K%'. Contoh nilai nyata: 'SERVICE BERKALA 20.000 KM', 'FREE SERVICE 20.000 KM', 'SERVICE PERAWATAN KM 20K'. Pola sama berlaku untuk 10000/40000/120000 (bertitik atau akhiran K).",
            "istilah": 'service 20000km',
        },
    ],
    "nilai_map": {},
    "contoh_tanya": [
        {
            "tanya": 'Bandingkan performa tiap divisi dalam tiap tahunnya',
        },
        {
            "tanya": 'Tren penjualan unit dan omzet per bulan',
        },
        {
            "tanya": 'Unit entry dan pendapatan jasa servis bengkel per bulan',
        },
        {
            "tanya": 'Top 10 sparepart dengan nilai penjualan tertinggi di bengkel',
        },
        {
            "tanya": 'Top 10 customer dengan pembelian unit terbanyak',
        },
        {
            "tanya": 'Bandingkan pembelian unit kendaraan tahun 2025 dan 2026',
        },
        {
            "tanya": 'Stok unit kendaraan per tipe mobil',
        },
        {
            "tanya": 'Stok sparepart bengkel yang menipis',
        },
    ],
}
# <<< SNAPSHOT

SNAPSHOT_PER_BRANCH: dict[str, dict[str, Any]] = {
    "TST_01": SNAPSHOT_TST_01,
    "TST_02": SNAPSHOT_TST_02,
}


def kanonik(kb: dict[str, Any]) -> str:
    """Bentuk kanonik KB untuk perbandingan (urutan kunci diabaikan)."""
    return json.dumps(kb, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def kb_kosong(kb: dict[str, Any]) -> bool:
    """True bila KB belum berisi apa pun (NULL / {} / semua bagian kosong)."""
    for nilai in (kb or {}).values():
        if isinstance(nilai, (list, dict, str)) and len(nilai) > 0:
            return False
    return True


def ringkas(kb: dict[str, Any]) -> dict[str, int]:
    """Jumlah entri per bagian — untuk log."""
    return {
        "tabel_diizinkan": len(kb.get("tabel_diizinkan") or []),
        "tabel_dilarang": len(kb.get("tabel_dilarang") or []),
        "kolom_dikecualikan": len(kb.get("kolom_dikecualikan") or []),
        "catatan_kolom": len(kb.get("catatan_kolom") or {}),
        "relasi_tabel": len(kb.get("relasi_tabel") or []),
        "glossary": len(kb.get("glossary") or []),
        "contoh_tanya": len(kb.get("contoh_tanya") or []),
    }


async def terapkan_kb_tenant(conn, branch_code: str, *, konfirmasi: bool = False,
                             snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """Tulis snapshot KB ke tenant — HANYA bila aman (fail-closed).

    `konfirmasi=False` (default) = dry-run: keputusan dihitung & dilaporkan,
    tetapi `tenants` tidak pernah ditulis.

    Return dict: {branch_code, status, ditulis, alasan, ringkasan?}.
    """
    snap = SNAPSHOT_PER_BRANCH.get(branch_code) if snapshot is None else snapshot
    if snap is None:
        logger.error("Tidak ada snapshot KB untuk cabang '%s' di %s", branch_code, __file__)
        return {"branch_code": branch_code, "status": STATUS_TANPA_SNAPSHOT,
                "ditulis": False, "alasan": f"tidak ada snapshot untuk cabang {branch_code}"}

    row = await conn.fetchrow(
        "SELECT knowledge_base FROM tenants WHERE branch_code = $1", branch_code)
    if row is None:
        logger.error("Cabang '%s' bukan tenant (tidak ada baris di tabel tenants)", branch_code)
        return {"branch_code": branch_code, "status": STATUS_TENANT_TIDAK_ADA,
                "ditulis": False, "alasan": f"cabang {branch_code} belum terhubung database"}

    live = parse_stored_kb(row["knowledge_base"])
    if kb_kosong(live):
        alasan = ("KB tenant masih kosong -> bootstrap dari snapshot "
                  f"({ringkas(snap)['tabel_diizinkan']} tabel diizinkan)")
    elif kanonik(live) == kanonik(snap):
        alasan = "KB live identik dengan snapshot -> refresh idempoten"
    else:
        alasan = (
            "KB live BERBEDA dari snapshot (ada edit admin setelah snapshot terakhir). "
            "PENULISAN DIBATALKAN agar edit itu tidak hilang. "
            f"Live={ringkas(live)} vs Snapshot={ringkas(snap)}. "
            "Re-snapshot dulu: python scripts/apply_kb_tenant.py "
            f"--branch {branch_code} --dump"
        )
        logger.error("FAIL-CLOSED cabang %s: %s", branch_code, alasan)
        return {"branch_code": branch_code, "status": STATUS_DILEWATI,
                "ditulis": False, "alasan": alasan,
                "ringkasan_live": ringkas(live), "ringkasan_snapshot": ringkas(snap)}

    if not konfirmasi:
        logger.info("[dry-run] %s: %s (tambahkan --confirm untuk menulis)", branch_code, alasan)
        return {"branch_code": branch_code, "status": STATUS_DRY_RUN,
                "ditulis": False, "alasan": alasan}

    await conn.execute(
        "UPDATE tenants SET knowledge_base = $1::jsonb, updated_at = CURRENT_TIMESTAMP "
        "WHERE branch_code = $2",
        json.dumps(snap), branch_code)
    logger.info("KB tenant %s DITULIS: %s -> %s", branch_code, alasan, ringkas(snap))
    return {"branch_code": branch_code, "status": STATUS_DITULIS,
            "ditulis": True, "alasan": alasan, "ringkasan": ringkas(snap)}


async def cadangkan_dari_live(conn, branch_code: str) -> dict[str, Any]:
    """Baca KB live (read-only) untuk dijadikan snapshot baru."""
    row = await conn.fetchrow(
        "SELECT knowledge_base FROM tenants WHERE branch_code = $1", branch_code)
    if row is None:
        return {"branch_code": branch_code, "status": STATUS_TENANT_TIDAK_ADA, "kb": None}
    kb = parse_stored_kb(row["knowledge_base"])
    return {"branch_code": branch_code, "status": STATUS_DUMP, "kb": kb}


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Bootstrap/sinkronisasi KB tenant dari snapshot (fail-closed).")
    p.add_argument("--branch", required=True, help="kode cabang, mis. TST_01")
    p.add_argument("--confirm", action="store_true",
                   help="benar-benar menulis; tanpa ini hanya dry-run")
    p.add_argument("--dump", action="store_true",
                   help="cetak KB live sebagai literal Python (read-only, untuk re-snapshot)")
    return p.parse_args(argv)


async def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    conn = await asyncpg.connect(
        host=settings.core_db_host,
        port=settings.core_db_port,
        user=settings.core_db_user,
        password=settings.core_db_password,
        database=settings.core_db_name
    )
    try:
        if args.dump:
            hasil = await cadangkan_dari_live(conn, args.branch)
            if hasil["kb"] is None:
                logger.error("Cabang '%s' bukan tenant", args.branch)
                return 2
            print(f"# Snapshot KB live cabang {args.branch} — tempel ke SNAPSHOT_* di "
                  f"{Path(__file__).name}")
            print(pprint.pformat(hasil["kb"], width=110, sort_dicts=False))
            return 0

        hasil = await terapkan_kb_tenant(conn, args.branch, konfirmasi=args.confirm)
        if hasil["status"] in (STATUS_DITULIS, STATUS_DRY_RUN):
            return 0
        if hasil["status"] == STATUS_DILEWATI:
            return 1
        return 2
    finally:
        await conn.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
