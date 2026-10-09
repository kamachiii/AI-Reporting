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

export function debugVerifierChat(error) {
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
  const status = error?.response?.status;
  const detail = error?.response?.data?.detail;
  if (!status) {
    return 'Tidak dapat terhubung ke server. Periksa koneksi lalu coba lagi.';
  }
  if (status === 422) {
    if (Array.isArray(detail)) {
      const sebab = detail.map((d) => d.msg || d.reason || JSON.stringify(d)).join(', ');
      return 'Pertanyaan ini tidak dapat dijawab otomatis (' + sebab + '). '
        + 'Coba ubah kalimat pertanyaan.';
    }
    if (detail && typeof detail === 'object') {
      // HIGH-5: pakai pesan humanized dari backend. JANGAN susun ulang dari
      // gate/reason mentah (jargon teknis 3 lapis).
      if (typeof detail.message === 'string' && detail.message.trim()) {
        return detail.message;
      }
      return 'Pertanyaan ini belum bisa dijawab otomatis. '
        + 'Coba ubah kalimat pertanyaan atau sebut metrik lain.';
    }
    if (typeof detail === 'string' && detail.trim()) {
      return 'Pertanyaan ini tidak dapat dijawab otomatis (' + detail + '). '
        + 'Coba ubah kalimat pertanyaan.';
    }
    return 'Pertanyaan ini belum bisa dijawab otomatis. '
      + 'Coba ubah kalimat pertanyaan atau sebut metrik lain.';
  }
  if (status === 502) {
    return 'AI gagal menyusun rencana — coba ulangi atau ubah kalimat pertanyaan.';
  }
  if (status === 503) {
    if (typeof detail === 'string' && detail.includes('Database tenant')) {
      return 'Database cabang sedang tidak tersedia — coba lagi nanti.';
    }
    if (typeof detail === 'string' && detail.includes('Akses provider AI ditolak')) {
      return 'Layanan AI menolak akses. Minta admin memeriksa izin akun API.';
    }
    if (typeof detail === 'string' && detail.includes('gangguan sementara')) {
      return detail;
    }
    return 'AI belum dikonfigurasi — hubungi admin.';
  }
  if (status === 504) {
    if (typeof detail === 'string' && (detail.startsWith('Permintaan melebihi batas waktu keseluruhan')
        || detail === 'Permintaan melewati batas waktu chat. Koneksi dihentikan.')) return detail;
    return 'Query terlalu lama — persempit pertanyaan.';
  }
  if (status === 429) {
    return typeof detail === 'string' ? detail : 'Terlalu sering, tunggu sebentar.';
  }
  if (status === 403) {
    return typeof detail === 'string' ? detail : 'Anda tidak punya akses ke cabang ini.';
  }
  if (status === 409) {
    return typeof detail === 'string' ? detail : 'Cabang belum siap — hubungi administrator.';
  }
  return 'Maaf, terjadi kesalahan saat memproses pertanyaan. Silakan coba lagi.';
}

export function kategoriErrorChat(error) {
  const status = error?.response?.status;
  const detail = error?.response?.data?.detail;
  if (status === 503 && typeof detail === 'string'
      && detail.includes('Akses provider AI ditolak')) return 'provider';
  if (status === 422) return 'verifier';
  return 'general';
}
