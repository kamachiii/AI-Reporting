import { tombolSekunder, tombolUtama } from '../../../utils/adminUi';

// Elemen bersama halaman Evaluasi. Kelas fokus mengikuti panduan antarmuka repo:
// cincin tipis tembaga pada :focus-visible, tanpa menghapus outline tanpa pengganti.
export const FOKUS = 'focus:outline-none focus-visible:ring-1 focus-visible:ring-primary/40';

export const TOMBOL_UTAMA = `${tombolUtama} disabled:cursor-not-allowed`;
export const TOMBOL_SEKUNDER = `${tombolSekunder} disabled:cursor-not-allowed`;
export const KELAS_INPUT = `w-full rounded-md border border-hairline bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted ${FOKUS} disabled:opacity-60`;

const FORMAT_WAKTU = new Intl.DateTimeFormat('id-ID', {
  day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
});

export function waktuTeks(iso) {
  const tanggal = iso ? new Date(iso) : null;
  return tanggal && Number.isFinite(tanggal.getTime()) ? FORMAT_WAKTU.format(tanggal) : '-';
}

// Pilihan di baris alat: lebarnya mengikuti isi, bukan memenuhi baris (w-full dan w-auto bentrok).
export const KELAS_PILIH = KELAS_INPUT.replace('w-full ', '');
