import { formatPeriodLabel, periodSortKey } from './periodLabels.js';

const cell = (row, columns, index) => Array.isArray(row) ? row[index] : row?.[columns[index]];
const label = value => value === null || value === undefined ? 'NULL' : String(value).trim() || '(kosong)';
const keyColumn = (name, metadata) => metadata[name]?.dimension_role === 'entity_key' || /(^|_)(kode|id|code|key)(_|$)/i.test(name);
const refused = reason => ({ cocok:false, shouldDefaultChart:false, reason });

/** One input row becomes one period/series cell. Never aggregate or fill missing cells. */
export function buildPeriodSeries({ columns, rows, metadata, resultMetadata, monthIndex, yearIndex, metricIndices, dimensionIndices }) {
  const declaredYears = [...new Set((resultMetadata?.periods || resultMetadata?.scope?.periods || []).map(String))].filter(y=>/^\d{4}$/.test(y));
  const fallbackYear = declaredYears.length === 1 ? declaredYears[0] : null;
  const entities = new Map();
  const periods = new Map();
  const visibleDimensions = dimensionIndices.filter(i=>!keyColumn(columns[i],metadata));
  const labelIndices = visibleDimensions.length ? visibleDimensions : dimensionIndices;

  for (const row of rows) {
    const month = cell(row,columns,monthIndex);
    const explicitYear = yearIndex >= 0 ? cell(row,columns,yearIndex) : null;
    const embeddedYear = String(month ?? '').match(/^(\d{4})-\d{2}/)?.[1]
      || String(month ?? '').match(/\b(\d{4})$/)?.[1];
    if (explicitYear != null && embeddedYear && String(explicitYear) !== embeddedYear) return refused('Tahun dan bulan pada hasil tidak konsisten. Lihat tabel untuk data asli.');
    const year = explicitYear ?? embeddedYear ?? fallbackYear;
    if (!/^\d{4}$/.test(String(year))) return refused('Tahun untuk setiap bulan belum dapat ditentukan. Tabel tetap menampilkan seluruh hasil.');
    const periodLabel = formatPeriodLabel(month,'month',year);
    const order = periodSortKey(month,'month',year);
    if (!periodLabel || !order) return refused('Periode pada hasil belum dapat dipetakan dengan pasti. Lihat tabel untuk data asli.');
    const periodKey = `${year}-${String(order % 12 || 12).padStart(2,'0')}`;
    const entityIdentity = JSON.stringify(dimensionIndices.map(i=>cell(row,columns,i) ?? null));
    if (!entities.has(entityIdentity)) entities.set(entityIdentity,{
      identity:entityIdentity, index:entities.size,
      entityLabel:labelIndices.map(i=>label(cell(row,columns,i))).join(' · '),
      identityLabel:dimensionIndices.map(i=>label(cell(row,columns,i))).join(' · '),
    });
    const entity = entities.get(entityIdentity);
    const point = periods.get(periodKey) || { _periodKey:periodKey, _periodLabel:periodLabel, _order:order, _cellStatus:{} };
    for (const index of metricIndices) {
      const seriesKey = `series_${entity.index}_${index}`;
      if (Object.hasOwn(point._cellStatus,seriesKey)) return refused('Lebih dari satu baris memiliki periode dan identitas kelompok yang sama. Grafik tidak menjumlahkannya; seluruh baris tersedia di tabel.');
      const value = cell(row,columns,index);
      if (value === null || value === undefined || typeof value === 'string' && !value.trim()) {
        point[seriesKey] = null;
        point._cellStatus[seriesKey] = 'null';
      } else {
        const numeric = Number(value);
        if (!Number.isFinite(numeric)) return refused('Nilai metrik belum dapat digambarkan sebagai angka. Lihat tabel untuk nilai asli.');
        point[seriesKey] = numeric;
        point._cellStatus[seriesKey] = 'value';
      }
    }
    periods.set(periodKey,point);
  }
  const nameCounts = new Map();
  for (const entity of entities.values()) nameCounts.set(entity.entityLabel,(nameCounts.get(entity.entityLabel)||0)+1);
  const resolvedLabels = [...entities.values()].map(entity=>nameCounts.get(entity.entityLabel)>1 ? entity.identityLabel : entity.entityLabel);
  if (new Set(resolvedLabels).size !== entities.size) return refused('Identitas kelompok berbeda memiliki label yang sama. Tabel mempertahankan seluruh nilai asli; grafik memerlukan label pembeda.');
  const series = [...entities.values()].flatMap(entity=>metricIndices.map(index=>{
    const metric = columns[index];
    const entityLabel = nameCounts.get(entity.entityLabel)>1 ? entity.identityLabel : entity.entityLabel;
    return { key:`series_${entity.index}_${index}`, entityKey:entity.identity, entityLabel, metric,
      label:entityLabel+(metricIndices.length>1 ? ` · ${metadata[metric]?.label || metric.replace(/_/g,' ')}` : ''),
      kind:metadata[metric]?.kind || 'quantity' };
  }));
  // Calendar slots are presentation only. No values or source rows are invented.
  // Without these gaps, a category axis would join December directly to February.
  const ordered = [...periods.values()].sort((a,b)=>a._order-b._order);
  const first = ordered[0]?._order;
  const last = ordered.at(-1)?._order;
  if (last-first > 2400) return refused('Rentang grafik melebihi 200 tahun. Seluruh hasil tetap tersedia di tabel dan Excel.');
  for (let order=first;order<=last;order++) {
    const year=Math.floor((order-1)/12);
    const month=(order-1)%12+1;
    const key=`${year}-${String(month).padStart(2,'0')}`;
    if (!periods.has(key)) periods.set(key,{_periodKey:key,_periodLabel:formatPeriodLabel(month,'month',year),_order:order,_cellStatus:{}});
  }
  const entityColumn = labelIndices.map(i=>metadata[columns[i]]?.label || columns[i].replace(/_/g,' ')).join(' / ');
  return { cocok:true, shouldDefaultChart:true, periodSeries:true, isTimeSeries:true,
    categoryCol:'_periodLabel', chartData:[...periods.values()].sort((a,b)=>a._order-b._order),
    valueCols:series.map(s=>s.key), series, entityColumn, entityCount:entities.size,
    sourceRowCount:rows.length, chartTruncated:false,
    ranking:resultMetadata?.ranking || null,
    title:`Tren ${entityColumn} per Bulan`,
    missingNote:'Celah berarti tidak ada baris pada hasil, bukan transaksi nol.'+(resultMetadata?.ranking?.count ? ' Kelompok bisa berada di luar cakupan ranking.' : '')+' NULL ditampilkan terpisah.' };
}

export const DEFAULT_VISIBLE_ENTITIES = 8;
export const MAX_VISIBLE_ENTITIES = 20;

export function selectPeriodSeries(config, entityKeys) {
  const keys = new Set(entityKeys);
  const series = config.series.filter(s=>keys.has(s.entityKey));
  return { ...config, series, valueCols:series.map(s=>s.key),
    moneyCols:series.filter(s=>s.kind==='money').map(s=>s.key),
    hasCurrencyCol:series.some(s=>s.kind==='money'),
    mixedUnits:series.some(s=>s.kind==='money') && series.some(s=>s.kind!=='money') };
}
