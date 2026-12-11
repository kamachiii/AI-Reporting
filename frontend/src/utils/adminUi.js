// Kelas bersama halaman admin. Satu sumber agar tombol, pil filter, dan
// tab terlihat sama di setiap halaman.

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

// Memecah pengenal teknis (nama database, host) setelah _ . - : / agar baris
// patah di batas kata, bukan di tengah kata.
export function segmenJeda(teks) {
  const nilai = String(teks ?? '');
  if (!nilai) return [];
  return nilai.split(/(?<=[_.\-:/])/);
}

const NAMA_ENGINE = { postgresql: 'PostgreSQL', mysql: 'MySQL', mariadb: 'MariaDB', sqlserver: 'SQL Server', clickhouse: 'ClickHouse' };

export function namaEngine(engine) {
  return NAMA_ENGINE[engine || 'postgresql'] || engine;
}

// Pemilih cabang/sumber di kepala halaman (KB, Katalog, Evaluasi).
export const kelasPemilihHalaman = 'min-h-10 w-full sm:w-72';

// Kartu tingkat halaman dan bilah alat di atas halaman (pemilih, filter, aksi).
export const kartuHalaman = 'rounded-xl border border-hairline bg-surface';
export const bilahHalaman = 'flex flex-wrap items-center gap-3 rounded-xl border border-hairline bg-surface px-4 py-3';
export const gridKartuAngka = 'grid grid-cols-2 gap-3 lg:grid-cols-3';

// Kolom terakhir (aksi) menempel di kanan saat tabel lebih lebar dari layar, supaya tombol
// aksi selalu terlihat. Baris kosong ber-colSpan tidak ikut menempel.
export const tabelAksiMenempel = [
  '[&_thead_th:last-child]:sticky [&_thead_th:last-child]:right-0 [&_thead_th:last-child]:z-10 [&_thead_th:last-child]:bg-surface-soft',
  '[&_tbody_td:last-child:not([colspan])]:sticky [&_tbody_td:last-child:not([colspan])]:right-0 [&_tbody_td:last-child:not([colspan])]:z-10 [&_tbody_td:last-child:not([colspan])]:bg-surface',
  '[&_tr>*:last-child:not([colspan])]:shadow-[-10px_0_10px_-10px_rgb(0_0_0/0.18)]',
].join(' ');
