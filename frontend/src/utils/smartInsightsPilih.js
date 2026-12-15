// Pemilihan kolom kategori dan kolom metrik utama untuk Smart Insights.

import { isMonthColumn, isYearColumn } from './periodLabels.js';
import { isIdentifierColumn, isKolomKuantitas, isKolomUang } from './smartInsightsKolom.js';

// Penanda kolom bulan dan tahun; kolom berjenis annotation tidak pernah dianggap periode.
export function penandaPeriode(columnMetadata) {
  const monthColumn=c=>columnMetadata[c]?.kind!=='annotation' && (isMonthColumn(c) || columnMetadata[c]?.period_unit==='month');
  const yearColumn=c=>columnMetadata[c]?.kind!=='annotation' && (isYearColumn(c) || columnMetadata[c]?.period_unit==='year');
  return { monthColumn, yearColumn };
}

// Kolom kategori/label (nama, teks, tanggal, bulan, tahun, dsb). Indeks -1 bila tidak ada.
export function pilihKategori(columns, rows, columnMetadata, { monthColumn, yearColumn }) {
  let categoryColIdx = -1;
  let categoryColName = '';

  const CATEGORY_PRIORITY = ['nama', 'customer', 'pelanggan', 'bulan', 'bln', 'month', 'tahun', 'thn', 'year', 'periode', 'kategori', 'divisi', 'cabang', 'tipe', 'nomor', 'no'];

  // Prioritas 1: kolom yang cocok dengan kata kunci kategori
  columns.forEach((col, idx) => {
    const colLower = String(col).toLowerCase();
    if (categoryColIdx === -1 && !['annotation','money','quantity'].includes(columnMetadata[col]?.kind)
        && CATEGORY_PRIORITY.some((k) => colLower.includes(k))) {
      categoryColIdx = idx;
      categoryColName = col;
    }
  });

  // A year alone repeats in monthly comparisons. Use the month and its row year.
  const monthIndex = columns.findIndex(monthColumn);
  if (monthIndex >= 0) {
    categoryColIdx = monthIndex;
    categoryColName = columns[monthIndex];
  } else {
    const yearIndex=columns.findIndex(yearColumn);
    if(yearIndex>=0){categoryColIdx=yearIndex;categoryColName=columns[yearIndex];}
  }

  // Prioritas 2: kolom non-numerik pertama
  if (categoryColIdx === -1) {
    columns.forEach((col, idx) => {
      const sampleVal = Array.isArray(rows[0]) ? rows[0][idx] : rows[0]?.[col];
      const isNumeric = typeof sampleVal === 'number' || (!Number.isNaN(Number(sampleVal)) && sampleVal !== '' && sampleVal !== null);
      if (!isNumeric && categoryColIdx === -1 && !['annotation','money','quantity'].includes(columnMetadata[col]?.kind)) {
        categoryColIdx = idx;
        categoryColName = col;
      }
    });
  }

  return { categoryColIdx, categoryColName, monthIndex };
}

// Fungsi utilitas: periksa apakah suatu kolom memiliki nilai numerik valid
const punyaNilaiNumerik = (rows, colIdx, cName) => rows.some((r) => {
  const v = Array.isArray(r) ? r[colIdx] : r?.[cName];
  return v !== null && v !== undefined && v !== '' && !Number.isNaN(Number(v));
});

// Kolom metrik (numerik, bukan kolom kategori). Indeks -1 bila tidak ada.
export function pilihMetrik(columns, rows, columnMetadata, categoryColIdx) {
  const hasNumericValues = (colIdx, cName) => punyaNilaiNumerik(rows, colIdx, cName);
  let metricColIdx = -1;
  let metricColName = '';
  const typedMoney = columns
    .map((column, index) => ({ column, index, info: columnMetadata[column] }))
    .filter(({ column, index, info }) => info?.kind === 'money'
      && index !== categoryColIdx && hasNumericValues(index, column))
    .sort((a, b) => (b.info.money_priority ?? 0) - (a.info.money_priority ?? 0));
  if (typedMoney.length) {
    metricColIdx = typedMoney[0].index;
    metricColName = typedMoney[0].column;
  }
  const primaryIndex=columns.findIndex(column=>columnMetadata[column]?.primary);
  if (primaryIndex>=0) { metricColIdx=primaryIndex;metricColName=columns[primaryIndex]; }

  // Grand total servis sudah mencakup komponen jasa, part, dan bahan.
  columns.forEach((col, idx) => {
    if (idx !== categoryColIdx && metricColIdx === -1
        && String(col).toLowerCase() === 'grand_total_servis'
        && hasNumericValues(idx, col)) {
      metricColIdx = idx;
      metricColName = col;
    }
  });

  // Prioritas metrik 1: Kolom Uang eksplisit yang memiliki nilai
  columns.forEach((col, idx) => {
    if (idx === categoryColIdx) return;
    if (metricColIdx === -1 && isKolomUang(col) && hasNumericValues(idx, col)) {
      metricColIdx = idx;
      metricColName = col;
    }
  });

  // Prioritas metrik 2: Kolom Kuantitas eksplisit yang memiliki nilai
  if (metricColIdx === -1) {
    columns.forEach((col, idx) => {
      if (idx === categoryColIdx) return;
      if (metricColIdx === -1 && isKolomKuantitas(col) && hasNumericValues(idx, col)) {
        metricColIdx = idx;
        metricColName = col;
      }
    });
  }

  // Prioritas metrik 3: Kolom numerik pertama yang bukan identifier
  if (metricColIdx === -1) {
    columns.forEach((col, idx) => {
      if (idx === categoryColIdx) return;
      if (metricColIdx === -1 && !isIdentifierColumn(col) && hasNumericValues(idx, col)) {
        metricColIdx = idx;
        metricColName = col;
      }
    });
  }

  // Prioritas metrik 4: Kolom numerik apa pun yang tersisa
  if (metricColIdx === -1) {
    columns.forEach((col, idx) => {
      if (idx === categoryColIdx) return;
      if (metricColIdx === -1 && hasNumericValues(idx, col)) {
        metricColIdx = idx;
        metricColName = col;
      }
    });
  }
  return { metricColIdx, metricColName };
}
