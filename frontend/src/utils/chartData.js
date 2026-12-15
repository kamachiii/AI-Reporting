import { isKolomUang } from './smartInsights.js';
import { precisionSensitive } from './exactNumbers.js';
import { isMonthColumn, isYearColumn, periodLabelForRow, periodHeader } from './periodLabels.js';
import { buildPeriodSeries } from './periodSeries.js';
import { buildWidePeriodSeries } from './widePeriodSeries.js';

function numericChartValue(value) {
  if (value === null || value === undefined || typeof value === 'string' && value.trim() === '') return null;
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

/** Deteksi apakah hasil data kueri cocok untuk ditampilkan sebagai grafik (0 token). */
export function deteksiKecocokanGrafik(columns, rows, columnMetadata = {}, resultMetadata = {}) {
  if (!columns || !rows || rows.length === 0) return { cocok: false, shouldDefaultChart: false };
  const wide = buildWidePeriodSeries(columns, rows, columnMetadata, resultMetadata);
  if (wide) return wide;

  let categoryIdx = -1;
  const numericIndices = [];

  const monthColumn=c=>isMonthColumn(c) || columnMetadata[c]?.period_unit==='month';
  const yearColumn=c=>isYearColumn(c) || columnMetadata[c]?.period_unit==='year';
  const monthIndex = columns.findIndex(monthColumn);
  if (monthIndex >= 0) categoryIdx = monthIndex;
  else {
    const yearIndex=columns.findIndex(yearColumn);
    if(yearIndex>=0)categoryIdx=yearIndex;
  }
  if (categoryIdx === -1) {
    categoryIdx = columns.findIndex(column => columnMetadata[column]?.dimension_role === 'entity_name');
  }

  for (let i = 0; i < columns.length; i += 1) {
    if(columnMetadata[columns[i]]?.kind==='annotation')continue;
    const colName = String(columns[i]).toLowerCase();
    const sampleVal = rows[0]?.[i] !== undefined ? rows[0][i] : rows[0]?.[columns[i]];
    const isNum = typeof sampleVal === 'number' || (!Number.isNaN(Number(sampleVal)) && String(sampleVal).trim() !== '');

    const isPriorityCategory = columnMetadata[columns[i]]?.kind==='dimension' ||
      !['money','quantity'].includes(columnMetadata[columns[i]]?.kind) && /tahun|thn|year|bulan|bln|month|periode|cabang|branch|mekanik|mechanic|nama|kategori|category|tipe|model|jenis|tanggal|tgl|date|^(?:kode|id|code)(?:_|$)/i.test(colName);

    if (isPriorityCategory && categoryIdx === -1) {
      categoryIdx = i;
    } else if (isNum && !isPriorityCategory && typeof sampleVal!=='boolean') {
      numericIndices.push(i);
    } else if (!isNum && categoryIdx === -1) {
      categoryIdx = i;
    }
  }

  if (categoryIdx === -1 && columns.length > 1) {
    categoryIdx = 0;
  }

  if (numericIndices.length === 0) {
    for (let i = 0; i < columns.length; i += 1) {
      if (i !== categoryIdx && !monthColumn(columns[i]) && !yearColumn(columns[i]) && !['dimension','annotation'].includes(columnMetadata[columns[i]]?.kind)) {
        const sampleVal = rows[0]?.[i] !== undefined ? rows[0][i] : rows[0]?.[columns[i]];
        if (typeof sampleVal === 'number' || (!Number.isNaN(Number(sampleVal)) && String(sampleVal).trim() !== '')) {
          numericIndices.push(i);
        }
      }
    }
  }

  if (categoryIdx === -1 || numericIndices.length === 0) {
    return { cocok: false, shouldDefaultChart: false };
  }

  const categoryCol = columns[categoryIdx];
  if (numericIndices.some(index => rows.some(row => precisionSensitive(Array.isArray(row) ? row[index] : row?.[columns[index]])))) {
    return { cocok:false, shouldDefaultChart:false, reason:'Grafik belum mendukung angka berpresisi tinggi tanpa pembulatan. Angka lengkap tersedia di tabel dan Excel.' };
  }
  const valueCols = numericIndices.map((idx) => columns[idx]);
  const isTimeSeries = monthColumn(categoryCol) || yearColumn(categoryCol) || /tahun|thn|year|bulan|bln|month|periode|quarter|semester|tanggal|tgl|date/i.test(categoryCol);
  const hasCurrencyCol = valueCols.some((c) => columnMetadata[c]?.kind
    ? columnMetadata[c].kind === 'money' : isKolomUang(c));
  const moneyCols = valueCols.filter((c) => columnMetadata[c]?.kind
    ? columnMetadata[c].kind === 'money' : isKolomUang(c));
  const mixedUnits = moneyCols.length > 0 && moneyCols.length < valueCols.length;

  const dimensionIndices=columns.map((_,i)=>i).filter(i=>i!==categoryIdx && !numericIndices.includes(i)
    && !yearColumn(columns[i]) && columnMetadata[columns[i]]?.kind!=='annotation'
    && rows.some(row=>typeof (Array.isArray(row)?row[i]:row?.[columns[i]])!=='boolean'));
  if (monthColumn(categoryCol) && dimensionIndices.length) {
    const metricMetadata=Object.fromEntries(numericIndices.map(i=>[columns[i],{...columnMetadata[columns[i]],kind:columnMetadata[columns[i]]?.kind || (isKolomUang(columns[i])?'money':'quantity')} ]));
    const pivot=buildPeriodSeries({columns,rows,metadata:{...columnMetadata,...metricMetadata},resultMetadata,
      monthIndex:categoryIdx,yearIndex:columns.findIndex(yearColumn),metricIndices:numericIndices,dimensionIndices});
    return {...pivot,hasCurrencyCol,mixedUnits,moneyCols:pivot.series?.filter(s=>s.kind==='money').map(s=>s.key) || []};
  }

  const chartData = rows.slice(0, 50).map((r) => {
    const cells = Array.isArray(r) ? r : columns.map((column) => r?.[column]);
    let catVal = cells[categoryIdx] ?? '';
    // Ringkas format tanggal ISO menjadi YYYY-MM-DD
    if (typeof catVal === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(catVal)) {
      catVal = catVal.substring(0, 10);
    }
    /** @type {Record<string, any>} */
    const obj = { [categoryCol]: periodLabelForRow(columns, r, categoryIdx,columnMetadata) ?? String(catVal) };
    numericIndices.forEach((numIdx) => {
      const colName = columns[numIdx];
      obj[colName] = numericChartValue(cells[numIdx]);
    });
    return obj;
  });

  // Otomatis buka grafik jika time-series atau komparasi kategori (2 - 50 data points)
  const shouldDefaultChart = Boolean(
    rows.length > 1 &&
    rows.length <= 50 &&
    numericIndices.length > 0 &&
    (isTimeSeries || rows.length >= 3)
  );

  const title = isTimeSeries
    ? `Dinamika Tren Berdasarkan ${(columnMetadata[categoryCol]?.label ?? periodHeader(categoryCol) ?? categoryCol.replace(/_/g, ' '))}`
    : `Grafik Perbandingan ${valueCols[0]?.replace(/_/g, ' ') || 'Data'}`;

  const otherDimensions=columns.filter((c,i)=>i!==categoryIdx && !numericIndices.includes(i)
    && columnMetadata[c]?.kind!=='annotation'
    && rows.some(row=>typeof (Array.isArray(row)?row[i]:row?.[c])!=='boolean'));
  // A year + entity result is a comparison of entities across annual series,
  // not a line connecting unrelated entities with the same x-axis label.
  const entity=otherDimensions.find(c=>columnMetadata[c]?.dimension_role==='entity_name')
    || otherDimensions.find(c=>!monthColumn(c) && !yearColumn(c));
  if (entity && yearColumn(categoryCol)) {
    const entityIndex=columns.indexOf(entity);
    const years=[...new Set(rows.map(r=>Array.isArray(r)?r[categoryIdx]:r?.[categoryCol]))].sort((a,b)=>Number(a)-Number(b));
    const series=years.flatMap(year=>valueCols.map((metric,index)=>({key:`series_${year}_${index}`,metric,year,label:`${columnMetadata[metric]?.label || metric.replace(/_/g,' ')} ${year}`,kind:columnMetadata[metric]?.kind || (isKolomUang(metric)?'money':'quantity')})));
    const grouped=new Map();
    for (const row of rows) {
      const cells=Array.isArray(row)?row:columns.map(c=>row?.[c]);
      const label=String(cells[entityIndex]??'Tidak terpetakan');
      const item=grouped.get(label) || {[entity]:label};
      for (const s of series) if (String(s.year)===String(cells[categoryIdx])) {
        const value=cells[columns.indexOf(s.metric)];
        if (item[s.key]!==undefined) return {cocok:false,shouldDefaultChart:false,reason:'Lebih dari satu kelompok memiliki label yang sama. Lihat tabel untuk seluruh dimensi.'};
        item[s.key]=numericChartValue(value);
      }
      grouped.set(label,item);
    }
    return {cocok:true,shouldDefaultChart:grouped.size<=50,isTimeSeries:false,hasCurrencyCol,mixedUnits,
      categoryCol:entity,valueCols:series.map(s=>s.key),moneyCols:series.filter(s=>s.kind==='money').map(s=>s.key),series,
      chartData:[...grouped.values()],title:`Perbandingan ${entity.replace(/_/g,' ')} per Tahun`};
  }
  if (otherDimensions.some(c=>!yearColumn(c)) && new Set(chartData.map(r=>r[categoryCol])).size<chartData.length) {
    return {cocok:false,shouldDefaultChart:false,reason:'Hasil memiliki beberapa dimensi per periode. Lihat tabel untuk seluruh kelompok.'};
  }
  return {
    cocok: true,
    shouldDefaultChart,
    isTimeSeries,
    hasCurrencyCol,
    moneyCols,
    mixedUnits,
    categoryCol,
    valueCols,
    chartData,
    chartTruncated:rows.length>50,
    sourceRowCount:rows.length,
    title,
  };
}
