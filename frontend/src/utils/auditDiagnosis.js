import { formatDurationMs } from './formatDuration.js';

const FANOUT_TAB_LABELS = {
  unit: 'Penjualan Mobil',
  service: 'Jasa Servis Bengkel',
  part: 'Suku Cadang',
  sub_servis: 'Servis Berkala 20.000 KM (seluruh periode)',
  sub_mobil: 'Penjualan Mobil',
};

const parseAuditFilter = (value) => {
  if (!value) return {};
  if (typeof value === 'object') return value;
  try {
    return JSON.parse(value);
  } catch {
    return {};
  }
};

const alasanVerifier = (reason) => {
  const value = String(reason || '');
  const depth = value.match(/^budget:depth\s+(\d+)$/i);
  if (depth) return `Batas kompleksitas query (kedalaman ${depth[1]})`;
  const missingDimension = value.match(/^intent:missing_dimension:([a-z_]+)$/i);
  if (missingDimension) {
    const labels = {
      month: 'bulan', day: 'hari', week: 'minggu', year: 'tahun',
      quarter: 'kuartal', semester: 'semester', model: 'model',
      customer: 'pelanggan', mechanic: 'mekanik', salesman: 'salesman',
      dealer: 'dealer/cabang', sparepart: 'suku cadang',
      service_advisor: 'service advisor',
    };
    const label = labels[missingDimension[1].toLowerCase()];
    return label
      ? `Kolom dimensi ${label} yang diminta tidak ada di hasil SQL`
      : 'Kolom dimensi yang diminta tidak ada di hasil SQL';
  }
  const ungroupedDimension = value.match(/^intent:dimension_not_grouped:([a-z_]+)$/i);
  if (ungroupedDimension) {
    const labels = {
      month: 'bulan', day: 'hari', week: 'minggu', year: 'tahun',
      quarter: 'kuartal', semester: 'semester', model: 'model',
      customer: 'pelanggan', mechanic: 'mekanik', salesman: 'salesman',
      dealer: 'dealer/cabang', sparepart: 'suku cadang',
      service_advisor: 'service advisor',
    };
    const label = labels[ungroupedDimension[1].toLowerCase()];
    return label
      ? `Metrik belum dikelompokkan per ${label}`
      : 'Metrik belum dikelompokkan sesuai dimensi yang diminta';
  }
  if (value === 'intent:requested_dimension_missing') {
    return 'Dimensi yang diwajibkan tidak tersedia; audit lama tidak menyimpan nama dimensinya';
  }
  const missingYear = value.match(/^intent:missing_year:(20\d{2})$/i);
  if (missingYear) return `Filter tahun ${missingYear[1]} tidak ditemukan di SQL`;
  if (value === 'intent:requested_period_missing') {
    return 'Filter periode yang diminta tidak ditemukan di SQL';
  }
  if (value === 'intent:requested_dimension_not_grouped') {
    return 'Metrik belum dikelompokkan berdasarkan dimensi yang diminta';
  }
  if (value === 'intent:requested_time_grain') {
    return 'Rincian waktu yang diminta belum ada di hasil SQL';
  }
  if (value === 'intent:kontrak domain') return 'SQL tidak sesuai kontrak laporan/domain';
  const objectName = value.match(/^whitelist:(tabel|kolom):(.+)$/i);
  if (objectName) return `${objectName[1]} di luar whitelist: ${objectName[2]}`;
  const feature = value.match(/^profil:(.+)$/i);
  if (feature) return `Fitur SQL tidak diizinkan profil: ${feature[1]}`;
  if (value === 'eksekusi') return 'Gagal pada tahap verifikasi/eksekusi';
  if (value === 'bentuk:aturan query') return 'Bentuk query tidak memenuhi aturan';
  if (value === 'explain:aturan query') return 'Query ditolak pada pemeriksaan EXPLAIN';
  return value;
};

const diagnosisTab = (tabId, failure, trace) => {
  const title = failure?.title || FANOUT_TAB_LABELS[tabId] || tabId;
  const counts = trace && Number.isFinite(Number(trace.rejected))
    ? `${Number(trace.rejected)} kandidat ditolak verifier, ${Number(trace.passed) || 0} lolos.`
    : '';
  const rawReasons = Array.isArray(trace?.reasons) ? trace.reasons : [];
  const reasons = [...new Set(rawReasons.map(alasanVerifier).filter(Boolean))];
  const kindDescriptions = {
    timeout: 'Waktu pemrosesan tab habis. Tahap yang mencapai batas waktu tidak tercatat.',
    verifier_rejected: 'Tidak ada query yang lolos verifier untuk tab ini.',
    provider_unavailable: 'Provider AI tidak tersedia saat tab diproses.',
    provider_access_denied: 'Provider AI menolak akses saat tab diproses.',
    query_error: 'Tab gagal menghasilkan hasil query yang tervalidasi.',
    empty_result: 'Query selesai, tetapi tidak mengembalikan baris data.',
    incomplete: 'Hasil tab tidak lengkap menurut kontrak laporan.',
  };

  let description = kindDescriptions[failure?.kind] || '';
  if (!description && Number(trace?.rejected) > 0 && Number(trace?.passed || 0) === 0) {
    description = 'Tidak ada query yang lolos verifier untuk tab ini.';
  }
  if (!description) description = 'Audit tidak menyimpan penyebab akhir tab ini.';
  if (counts) description = `${description} ${counts}`;
  const timing = failure?.timing_ms && typeof failure.timing_ms === 'object'
    ? failure.timing_ms
    : null;
  const timingSummary = timing
    ? Object.entries({
      total: 'total', provider: 'provider', verifier: 'verifier', sql: 'SQL',
    }).filter(([key]) => Number.isFinite(Number(timing[key])))
      .map(([key, label]) => `${label} ${formatDurationMs(timing[key])}`)
      .join(', ')
    : '';

  return { id: tabId, title, description, reasons, timingSummary };
};

export function diagnoseAuditError(errorMessage, auditLog = {}) {
  if (!errorMessage) return null;
  const lower = String(errorMessage).toLowerCase();
  const filter = parseAuditFilter(auditLog.ai_json_filter);
  const mode = String(filter.mode || '').toLowerCase();
  const isFanout = mode.includes('fanout') || lower.includes('fanout');
  const isPartial = lower.includes('hasil parsial') || lower.includes('sebagian laporan');

  if (filter.category === 'generation_error' || lower.includes('vannaoutputerror')
      || lower.includes('agent vanna tidak menghasilkan sql tervalidasi')) {
    return {
      type: 'Jawaban Vanna Belum Terbentuk',
      recommendation: 'Agent tidak menghasilkan hasil data tervalidasi atau respons percakapan yang sah. Periksa pemilihan tool dan jejak Agent Vanna.',
      severity: 'border-amber-200 bg-amber-50/70 text-amber-800',
      tabs: [],
      auditNote: 'Tidak adanya SQL bukan bukti bahwa verifier keamanan menolak query.',
    };
  }

  if (filter.result_quality === 'dimension_data_unavailable') {
    const dimensions = Array.isArray(filter.dimensions)
      ? filter.dimensions.map((dimension) => String(dimension).replaceAll('_', ' '))
      : [];
    const label = dimensions.length ? dimensions.join(', ') : 'yang diminta';
    return {
      type: 'Data Dimensi Tidak Tersedia',
      recommendation: `Data cabang tidak memiliki nilai terisi/terpetakan untuk ${label}. Kelompok kosong tidak disajikan sebagai rincian; periksa kelengkapan pemetaan data sumber.`,
      severity: 'border-amber-200 bg-amber-50/70 text-amber-800',
      tabs: [],
      auditNote: 'SQL dapat lolos verifier; kegagalan ini berasal dari cakupan data dimensi.',
    };
  }

  // A partial fanout message may mention verifier rejection, but it does not
  // mean the entire request was blocked. Classify this before generic keywords.
  if (isPartial) {
    const traces = filter.verifier_trace && typeof filter.verifier_trace === 'object'
      && !Array.isArray(filter.verifier_trace)
      ? filter.verifier_trace
      : {};
    const explicitFailures = Array.isArray(filter.tab_failures)
      ? filter.tab_failures.filter((failure) => failure && typeof failure === 'object' && failure.id != null)
      : [];
    const tabsSql = filter.tabs_sql && typeof filter.tabs_sql === 'object'
      && !Array.isArray(filter.tabs_sql) ? filter.tabs_sql : {};
    const successIds = new Set(Object.keys(tabsSql));
    const failuresById = new Map(explicitFailures.map((failure) => [String(failure.id), failure]));
    const failedIds = explicitFailures.length
      ? explicitFailures.map((failure) => String(failure.id))
      : Object.keys(traces).filter((id) => !successIds.has(id));
    const tabs = [...new Set(failedIds)].map((id) =>
      diagnosisTab(id, failuresById.get(id), traces[id] || failuresById.get(id)?.verifier));

    return {
      type: isFanout ? 'Hasil Fanout Parsial' : 'Hasil Parsial',
      recommendation: 'Sebagian laporan tidak memiliki hasil tervalidasi. Tab yang berhasil tetap tampil; rincian tab gagal ada di bawah.',
      severity: 'border-amber-200 bg-amber-50/70 text-amber-800',
      tabs,
      auditNote: explicitFailures.length
        ? ''
        : tabs.length
          ? 'Audit lama hanya menyimpan jejak verifier; penyebab akhir tab (misalnya timeout) tidak tercatat di baris ini.'
          : 'Log ini tidak menyimpan rincian kegagalan per tab.',
    };
  }

  let type = 'Kendala Sistem Umum';
  let recommendation = 'Periksa log trace internal untuk investigasi lebih lanjut.';
  let severity = 'border-rose-200 bg-rose-50/70 text-rose-800';

  if (lower.includes('429') || lower.includes('tpm') || lower.includes('rate limit') || lower.includes('quota')) {
    type = 'Batas Kecepatan / Token Provider Terlampaui';
    recommendation = 'Batas penggunaan provider AI tercapai. Periksa kuota dan konfigurasi provider.';
    severity = 'border-amber-200 bg-amber-50/70 text-amber-800';
  } else if (lower.includes('503') || lower.includes('service unavailable') || lower.includes('overloaded')) {
    type = 'Server AI Tidak Tersedia';
    recommendation = 'Provider AI sedang tidak tersedia. Periksa status provider atau coba kembali nanti.';
  } else if (lower.includes('canceling statement') || lower.includes('timeout')) {
    type = 'Waktu Query atau Pemrosesan Habis';
    recommendation = 'Periksa durasi tiap tahap dan log tenant untuk mengetahui apakah batas waktu terjadi di database atau saat pemrosesan AI.';
    severity = 'border-amber-200 bg-amber-50/70 text-amber-800';
  } else if (lower.includes('syntax error') || lower.includes('does not exist') || lower.includes('relation') || lower.includes('column')) {
    type = 'Kesalahan Skema Database / SQL';
    recommendation = 'Periksa kesesuaian tabel dan kolom query dengan skema tenant.';
  } else if (lower.includes('verifier') || lower.includes('ditolak')) {
    type = 'Diblokir oleh Verifier Keamanan';
    recommendation = 'Tidak ada hasil yang dijalankan karena query ditolak pada pemeriksaan keamanan. Lihat jejak verifier untuk gerbang dan alasannya.';
    severity = 'border-orange-200 bg-orange-50/70 text-orange-800';
  }

  return { type, recommendation, severity, tabs: [], auditNote: '' };
}
