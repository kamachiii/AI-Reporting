/**
 * Smart Insights & Follow-up Suggestions Engine (Zero-Token).
 * 
 * Melakukan kalkulasi analitik matematis langsung di browser (tanpa LLM):
 * 1. Pertumbuhan / Perubahan tren (Δ%)
 * 2. Nilai Tertinggi & Terendah (Peak & Bottom performers)
 * 3. Total & Rata-rata
 * 4. Rekomendasi 3 pertanyaan lanjutan kontekstual berbasis domain otomotif
 */

import { isMonthColumn, isYearColumn, periodSortKey, periodLabelForRow, MONTH_NAMES } from './periodLabels.js';
import { precisionSensitive } from './exactNumbers.js';
import { boundedPeriodPhrase } from './periodScope.js';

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

function isIdentifierColumn(colName) {
  if (!colName) return false;
  const col = String(colName).toLowerCase();
  if (/(?:^|_)(?:no)?hp(?:_|$)|telepon|phone|telp/i.test(col)) return true;
  return IDENTIFIER_KEYWORDS.some((k) => col.includes(k));
}

function isKolomKuantitas(colName) {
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

function formatAngkaAtauUang(num, colName = '', kind = null) {
  if (num === null || num === undefined || Number.isNaN(num)) return '0';
  const isKuantitas = isKolomKuantitas(colName);
  const isId = isIdentifierColumn(colName);
  const isUang = kind === 'money' || (kind !== 'quantity' && !isKuantitas && !isId && (isKolomUang(colName) || Math.abs(num) >= 1000000));
  
  const absNum = Math.abs(num);

  if (isUang) {
    let formatted;
    if (absNum >= 1000000000000) {
      const valStr = (absNum / 1000000000000).toFixed(2).replace(/\.?0+$/, '').replace('.', ',');
      formatted = `${valStr} Triliun`;
    } else if (absNum >= 1000000000) {
      const valStr = (absNum / 1000000000).toFixed(2).replace(/\.?0+$/, '').replace('.', ',');
      formatted = `${valStr} Miliar`;
    } else if (absNum >= 1000000) {
      const valStr = (absNum / 1000000).toFixed(2).replace(/\.?0+$/, '').replace('.', ',');
      formatted = `${valStr} Juta`;
    } else {
      formatted = new Intl.NumberFormat('id-ID').format(Math.round(absNum));
    }
    return `${num < 0 ? '-Rp ' : 'Rp '}${formatted}`;
  }

  return new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 }).format(num);
}

/**
 * Hitung metrik ringkas matematis dari data tabel (Zero-Token).
 */
export function hitungSmartInsights(columns, rows, columnMetadata = {}, resultMetadata = {}) {
  if (!columns || !rows || rows.length === 0) {
    return { hasInsights: false };
  }

  // Cari kolom kategori/label (nama, teks, tanggal, bulan, tahun, dsb)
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
  const monthColumn=c=>columnMetadata[c]?.kind!=='annotation' && (isMonthColumn(c) || columnMetadata[c]?.period_unit==='month');
  const yearColumn=c=>columnMetadata[c]?.kind!=='annotation' && (isYearColumn(c) || columnMetadata[c]?.period_unit==='year');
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

  // Fungsi utilitas: periksa apakah suatu kolom memiliki nilai numerik valid
  const hasNumericValues = (colIdx, cName) => rows.some((r) => {
    const v = Array.isArray(r) ? r[colIdx] : r?.[cName];
    return v !== null && v !== undefined && v !== '' && !Number.isNaN(Number(v));
  });

  // Cari kolom metrik (numerik, bukan kolom kategori)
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
  let comparableNonadditive=false;
  const dateIndex=columns.findIndex(column=>['day','week'].includes(columnMetadata[column]?.period_unit)
    || /^(?:tanggal|tgl\w*|date|periode_hari|periode_minggu)$/i.test(column)
       && rows.some(row=>/^\d{4}-\d{2}-\d{2}/.test(String(Array.isArray(row)?row[columns.indexOf(column)]:row?.[column]))));
  const temporalIndex=dateIndex>=0 ? dateIndex : monthIndex>=0 ? monthIndex : columns.findIndex(yearColumn);
  let trendFromLabel=null;
  let trendToLabel=null;
  let trendEligible=resultMetadata.complete!==false;
  if (temporalIndex>=0) {
    const read=(r,index)=>Array.isArray(r)?r[index]:r?.[columns[index]];
    const yearIndex=columns.findIndex(yearColumn);
    const periods=new Map();
    const selectedGroups=new Map();
    const entityIndices=columns.map((column,index)=>({column,index})).filter(({column,index})=>index!==metricColIdx && index!==temporalIndex
      && !monthColumn(column) && !yearColumn(column) && columnMetadata[column]?.kind!=='annotation'
      && !['money','quantity'].includes(columnMetadata[column]?.kind) && rows.some(row=>typeof read(row,index)==='string')).map(({index})=>index);
    for (const row of rows) {
      const raw=read(row,temporalIndex), year=yearIndex>=0?read(row,yearIndex):null;
      const dateMatch=String(raw).match(/^(\d{4})-(\d{2})-(\d{2})/);
      const key=dateIndex===temporalIndex && dateMatch ? Number(dateMatch[1]+dateMatch[2]+dateMatch[3])
        : monthColumn(columns[temporalIndex])?periodSortKey(raw,'month',year):Number(raw);
      if (key===null || !Number.isFinite(key)) { trendEligible=false;break; }
      const value=read(row,metricColIdx);
      if (value===null || value===undefined || value==='' || !Number.isFinite(Number(value))) {trendEligible=false;break;}
      const group=periods.get(key) || {label:yearColumn(columns[temporalIndex])?`Tahun ${raw}`:periodLabelForRow(columns,row,temporalIndex,columnMetadata) ?? String(raw),value:0,count:0};
      group.value+=Number(value);group.count+=1;periods.set(key,group);
      if(entityIndices.length) {
        const identities=selectedGroups.get(key) || new Set();identities.add(JSON.stringify(entityIndices.map(index=>read(row,index))));selectedGroups.set(key,identities);
      }
    }
    if(resultMetadata.coverage==='selected_groups' && resultMetadata.ranking?.cohort==='per_period' && selectedGroups.size>1) {
      const sets=[...selectedGroups.values()].map(set=>JSON.stringify([...set].sort()));
      if(sets.some(set=>set!==sets[0]))trendEligible=false;
    }
    const repeated=[...periods.values()].some(p=>p.count>1);
    comparableNonadditive=nonadditive && !repeated;
    if (repeated && measureInfo.additive!==true) trendEligible=false;
    if (repeated && !trendEligible) {
      const dimensions=columns.map((column,index)=>({column,index})).filter(({column,index})=>index!==metricColIdx
        && columnMetadata[column]?.kind!=='annotation'
        && !['money','quantity'].includes(columnMetadata[column]?.kind)
        && (index===temporalIndex || rows.some(row=>typeof read(row,index)==='string')));
      parsedData=rows.map(row=>({label:dimensions.map(({index})=>periodLabelForRow(columns,row,index,columnMetadata) ?? String(read(row,index)??'Tidak tersedia')).join(' · '),value:read(row,metricColIdx)}))
        .filter(item=>item.value!==null && item.value!==undefined && item.value!=='' && Number.isFinite(Number(item.value))).map(item=>({...item,value:Number(item.value)}));
    }
    if (trendEligible && (!nonadditive || comparableNonadditive)) {
      parsedData=[...periods.entries()].sort(([a],[b])=>a-b).map(([,p])=>p);
      trendFromLabel=parsedData[0]?.label.replace(/^Tahun /,'');trendToLabel=parsedData.at(-1)?.label.replace(/^Tahun /,'');
    }
  }

  // Urutkan untuk mencari tertinggi dan terendah
  const sorted = [...parsedData].sort((a, b) => b.value - a.value);
  const tertinggi = sorted[0];
  const terendah = sorted[sorted.length - 1];

  // Hitung total dan rata-rata
  const total = parsedData.reduce((acc, curr) => acc + curr.value, 0);
  const rataRata = total / parsedData.length;

  // Cek apakah ada perubahan tren (Δ%) jika data berupa deret waktu (misal tahun, bulan, periode)
  let deltaPersen = null;
  let arahTren = 'sama'; // 'naik' | 'turun' | 'sama'
  let trenDariNol = false; // SUB-3 (MEDIUM-3): nilai awal 0 -> Δ% tak berhingga

  const isTimeSeriesCategory = temporalIndex>=0;
  let trendPoints=parsedData;
  const requestedYears=[...new Set((Array.isArray(resultMetadata.comparison_periods)?resultMetadata.comparison_periods:[])
    .map(String).filter(year=>/^20\d{2}$/.test(year)))].sort();
  if(requestedYears.length===2) {
    // A month modifier retains an annual comparison. Sum only established
    // additive complete groups, leaving table, peak and chart grain intact.
    trendPoints=[];
    const yearIndex=columns.findIndex(yearColumn);
    const yearTotals=new Map();
    let comparable=measureInfo.additive===true && trendEligible && missingCount===0 && resultMetadata.coverage!=='selected_groups';
    for(const row of rows) {
      const read=index=>Array.isArray(row)?row[index]:row?.[columns[index]];
      const year=yearIndex>=0?String(read(yearIndex)):String(read(temporalIndex)).match(/^(20\d{2})-\d{2}/)?.[1];
      if(!requestedYears.includes(year)) {comparable=false;break;}
      yearTotals.set(year,(yearTotals.get(year)||0)+Number(read(metricColIdx)));
    }
    if(comparable && requestedYears.every(year=>yearTotals.has(year))) {
      trendPoints=requestedYears.map(year=>({label:year,value:yearTotals.get(year)}));
      [trendFromLabel,trendToLabel]=requestedYears;
    } else {trendFromLabel=null;trendToLabel=null;}
  }

  if (isTimeSeriesCategory && trendPoints.length >= 2 && missingCount === 0 && trendEligible && (!nonadditive || comparableNonadditive)) {
    const valAwal = trendPoints[0].value;
    const valAkhir = trendPoints[trendPoints.length - 1].value;

    if (valAwal !== 0) {
      const delta = ((valAkhir - valAwal) / Math.abs(valAwal)) * 100;
      deltaPersen = delta.toFixed(1).replace(/\.0$/, '');
      if (delta > 0) arahTren = 'naik';
      else if (delta < 0) arahTren = 'turun';
    } else if (valAkhir !== 0) {
      // SUB-3 (MEDIUM-3): Δ% dari 0 tidak berhingga. Jangan biarkan kartu
      // jatuh ke label "Rata-Rata" yang tidak relevan; tandai dinamika dari
      // nol ("Baru") supaya arah tren tetap terbaca jujur.
      trenDariNol = true;
      arahTren = valAkhir > 0 ? 'naik' : 'turun';
    }
  }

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

/**
 * Hasilkan 3 rekomendasi pertanyaan lanjutan relevan berdasarkan konteks kueri (Zero-Token).
 */
export function buatRekomendasiPertanyaan(question = '', columns = [], rows = [], sql = '', options = {}) {
  if (Array.isArray(options.resultScopes) && options.resultScopes.length > 1) {
    return options.resultScopes.slice(0,3).map(scope =>
      buatRekomendasiPertanyaan(question,columns,rows,sql,{...options,resultScopes:undefined,resultScope:scope})[0]);
  }
  const metadata = options.columnMetadata || {};
  const scope = options.resultScope;
  const labels = Object.values(metadata).map(info => info.label || '').join(' ');
  const detectDomain = text => {
    const context = String(text).toLowerCase();
    return /pembelian/.test(context) ? 'pembelian'
      : /servis|bengkel|srvt_|\bwo\b|pendapatan jasa/.test(context) ? 'servis'
        : /sparepart|suku cadang|\bstok\b|invt_/.test(context) ? 'part'
          : /penjualan|omzet penjualan|untt_penjualan|unit|mobil/.test(context) ? 'penjualan' : null;
  };
  // A projected active-tab scope takes precedence over the parent question.
  const domain = scope?.domain || detectDomain(labels) || detectDomain(columns.join(' '))
    || detectDomain(question) || detectDomain(sql);
  let years;
  if (scope && Array.isArray(scope.periods)) {
    years = scope.periods;
  } else {
    // Legacy history has no scope object. Use calendar data, never numeric IDs
    // or the machine's current year. Raw SQL is optional and usually masked.
    const explicit = String(question).match(/\b20\d{2}\b/g) || [];
    const fromRows = columns.flatMap((column, index) =>
      isYearColumn(column) || metadata[column]?.period_unit === 'year'
        ? rows.map(row => Array.isArray(row) ? row[index] : row?.[column]) : []);
    const fromLabels = Object.values(metadata).flatMap(info => String(info.label || '').match(/\b20\d{2}\b/g) || []);
    years = explicit.length ? explicit : [...fromRows, ...fromLabels];
  }
  years = [...new Set(years.map(String).filter(year => /^20\d{2}$/.test(year)))].sort();
  const window = scope?.month_window;
  const monthRange = Array.isArray(window) && window.length === 2 && window.every(month => Number.isInteger(month) && month >= 1 && month <= 12)
    ? `${MONTH_NAMES[window[0] - 1]} sampai ${MONTH_NAMES[window[1] - 1]} ` : '';
  const period = scope?.all_periods ? 'untuk seluruh periode'
    : boundedPeriodPhrase(scope) ?? (years.length ? `untuk ${monthRange}${years.join(' dan ')}` : 'pada cakupan periode laporan ini');
  const target = domain === 'part' ? 'transaksi suku cadang' : domain === 'servis' ? 'servis'
    : domain ? `${domain} unit` : 'transaksi pada laporan ini';
  const dimension = domain === 'servis' ? 'jenis pekerjaan' : domain === 'part' ? 'suku cadang' : domain ? 'model kendaraan' : 'kelompok data';
  return [
    `Tampilkan rincian ${target} per bulan ${period}`,
    `Tampilkan rincian ${target} per ${dimension} ${period}`,
    `Tampilkan daftar transaksi ${target} ${period}`,
  ];
}
