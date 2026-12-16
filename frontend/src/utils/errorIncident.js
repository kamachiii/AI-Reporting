import { failureHeading } from './errorChat.js';

const CADANGAN_KODE = 'Permintaan Belum Selesai';

// Judul insiden dari kode sebabnya, supaya kartu-kartu di daftar bisa dibedakan sekilas.
// Kode yang belum punya label dibaca apa adanya (garis bawah jadi spasi).
export function judulInsiden(incident) {
  // Insiden istilah tanpa definisi menyimpan dasar pilihan (quantity/money) di reason_code, bukan kode galat.
  if (incident?.category === 'missing_definition') return 'Istilah Belum Didefinisikan';
  const kode = String(incident?.reason_code || incident?.code || '').trim();
  if (kode) {
    const dikenal = failureHeading({ code: kode });
    if (dikenal !== CADANGAN_KODE) return dikenal;
    const teks = kode.replace(/[_.-]+/g, ' ').trim();
    if (teks) return teks.charAt(0).toUpperCase() + teks.slice(1);
  }
  return incident?.summary || 'Kegagalan aplikasi';
}

// Ringkasan bawaan backend untuk kategori yang tidak dikenal; tidak menambah informasi di kartu.
export const RINGKASAN_UMUM = 'Kegagalan aplikasi perlu ditinjau.';

const KE = {
  ai: { path: 'ai-config', label: 'Buka Penyedia & Model AI' },
  kuota: { path: 'kuota-ai', label: 'Buka Kuota & Langganan AI' },
  role: { path: 'role-perusahaan', label: 'Buka Role Perusahaan' },
  kb: { path: 'basis-pengetahuan', label: 'Buka Knowledge Base' },
  katalog: { path: 'katalog-data', label: 'Buka Katalog Data' },
  database: { path: 'database-tenant', label: 'Buka Database & Tenant' },
};

const QUERY_SALAH = {
  teks: 'AI menyusun query yang tidak lolos pemeriksaan. Bila berulang untuk pertanyaan sejenis, lengkapi definisi istilah atau contoh SQL-nya di Knowledge Base.',
  ke: KE.kb,
};
const QUERY_BERAT = {
  teks: 'Query terlalu berat untuk database cabang. Lihat pertanyaannya di log audit; biasanya perlu dipersempit (periode atau cabang).',
};

const LANGKAH = {
  provider_failure: { teks: 'Penyedia AI menolak atau tidak menjawab. Periksa kunci API, saldo, dan nama model.', ke: KE.ai },
  request_timeout: { teks: 'Permintaan melewati batas waktu. Bila berulang, periksa respons penyedia AI dan koneksi database cabang.', ke: KE.ai },
  token_quota_exhausted: { teks: 'Kuota token cabang habis. Naikkan kuota atau tunggu reset siklus berikutnya.', ke: KE.kuota },
  access_denied: { teks: 'Pengguna meminta data di luar hak role-nya. Bila data itu memang perlu, tambahkan kategorinya ke role tersebut.', ke: KE.role },
  query_check_failed: QUERY_SALAH,
  sql_invalid: QUERY_SALAH,
  generation_failure: QUERY_SALAH,
  sql_parser_unsupported: { teks: 'Bentuk query belum dikenali pemeriksa keamanan sehingga ditolak. Lihat SQL-nya di log audit.' },
  schema_reference_unresolved: { teks: 'Query merujuk tabel atau kolom yang tidak cocok dengan katalog. Periksa deskripsi objek di Katalog Data.', ke: KE.katalog },
  query_timeout: QUERY_BERAT,
  query_cost_exceeded: QUERY_BERAT,
  query_rows_estimate_exceeded: QUERY_BERAT,
  query_row_limit_exceeded: QUERY_BERAT,
  source_schema_stale: { teks: 'Koneksi database cabang ini diubah setelah skemanya terakhir dibaca, jadi chat ditolak sebelum memanggil AI. Jalankan refresh skema pada cabang yang terkena di Pemetaan cabang.', ke: KE.database },
  preflight_unavailable: { teks: 'Pemeriksaan awal ke database cabang tidak bisa dijalankan. Uji koneksi cabang ini.', ke: KE.database },
  branch_scope_read_failed: { teks: 'Cakupan cabang pengguna gagal dibaca saat masuk. Periksa koneksi database aplikasi.' },
};

// Langkah tindak lanjut untuk satu insiden: apa yang perlu dicek dan halaman mana yang menanganinya.
// `tersedia` adalah path halaman yang boleh dibuka akun ini; tautan ke halaman lain tidak ditawarkan.
/** @param {any} incident
 * @param {string[]|null} [tersedia] */
export function langkahInsiden(incident, tersedia = null) {
  let langkah;
  if (incident?.category === 'missing_definition') {
    langkah = { teks: 'Tuliskan definisi resmi istilah ini supaya jawaban berikutnya tidak memakai dasar tebakan.', ke: KE.kb };
  } else {
    const kode = String(incident?.reason_code || incident?.code || '').trim();
    langkah = LANGKAH[kode] || { teks: 'Buka log audit untuk melihat permintaan terakhir yang memicu insiden ini.' };
  }
  const ke = langkah.ke && (!tersedia || tersedia.includes(langkah.ke.path)) ? langkah.ke : null;
  return { teks: langkah.teks, ke };
}

// Label status insiden (dipakai Pusat Error dan chip di detail log); status tak dikenal tampil apa adanya, kosong -> null.
export const STATUS_INSIDEN = { open: 'Belum ditangani', acknowledged: 'Sedang ditangani', resolved: 'Selesai' };
export const statusInsidenLabel = status => Object.hasOwn(STATUS_INSIDEN, status) ? STATUS_INSIDEN[status] : (typeof status === 'string' && status ? status : null);

// Id insiden dari `?insiden=` (tautan dari detail log Aktivitas); selain bilangan bulat positif aman -> null.
export function insidenDariParams(params) {
  const nilai=params?.get('insiden') || '';
  return /^\d+$/.test(nilai) && Number.isSafeInteger(Number(nilai)) && Number(nilai)>0 ? Number(nilai) : null;
}
