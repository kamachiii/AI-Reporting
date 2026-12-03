// Elemen bersama halaman Evaluasi. Kelas fokus mengikuti panduan antarmuka repo:
// cincin tipis tembaga pada :focus-visible, tanpa menghapus outline tanpa pengganti.
export const FOKUS = 'focus:outline-none focus-visible:ring-1 focus-visible:ring-primary/40';

export const TOMBOL_UTAMA = `inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-on-primary transition-colors hover:bg-primary/90 ${FOKUS} disabled:cursor-not-allowed disabled:opacity-50`;
export const TOMBOL_SEKUNDER = `inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-hairline bg-surface px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-canvas ${FOKUS} disabled:cursor-not-allowed disabled:opacity-50`;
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
