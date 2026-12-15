// SATU-SATUNYA tempat kelas Tailwind bersama. Komponen memakai primitif di components/ui (Tombol, Lencana, Input, ...)
// untuk tombol, kolom isian, label, dan lencana; kelas tata letak/tabel di bawah diimpor langsung dari sini.
// Jangan menyalin string kelas ke komponen (dijaga tests/kesehatanKode.test.js).

const fokus = 'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40';

export const tombolUtama = `inline-flex min-h-11 items-center justify-center gap-2 whitespace-nowrap rounded-md bg-primary px-4 py-2 text-sm font-medium text-on-primary transition-colors hover:bg-primary-active disabled:opacity-60 ${fokus}`;

export const tombolSekunder = `inline-flex min-h-11 items-center justify-center gap-2 whitespace-nowrap rounded-md border border-hairline bg-surface px-3 py-2 text-sm font-medium text-body transition-colors hover:bg-surface-soft disabled:opacity-60 ${fokus}`;

// Ukuran panel: tombol di dalam kartu/panel yang padat (daftar, formulir kecil).
export const tombolUtamaKecil = `inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md bg-primary px-3 py-2 text-xs font-medium text-on-primary transition-colors hover:bg-primary-active disabled:cursor-not-allowed disabled:opacity-50 ${fokus}`;

export const tombolSekunderKecil = `inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md border border-hairline bg-surface px-3 py-2 text-xs font-medium text-body transition-colors hover:bg-surface-soft disabled:cursor-not-allowed disabled:opacity-40 ${fokus}`;

const pilDasar = `inline-flex h-9 min-w-0 items-center justify-center gap-2 whitespace-nowrap rounded-lg border px-3 text-xs font-medium transition-colors disabled:opacity-40 ${fokus}`;

// Pil dipakai untuk filter (periode, status); tab garis untuk berpindah bagian.
export function kelasPil(aktif) {
  return `${pilDasar} ${aktif ? 'border-primary/30 bg-primary/5 text-primary-active' : 'border-transparent text-muted hover:bg-surface-soft hover:text-ink'}`;
}

export function kelasTab(aktif) {
  return `inline-flex min-h-11 shrink-0 items-center whitespace-nowrap border-b-2 px-4 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 ${aktif ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`;
}

export const kepalaTabel = 'bg-surface-soft text-sm font-medium text-muted';

// Pemilih cabang/sumber di kepala halaman (KB, Katalog, Evaluasi).
export const kelasPemilihHalaman = 'min-h-10 w-full sm:w-72';

// Kartu tingkat halaman dan bilah alat di atas halaman (pemilih, filter, aksi).
export const kartuHalaman = 'rounded-xl border border-hairline bg-surface';
export const bilahHalaman = 'flex flex-wrap items-center gap-3 rounded-xl border border-hairline bg-surface px-4 py-3';
export const gridKartuAngka = 'grid grid-cols-2 gap-3 lg:grid-cols-3';

// Kartu daftar/tabel (gaya halaman Log): bingkai, kepala tabel krem muda, baris dipisah garis tipis.
export const kartuDaftar = `${kartuHalaman} overflow-hidden`;
export const kelasThead = 'border-b border-hairline bg-canvas text-xs text-muted';
export const kelasTbody = 'divide-y divide-hairline-soft';
export const kelasBaris = 'transition-colors hover:bg-canvas';
// Pembungkus tabel kecil di dalam panel yang boleh digeser ke samping.
export const kotakGulir = 'relative overflow-x-auto rounded-md border border-hairline';
// Baris tombol di dasar formulir/dialog: rata kanan, dipisah garis dari isi.
export const kelasFooterForm = 'flex items-center justify-end gap-2 border-t border-hairline pt-3';

// Kolom terakhir (aksi) menempel di kanan saat tabel lebih lebar dari layar, supaya tombol
// aksi selalu terlihat. Baris kosong ber-colSpan tidak ikut menempel.
export const tabelAksiMenempel = [
  '[&_thead_th:last-child]:sticky [&_thead_th:last-child]:right-0 [&_thead_th:last-child]:z-10 [&_thead_th:last-child]:bg-surface-soft',
  '[&_tbody_td:last-child:not([colspan])]:sticky [&_tbody_td:last-child:not([colspan])]:right-0 [&_tbody_td:last-child:not([colspan])]:z-10 [&_tbody_td:last-child:not([colspan])]:bg-surface',
  '[&_tr>*:last-child:not([colspan])]:shadow-[-10px_0_10px_-10px_rgb(0_0_0/0.18)]',
].join(' ');

// Varian untuk tabel berkepala krem muda (gaya halaman Log): sel kepala aksi memakai warna kepala yang sama.
export const tabelAksiMenempelRingan = [
  '[&_thead_th:last-child]:sticky [&_thead_th:last-child]:right-0 [&_thead_th:last-child]:z-10 [&_thead_th:last-child]:bg-canvas',
  '[&_tbody_td:last-child:not([colspan])]:sticky [&_tbody_td:last-child:not([colspan])]:right-0 [&_tbody_td:last-child:not([colspan])]:z-10 [&_tbody_td:last-child:not([colspan])]:bg-surface',
  '[&_tr>*:last-child:not([colspan])]:shadow-[-10px_0_10px_-10px_rgb(0_0_0/0.18)]',
].join(' ');

// Di bawah 768 px tiap baris tabel menjadi kartu: sel pertama (identitas) dan terakhir (aksi) selebar kartu,
// sel di antaranya berdua per baris dengan label dari atribut data-label. Selektor penimpa kolom aksi sengaja
// sama persis dengan tabelAksiMenempel supaya spesifisitasnya setara dan media query yang menang.
export const tabelKartuHp = [
  'max-md:block max-md:min-w-0 max-md:[&_thead]:sr-only max-md:[&_tbody]:block',
  'max-md:[&_tbody_tr]:grid max-md:[&_tbody_tr]:grid-cols-2 max-md:[&_tbody_tr]:gap-x-3 max-md:[&_tbody_tr]:py-2',
  'max-md:[&_tbody_td]:block max-md:[&_tbody_td]:min-w-0 max-md:[&_tbody_td]:py-1.5 max-md:[&_tbody_td]:text-left',
  'max-md:[&_tbody_td:first-child]:col-span-2 max-md:[&_tbody_td:last-child]:col-span-2',
  'max-md:[&_tbody_td:last-child:not([colspan])]:static max-md:[&_tr>*:last-child:not([colspan])]:shadow-none',
  'max-md:[&_tbody_td:last-child:not([colspan])]:border-t max-md:[&_tbody_td:last-child:not([colspan])]:border-hairline-soft',
  'max-md:[&_td[data-label]]:before:mb-1 max-md:[&_td[data-label]]:before:block max-md:[&_td[data-label]]:before:text-[11px]',
  'max-md:[&_td[data-label]]:before:text-muted max-md:[&_td[data-label]]:before:content-[attr(data-label)]',
].join(' ');

// ---- Kolom isian, label, tombol ikon, dan lencana (dulu di katalog/gaya.js) ----
export const INPUT_DASAR = 'rounded-md border border-hairline bg-surface px-2.5 py-2 text-sm text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:bg-surface-soft disabled:text-muted';
export const INPUT = `mt-1 w-full ${INPUT_DASAR}`;
export const INPUT_MONO = `${INPUT} font-mono text-xs`;
export const INPUT_MONO_DASAR = `${INPUT_DASAR} font-mono text-xs`;
export const LABEL = 'block text-[11px] font-medium text-muted';
export const TOMBOL = tombolSekunderKecil;
export const TOMBOL_UTAMA = tombolUtamaKecil;
export const TOMBOL_IKON = 'rounded p-1.5 text-muted hover:bg-surface-soft hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-30';
export const BADGE = 'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium';

// Warna lencana menurut nada dari backend (kesiapan, uji silang, usulan).
export const NADA = {
  success: 'border-success/30 bg-success/5 text-success',
  warning: 'border-warning/40 bg-warning/5 text-warning',
  error: 'border-error/30 bg-error/5 text-error',
  muted: 'border-hairline bg-surface-soft text-muted',
};

export function badgeStatus(status) {
  return status === 'disahkan'
    ? `${BADGE} border-success/30 bg-success/5 text-success`
    : `${BADGE} border-warning/40 bg-warning/5 text-warning`;
}

// Lencana label netral (dulu di kategori/gayaKategori.js).
export const LABEL_BADGE = 'inline-flex items-center gap-1 rounded-full border border-hairline px-2 py-0.5 text-[11px] font-medium';

// ---- Pembentuk kelas untuk primitif (components/ui). Hasilnya identik dengan konstanta di atas. ----
const TOMBOL_VARIASI = {
  'utama-sedang': tombolUtama,
  'sekunder-sedang': tombolSekunder,
  'utama-kecil': tombolUtamaKecil,
  'sekunder-kecil': tombolSekunderKecil,
};

// variasi: 'utama' | 'sekunder'; ukuran: 'sedang' (halaman) | 'kecil' (di dalam panel padat).
export function kelasTombol(variasi = 'sekunder', ukuran = 'sedang') {
  return TOMBOL_VARIASI[`${variasi}-${ukuran}`] ?? TOMBOL_VARIASI['sekunder-sedang'];
}

// penuh: lebar penuh dengan jarak atas (bawaan, untuk kolom formulir); false untuk isian sebaris. mono: huruf mono kecil.
export function kelasInput({ mono = false, penuh = true } = {}) {
  const dasar = penuh ? INPUT : INPUT_DASAR;
  return mono ? `${dasar} font-mono text-xs` : dasar;
}

// nada: 'success' | 'warning' | 'error' | 'muted' (warna dari backend) atau 'garis' (label netral bergaris tipis).
export function kelasLencana(nada = 'muted') {
  if (nada === 'garis') return LABEL_BADGE;
  return `${BADGE} ${NADA[nada] ?? NADA.muted}`;
}
