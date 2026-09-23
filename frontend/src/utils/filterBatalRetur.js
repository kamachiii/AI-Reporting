/**
 * HIGH-6 (T-6): peta status `filter_batal_retur` -> catatan disclosure.
 *
 * Backend (`vanna_engine.py`) mengirim status ini di payload response:
 *   - "applied"                -> filter batal/retur sudah lengkap;
 *   - "missing"                -> filter kurang & tidak aman direpair otomatis;
 *   - "user_requested_include" -> user eksplisit minta batal/retur diikutkan.
 * Status `null`/`undefined` (kueri tidak menyentuh tabel transaksi) -> tidak ada
 * catatan sama sekali.
 *
 * Dipisah dari JSX supaya kontraknya bisa diuji `node --test` (repo belum
 * memakai vitest; preseden: `utils/errorChat.js`, `utils/smartInsights.js`).
 */

export const CATATAN_FILTER_BATAL_RETUR = {
  applied: {
    level: 'info',
    teks: 'Angka ini sudah mengecualikan transaksi batal/retur.',
  },
  missing: {
    level: 'peringatan',
    teks: 'Angka ini mungkin termasuk transaksi batal/retur. Gunakan dengan hati-hati.',
  },
  user_requested_include: {
    level: 'info',
    teks: 'Sesuai permintaan, angka ini TERMASUK transaksi batal/retur.',
  },
};

/**
 * Catatan disclosure untuk `status`.
 *
 * @param {string|null|undefined} status nilai `answer.filter_batal_retur`
 * @returns {{level: 'info'|'peringatan', teks: string}|null} null bila tidak
 *   ada yang perlu ditampilkan (status kosong atau tidak dikenal — jangan
 *   pernah mengklaim filter yang tidak bisa dipastikan).
 */
export function catatanFilterBatalRetur(status) {
  if (!status || typeof status !== 'string') return null;
  return CATATAN_FILTER_BATAL_RETUR[status] || null;
}
