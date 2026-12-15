// Kalkulasi KPI Smart Insights dari tabel hasil (tanpa model): total, rata-rata, puncak, Δ% tren.

import { periodLabelForRow } from './periodLabels.js';
import { precisionSensitive } from './exactNumbers.js';
import { formatAngkaAtauUang } from './smartInsightsKolom.js';
import { penandaPeriode, pilihKategori, pilihMetrik } from './smartInsightsPilih.js';
import { analisisTren, hitungDelta } from './smartInsightsTren.js';

/**
 * Hitung metrik ringkas matematis dari data tabel (Zero-Token).
 */
export function hitungSmartInsights(columns, rows, columnMetadata = {}, resultMetadata = {}) {
  if (!columns || !rows || rows.length === 0) {
    return { hasInsights: false };
  }

  const { monthColumn, yearColumn } = penandaPeriode(columnMetadata);
  const { categoryColIdx, categoryColName, monthIndex } = pilihKategori(columns, rows, columnMetadata, { monthColumn, yearColumn });
  const { metricColIdx, metricColName } = pilihMetrik(columns, rows, columnMetadata, categoryColIdx);

  if (metricColIdx === -1) {
    return { hasInsights: false };
  }
  if (rows.some(row => precisionSensitive(Array.isArray(row) ? row[metricColIdx] : row?.[metricColName]))) {
    return { hasInsights: false, precisionNotice: 'Angka berpresisi tinggi ditampilkan utuh pada tabel dan Excel. KPI tidak dihitung dengan pembulatan otomatis.' };
  }

  // Ekstrak data
  let parsedData = rows.map((r, i) => {
    const rawVal = Array.isArray(r) ? r[metricColIdx] : r?.[metricColName];
    let rawCat = categoryColIdx !== -1
      ? (Array.isArray(r) ? r[categoryColIdx] : r?.[categoryColName])
      : null;

    if (rawCat !== null && rawCat !== undefined && String(rawCat).trim() !== '') {
      const catLower = String(categoryColName || '').toLowerCase();
      const period = periodLabelForRow(columns, r, categoryColIdx,columnMetadata);
      if (monthColumn(categoryColName) && period !== null) {
        rawCat = period;
      } else if ((catLower === 'tahun' || catLower.includes('tahun') || catLower === 'thn') && !Number.isNaN(Number(rawCat))) {
        rawCat = `Tahun ${rawCat}`;
      }
    } else {
      rawCat = `Baris ${i + 1}`;
    }

    let num = rawVal === null || rawVal === undefined || rawVal === '' ? NaN : Number(rawVal);
    if (Number.isNaN(num) && typeof rawVal === 'string' && rawVal.trim() !== '') {
      const clean = rawVal.replace(/Rp\.?\s*/i, '').replace(/\./g, '').replace(/,/g, '.').trim();
      const parsedClean = Number(clean);
      if (clean !== '' && Number.isFinite(parsedClean)) {
        num = parsedClean;
      }
    }

    return {
      label: String(rawCat),
      value: Number.isFinite(num) ? num : null,
    };
  }).filter((item) => item.value !== null);
  const missingCount = rows.length - parsedData.length;
  if (!parsedData.length) return { hasInsights: false };
  const measureInfo=columnMetadata[metricColName] || {};
  const nonadditive=measureInfo.additive===false || ['avg','min','max','ratio','count_distinct'].includes(measureInfo.aggregation);
  const tren = analisisTren({
    columns, rows, columnMetadata, resultMetadata, metricColIdx, monthIndex,
    monthColumn, yearColumn, parsedData, measureInfo, nonadditive,
  });
  parsedData = tren.parsedData;
  const { temporalIndex, trendEligible, comparableNonadditive } = tren;
  const isTimeSeriesCategory = temporalIndex>=0;
  const { deltaPersen, arahTren, trenDariNol, trendFromLabel, trendToLabel } = hitungDelta({
    columns, rows, resultMetadata, metricColIdx, yearColumn, parsedData, measureInfo, nonadditive,
    missingCount, temporalIndex, trendEligible, comparableNonadditive,
    trendFromLabel: tren.trendFromLabel, trendToLabel: tren.trendToLabel,
  });

  // Urutkan untuk mencari tertinggi dan terendah
  const sorted = [...parsedData].sort((a, b) => b.value - a.value);
  const tertinggi = sorted[0];
  const terendah = sorted[sorted.length - 1];

  // Hitung total dan rata-rata
  const total = parsedData.reduce((acc, curr) => acc + curr.value, 0);
  const rataRata = total / parsedData.length;

  const isMultiRow = parsedData.length > 1;

  // SUB-1 (MEDIUM-3): bila semua nilai metrik identik (termasuk saat semua 0),
  // urutan "tertinggi"/"terendah" hanyalah urutan baris — bukan puncak nyata.
  // Jangan klaim puncak; tandai agar kartu menampilkan status netral.
  const semuaNilaiSama = isMultiRow && parsedData.every((d) => d.value === parsedData[0].value);
  const semuaNilaiNol = semuaNilaiSama && parsedData.every((d) => d.value === 0);

  return {
    hasInsights: true,
    isTimeSeries: isTimeSeriesCategory && trendEligible,
    categoryLabel: categoryColName.replace(/_/g, ' ') || 'kelompok',
    missingCount,
    nonAdditive:nonadditive || !trendEligible,
    valueRangeFormatted:semuaNilaiSama || !isMultiRow
      ? formatAngkaAtauUang(parsedData[0].value,metricColName,columnMetadata[metricColName]?.kind)
      : `${formatAngkaAtauUang(terendah.value,metricColName,columnMetadata[metricColName]?.kind)} – ${formatAngkaAtauUang(tertinggi.value,metricColName,columnMetadata[metricColName]?.kind)}`,
    metricName: columnMetadata[metricColName]?.label || metricColName.replace(/_/g, ' '),
    totalFormatted: nonadditive || !trendEligible ? null : formatAngkaAtauUang(total, metricColName, columnMetadata[metricColName]?.kind),
    rataRataFormatted: isMultiRow && !nonadditive && trendEligible ? formatAngkaAtauUang(rataRata, metricColName, columnMetadata[metricColName]?.kind) : null,
    trendFromLabel,trendToLabel,
    coverage:resultMetadata.coverage || 'returned_scope',
    tertinggi: isMultiRow && !semuaNilaiSama ? {
      label: tertinggi.label,
      nilaiFormatted: formatAngkaAtauUang(tertinggi.value, metricColName, columnMetadata[metricColName]?.kind),
    } : null,
    terendah: isMultiRow && !semuaNilaiSama ? {
      label: terendah.label,
      nilaiFormatted: formatAngkaAtauUang(terendah.value, metricColName, columnMetadata[metricColName]?.kind),
    } : null,
    deltaPersen,
    arahTren,
    trenDariNol,
    semuaNilaiSama,
    semuaNilaiNol,
    jumlahData: parsedData.length,
    groupLabel: isTimeSeriesCategory && trendEligible ? 'periode' : 'kelompok hasil',
  };
}
