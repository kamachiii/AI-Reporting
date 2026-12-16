/** Presentation only: never replace the source values used for metrics or sorting. */
export const MONTH_NAMES = Object.freeze([
  'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
  'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember',
]);
const MONTH_COLUMNS = new Set([
  'bulan', 'month', 'bln', 'periode_bulan', 'month_period', 'bulan_tahun',
  'tahun_bulan', 'year_month', 'bulan_servis', 'bulan_penjualan', 'nama_bulan', 'month_name',
]);
const YEAR_COLUMNS = new Set(['tahun', 'year', 'thn']);
const ENGLISH_MONTHS = [
  'january', 'february', 'march', 'april', 'may', 'june',
  'july', 'august', 'september', 'october', 'november', 'december',
];
const columnKey = (column) => String(column ?? '').trim().toLowerCase();
export const isMonthColumn = (column) => MONTH_COLUMNS.has(columnKey(column));
export const isYearColumn = (column) => YEAR_COLUMNS.has(columnKey(column));
export function periodHeader(column) {
  if (isMonthColumn(column)) return 'Bulan';
  if (isYearColumn(column)) return 'Tahun';
  return null;
}

function monthParts(value) {
  if (value === null || value === undefined || typeof value === 'boolean') return null;
  const text = String(value).trim();
  if (/^\d{1,2}(?:\.0+)?$/.test(text)) {
    const month = Number(text);
    return month >= 1 && month <= 12 ? { month } : null;
  }
  // Read calendar fields directly. Timezone conversion can change the month.
  const iso = text.match(/^(\d{4})-(\d{2})(?:-(\d{2})(?:[T ].*)?)?$/);
  if (iso && Number(iso[2]) >= 1 && Number(iso[2]) <= 12) {
    const day = Number(iso[3] ?? 1);
    const lastDay = new Date(Date.UTC(Number(iso[1]), Number(iso[2]), 0)).getUTCDate();
    if (day < 1 || day > lastDay) return null;
    return { month: Number(iso[2]), year: iso[1] };
  }
  const named = text.match(/^([A-Za-z]+)\.?\s*(\d{4})?$/);
  if (!named) return null;
  const token = named[1].toLowerCase();
  const index = MONTH_NAMES.findIndex((name, i) => [name.toLowerCase(), name.slice(0, 3).toLowerCase(),
    ENGLISH_MONTHS[i], ENGLISH_MONTHS[i].slice(0, 3)].includes(token));
  return index === -1 ? null : { month: index + 1, year: named[2] };
}

/** @param {string|number|null} [year] */
export function formatPeriodLabel(value, column, year = null) {
  if (isYearColumn(column) && /^\d{4}$/.test(String(value))) return String(value);
  if (!isMonthColumn(column)) return null;
  const parts = monthParts(value);
  if (!parts) return null;
  const labelYear = parts.year ?? (/^\d{4}$/.test(String(year)) ? String(year) : null);
  return `${MONTH_NAMES[parts.month - 1]}${labelYear ? ` ${labelYear}` : ''}`;
}

export function periodLabelForRow(columns, row, index, columnMetadata = {}) {
  const value = Array.isArray(row) ? row[index] : row?.[columns[index]];
  const yearIndex = columns.findIndex(column=>isYearColumn(column) || columnMetadata[column]?.period_unit==='year');
  const year = yearIndex < 0 ? null : (Array.isArray(row) ? row[yearIndex] : row?.[columns[yearIndex]]);
  const unit=columnMetadata[columns[index]]?.period_unit;
  return formatPeriodLabel(value, unit==='month'?'month':unit==='year'?'year':columns[index], year);
}

export function periodSortKey(value, column, year = null) {
  if (!isMonthColumn(column)) return null;
  const parts = monthParts(value);
  if (!parts) return null;
  return Number(parts.year ?? (/^\d{4}$/.test(String(year)) ? year : 0)) * 12 + parts.month;
}
