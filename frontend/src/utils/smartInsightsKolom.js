// Heuristik nama kolom dan pemformat angka untuk Smart Insights (uang, kuantitas, identifier).

import { angkaID, nominalRingkas } from './formatAngka.js';

const IDENTIFIER_KEYWORDS = [
  'nomor', 'kode', 'id', 'tahun', 'thn', 'year', 'bulan', 'bln',
  'month', 'tgl', 'tanggal', 'date', 'telepon', 'phone', 'telp', 'nik', 'ktp',
];

const UANG_KEYWORDS = [
  'harga', 'omzet', 'omset', 'beli', 'jual', 'biaya', 'uang', 'dpp', 'ppn',
  'nominal', 'saldo', 'total_pembelian', 'total_penjualan', 'total_nilai',
  'hpunit', 'hpdpp', 'hpppn', 'hppbm', 'tarif', 'subtotal', 'diskon',
  'selisih', 'laba', 'rugi', 'profit', 'margin', 'pendapatan', 'piutang', 'hutang',
  'nilai_transaksi', 'total_omzet', 'hjakhir',
];

const KUANTITAS_KEYWORDS = [
  'jumlah', 'qty', 'count', 'cnt', 'banyak', 'total_unit', 'unit_terjual',
  'frekuensi', 'freq', 'banyaknya', 'nomor', 'kode',
  'kuantiti', 'kuantitas', 'quantity', 'transaksi', 'total_transaksi',
  'jumlah_transaksi', 'pkb', 'total_pkb', 'unit', 'total_item',
  'item_terjual', 'part_terjual', 'terjual_unit', 'pcs', 'lembar',
  'orang', 'pelanggan', 'customer', 'antrean',
];

const EKSPLISIT_UANG = [
  'jumlah_nominal', 'jumlah_uang', 'jumlah_biaya', 'jumlah_rupiah', 'jumlah_rp',
  'total_nominal', 'total_biaya', 'total_rupiah', 'total_rp', 'total_nilai',
  'nilai_transaksi', 'hpunit', 'hpdpp', 'hpppn', 'hppbm', 'hp_unit', 'harga_unit', 'harga_per_unit',
  'grand_total_servis', 'total_sparepart', 'total_bahan',
];


export function isIdentifierColumn(colName) {
  if (!colName) return false;
  const col = String(colName).toLowerCase();
  if (/(?:^|_)(?:no)?hp(?:_|$)|telepon|phone|telp/i.test(col)) return true;
  return IDENTIFIER_KEYWORDS.some((k) => col.includes(k));
}

export function isKolomKuantitas(colName) {
  if (!colName) return false;
  const col = String(colName).toLowerCase().replace(/[\s-]+/g, '_');
  if (EKSPLISIT_UANG.some((k) => col.includes(k))) return false;
  return KUANTITAS_KEYWORDS.some((k) => col.includes(k));
}

export function isKolomUang(colName) {
  if (!colName) return false;
  const col = String(colName).toLowerCase().replace(/[\s-]+/g, '_');
  if (EKSPLISIT_UANG.some((k) => col.includes(k))) return true;
  if (KUANTITAS_KEYWORDS.some((k) => col.includes(k))) return false;
  return UANG_KEYWORDS.some((k) => col.includes(k));
}

export function parseAngkaLokal(value) {
  const text = String(value ?? '').trim();
  if (/[eE]/.test(text)) return Number(text);
  if (/^[+-]?\d{1,3}(?:\.\d{3})+(?:,\d+)?$/.test(text)) {
    return Number(text.replace(/\./g, '').replace(',', '.'));
  }
  return Number(text.replace(',', '.'));
}

/** Sembunyikan KPI akumulasi yang menjumlahkan dua periode pada laporan komparasi tahunan. */
export function isPerbandinganTahunan(question, columns = [], rows = []) {
  if (!/\b(?:bandingkan|perbandingan|dibandingkan|versus|vs\.?)(?:\b|$)/i.test(question || '')) {
    return false;
  }

  const tahun = new Set();
  for (const column of columns || []) {
    for (const match of String(column).matchAll(/(?<!\d)(20\d{2})(?!\d)/g)) {
      tahun.add(match[0]);
    }
  }

  const yearIndex = (columns || []).findIndex((column) =>
    /^(?:tahun|year|thn)$/i.test(String(column).trim()),
  );
  if (yearIndex >= 0) {
    for (const row of rows || []) {
      const value = Array.isArray(row) ? row[yearIndex] : row?.[columns[yearIndex]];
      if (/^20\d{2}$/.test(String(value ?? '').trim())) tahun.add(String(value).trim());
    }
  }

  return tahun.size >= 2;
}

export function formatAngkaAtauUang(num, colName = '', kind = null) {
  if (num === null || num === undefined || Number.isNaN(num)) return '0';
  const isKuantitas = isKolomKuantitas(colName);
  const isId = isIdentifierColumn(colName);
  const isUang = kind === 'money' || (kind !== 'quantity' && !isKuantitas && !isId && (isKolomUang(colName) || Math.abs(num) >= 1000000));
  
  // Angka yang sama dengan blok/KPI (formatAngka); kalimat ringkasan memakai satuan panjang.
  if (isUang) return nominalRingkas(num, { uang: true, gaya: 'panjang' });
  return angkaID(num, 2);
}
