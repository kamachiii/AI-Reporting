/**
 * Pesan error API -> kalimat Indonesia ramah per kode status.
 *
 * Bentuk `detail` mengikuti routers/chat.py:
 *  - string untuk sebagian besar kode;
 *  - objek {message, debug_detail:{gate, reason}, gate, reason} khusus 422
 *    dari verifier (VerifierDitolak / SqlGuardError).
 *
 * HIGH-5 (T-2): `message` dari backend sudah humanized (bahasa awam + saran
 * konkret). gate/reason mentah TIDAK boleh dirender ke user — hanya tersedia
 * lewat tombol "Detail Teknis" (debugVerifierChat) atau admin panel.
 * Fungsi murni (tanpa React) supaya bisa diuji `node --test`.
 */

export function failureChat(error) {
  const data=error?.response?.data;
  const failure=data?.failure || data?.detail?.failure;
  return failure && typeof failure==='object' && typeof failure.code==='string' ? failure : null;
}

// Pesan yang dilempar layanan stream bila aliran ditutup server tanpa event `selesai`.
const PESAN_ALIRAN_TANPA_AKHIR = 'stream berakhir tanpa jawaban akhir';

/**
 * Apakah galat stream menandakan koneksi yang SEMPAT tersambung lalu terputus sebelum jawaban selesai (bukan
 * "tidak dapat terhubung"). Layanan stream tidak menandainya, jadi dikenali dari galatnya: aliran berakhir tanpa
 * jawaban akhir, event berisi JSON rusak (SyntaxError), atau galat tanpa respons HTTP setelah sudah ada event yang
 * diterima (`adaEvent`). Galat tanpa respons dan tanpa event tetap dibaca sebagai tidak dapat terhubung.
 */
export function aliranPutusSebelumSelesai(error, adaEvent) {
  if (!error || typeof error !== 'object' || error.response || error.name === 'AbortError') return false;
  if (error.message === PESAN_ALIRAN_TANPA_AKHIR || error instanceof SyntaxError) return true;
  return Boolean(adaEvent);
}

export function failureHeading(failure) {
  return ({token_quota_exhausted:'Kuota Token Cabang Habis',access_denied:'Akses Data Ditolak',query_cost_exceeded:'Estimasi Beban Melebihi Batas',
    query_rows_estimate_exceeded:'Estimasi Baris Melebihi Batas',query_timeout:'Waktu Eksekusi Query Habis',
    sql_invalid:'Query AI Tidak Valid',sql_parser_unsupported:'Bentuk Query Belum Didukung Pemeriksa',
    preflight_unavailable:'Pemeriksaan Awal Belum Tersedia',provider_failure:'Layanan AI Bermasalah',
    request_timeout:'Waktu Pemrosesan Permintaan Habis',partial_result:'Hasil Parsial',
    cleanup_failed:'Pembersihan Proses Belum Terjamin',query_row_limit_exceeded:'Batas Baris Tampilan Terlampaui',
    schema_reference_unresolved:'Rujukan Skema Belum Cocok',source_schema_stale:'Skema Sumber Data Perlu Disegarkan',
    query_check_failed:'Pemeriksaan Query Gagal',generation_failure:'Jawaban AI Gagal Disusun',
    request_cancelled:'Permintaan Dibatalkan',branch_scope_read_failed:'Cakupan Cabang Gagal Dibaca'})[failure?.code] || 'Permintaan Belum Selesai';
}

export function debugVerifierChat(error) {
  const failure=failureChat(error);
  if(failure)return failure.admin_detail || null;
  const detail = error?.response?.data?.detail;
  if (!detail || typeof detail !== 'object' || Array.isArray(detail)) return null;
  const dbg = detail.debug_detail;
  if (dbg && typeof dbg === 'object') {
    return { gate: dbg.gate ?? null, reason: dbg.reason ?? null };
  }
  // Kompatibilitas payload lama (sebelum debug_detail ada).
  if ('gate' in detail || 'reason' in detail) {
    return { gate: detail.gate ?? null, reason: detail.reason ?? null };
  }
  return null;
}

export function pesanErrorChat(error) {
  const failure=failureChat(error);
  if(failure?.safe_reason)return failure.safe_reason;
  const status = error?.response?.status;
  const detail = error?.response?.data?.detail;
  if (!status && error?.putusSebelumSelesai === true) {
    return 'Jawaban terputus sebelum selesai. Periksa koneksi, lalu kirim ulang pertanyaan Anda.';
  }
  if (!status) {
    return 'Tidak dapat terhubung ke server. Periksa koneksi lalu coba lagi.';
  }
  if (status === 422) {
    if (detail && typeof detail==='object' && !Array.isArray(detail) && typeof detail.message==='string') return detail.message;
    return 'Permintaan belum dapat diproses. Detail penyebab belum tersedia pada respons ini.';
  }
  if (status === 502) return 'AI belum berhasil menyelesaikan permintaan. Silakan coba lagi.';
  if (status === 503) {
    if (typeof detail === 'string' && detail.includes('Database tenant')) {
      return 'Database cabang sedang tidak tersedia. Coba lagi nanti.';
    }
    if (typeof detail === 'string' && detail.includes('Akses provider AI ditolak')) {
      return 'Layanan AI menolak akses. Minta admin memeriksa izin akun API.';
    }
    if (typeof detail === 'string' && detail.includes('gangguan sementara')) {
      return detail;
    }
    return 'AI belum dikonfigurasi. Hubungi admin.';
  }
  if (status === 504) {
    if (typeof detail === 'string' && (detail.startsWith('Permintaan melebihi batas waktu keseluruhan')
        || detail === 'Permintaan melewati batas waktu chat. Koneksi dihentikan.')) return detail;
    return 'Pemrosesan melewati batas waktu; tahap yang mencapai batas belum tercatat.';
  }
  if (status === 429) {
    return typeof detail === 'string' ? detail : 'Terlalu sering, tunggu sebentar.';
  }
  if (status === 403) {
    return typeof detail === 'string' ? detail : 'Anda tidak punya akses ke cabang ini.';
  }
  if (status === 409) {
    return typeof detail === 'string' ? detail : 'Cabang belum siap. Hubungi administrator.';
  }
  return 'Maaf, terjadi kesalahan saat memproses pertanyaan. Silakan coba lagi.';
}

export function kategoriErrorChat(error) {
  return failureChat(error)?.code || 'general';
}
