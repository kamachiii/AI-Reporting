// Rekomendasi pertanyaan lanjutan Smart Insights (tanpa model).

import { isYearColumn, MONTH_NAMES } from './periodLabels.js';
import { boundedPeriodPhrase } from './periodScope.js';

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
