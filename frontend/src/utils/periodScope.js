import { MONTH_NAMES } from './periodLabels.js';

const DAY_MS = 86400000;

function isoDay(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const parsed = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value ? parsed : null;
}

function labelRange(bounds) {
  const start = isoDay(bounds?.start);
  const end = isoDay(bounds?.end_exclusive);
  if (!start || !end || end <= start) return null;
  const last = new Date(end.getTime() - DAY_MS);
  const month = value => `${MONTH_NAMES[value.getUTCMonth()]} ${value.getUTCFullYear()}`;
  const day = value => `${value.getUTCDate()} ${month(value)}`;
  if (start.getUTCDate() === 1 && end.getUTCDate() === 1) {
    if (start.getUTCMonth() === 0 && end.getUTCMonth() === 0 && end.getUTCFullYear() === start.getUTCFullYear() + 1) {
      return String(start.getUTCFullYear());
    }
    if (start.getUTCFullYear() === last.getUTCFullYear()) {
      return start.getUTCMonth() === last.getUTCMonth() ? month(start)
        : `${MONTH_NAMES[start.getUTCMonth()]} sampai ${month(last)}`;
    }
    return `${month(start)} sampai ${month(last)}`;
  }
  return start.getTime() === last.getTime() ? day(start) : `${day(start)} sampai ${day(last)}`;
}

/** null means no bounded metadata. An invalid range keeps a reference to the
 * original scope rather than inventing an expanded year from partial metadata. */
export function boundedPeriodPhrase(scope) {
  if (!scope || scope.all_periods) return null;
  if (scope.calendar_precision === 'unavailable') return 'pada cakupan periode laporan ini';
  const hasRanges = Object.hasOwn(scope, 'date_ranges');
  if (!hasRanges && !Object.hasOwn(scope, 'date_range')) return null;
  const ranges = hasRanges ? scope.date_ranges : [scope.date_range];
  if (!Array.isArray(ranges) || !ranges.length) return 'pada cakupan periode laporan ini';
  const labels = ranges.map(labelRange);
  if (labels.some(label => !label)) return 'pada cakupan periode laporan ini';
  return `untuk ${[...new Set(labels)].join(' dan ')}`;
}
