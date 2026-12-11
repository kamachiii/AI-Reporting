import { failureHeading } from './errorChat.js';

const CADANGAN_KODE = 'Permintaan Belum Selesai';

// Judul insiden dari kode sebabnya, supaya kartu-kartu di daftar bisa dibedakan sekilas.
// Kode yang belum punya label dibaca apa adanya (garis bawah jadi spasi).
export function judulInsiden(incident) {
  const kode = String(incident?.reason_code || incident?.code || '').trim();
  if (kode) {
    const dikenal = failureHeading({ code: kode });
    if (dikenal !== CADANGAN_KODE) return dikenal;
    const teks = kode.replace(/[_.-]+/g, ' ').trim();
    if (teks) return teks.charAt(0).toUpperCase() + teks.slice(1);
  }
  return incident?.summary || 'Kegagalan aplikasi';
}
