import { buildPeriodSeries } from './periodSeries.js';
import { isYearColumn } from './periodLabels.js';
import { precisionSensitive } from './exactNumbers.js';

const cell = (row, columns, name) => Array.isArray(row) ? row[columns.indexOf(name)] : row?.[name];

/** Reshape proven conditional-month columns for charts only. Source stays intact. */
export function buildWidePeriodSeries(columns, rows, metadata, resultMetadata) {
  const pivots = columns.filter(name => metadata[name]?.period_pivot);
  if (pivots.length < 2) return null;
  if (pivots.some(name => rows.some(row => precisionSensitive(cell(row, columns, name))))) {
    return { cocok: false, shouldDefaultChart: false,
      reason: 'Grafik belum mendukung angka berpresisi tinggi tanpa pembulatan. Angka lengkap tersedia di tabel dan Excel.' };
  }
  const year = columns.find(name => metadata[name]?.period_unit === 'year' || isYearColumn(name));
  const dimensions = columns.filter(name => metadata[name]?.kind === 'dimension' && name !== year && !metadata[name]?.period_unit);
  if (!dimensions.length) return null;
  const groups = new Map();
  const metricInfo = new Map();
  for (const name of pivots) {
    const pivot = metadata[name].period_pivot;
    if (!Number.isInteger(pivot.month) || pivot.month < 1 || pivot.month > 12 || !pivot.metric_key) return null;
    const key = `${pivot.year ?? ''}:${pivot.month}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(name);
    metricInfo.set(pivot.metric_key, { ...metadata[name], period_pivot: undefined });
  }
  const metrics = [...metricInfo.keys()];
  const longColumns = [...dimensions, '_year', '_month', ...metrics];
  const longRows = [];
  for (const row of rows) {
    for (const monthColumns of groups.values()) {
      const first = metadata[monthColumns[0]].period_pivot;
      const record = new Map();
      for (const name of monthColumns) {
        const pivot = metadata[name].period_pivot;
        if (record.has(pivot.metric_key)) return { cocok: false, shouldDefaultChart: false,
          reason: 'Dua kolom memetakan metrik dan bulan yang sama. Grafik tidak menggabungkannya; lihat tabel.' };
        record.set(pivot.metric_key, cell(row, columns, name));
      }
      longRows.push([...dimensions.map(name => cell(row, columns, name)),
        first.year ?? (year ? cell(row, columns, year) : null), first.month,
        ...metrics.map(metric => record.has(metric) ? record.get(metric) : null)]);
    }
  }
  const info = { ...Object.fromEntries(dimensions.map(name => [name, metadata[name]])),
    ...Object.fromEntries(metricInfo), _year: { kind: 'dimension', period_unit: 'year' },
    _month: { kind: 'dimension', period_unit: 'month' } };
  const chart = buildPeriodSeries({ columns: longColumns, rows: longRows, metadata: info, resultMetadata,
    monthIndex: dimensions.length + 1, yearIndex: dimensions.length,
    metricIndices: metrics.map((_, index) => dimensions.length + 2 + index),
    dimensionIndices: dimensions.map((_, index) => index) });
  const omitted = columns.filter(name => !pivots.includes(name) && !dimensions.includes(name) && name !== year);
  return { ...chart, sourceRowCount: rows.length, widePeriodMatrix: true,
    omittedColumns: omitted, moneyCols: chart.series?.filter(series => series.kind === 'money').map(series => series.key) || [],
    hasCurrencyCol: chart.series?.some(series => series.kind === 'money') || false,
    missingNote: `${chart.missingNote || ''}${omitted.length ? ` Kolom non-bulanan (${omitted.join(', ')}) tetap tersedia di tabel dan Excel; tidak dijumlahkan lagi dalam grafik bulanan.` : ''}` };
}
