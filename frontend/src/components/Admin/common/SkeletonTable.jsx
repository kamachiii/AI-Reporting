import { Batang, Kerangka } from '../../common/kerangka';

const bar = (kelas) => <Batang className={kelas} />;

/**
 * Kerangka halaman admin berbentuk tabel, dipakai saat data pertama dimuat.
 * Bentuknya meniru halaman aslinya supaya tidak melompat saat data tiba:
 *  - kepala: judul + deskripsi bagian (garis bawah tipis), sisi kanannya kosong atau berisi tab bila `tab`;
 *  - tabLebar: baris tab selebar halaman di bawah kepala (Perusahaan & Cabang);
 *  - bilah 'luar': kolom cari + tombol tambah di atas kartu tabel; 'dalam': bilah di dalam kartu (Pengguna);
 *  - rows/columns: jumlah baris dan kolom tabel; kolom pertama dua baris (nama + keterangan), kolom terakhir aksi.
 */
export default function SkeletonTable({ rows = 5, columns = 4, kepala = true, tab = false, tabLebar = false, bilah = 'luar' }) {
  const kolomTabel = `1.6fr repeat(${Math.max(columns - 2, 0)}, minmax(0, 1fr)) 6rem`;
  const toolbar = bilah === 'dalam'
    ? <div className="flex flex-col gap-3 border-b border-hairline px-4 py-3 lg:flex-row lg:items-center">
        <div className="h-11 w-full rounded-md bg-surface-card lg:max-w-xs lg:flex-1" />
        <div className="flex gap-1.5">{[1, 2, 3].map((i) => <div key={i} className="h-8 w-20 rounded-full bg-surface-card" />)}</div>
        <div className="h-10 w-40 rounded-lg bg-surface-card lg:ml-auto" />
      </div>
    : null;
  return (
    <Kerangka label="Memuat data…" className="space-y-5">
      {kepala && (
        <div className="flex flex-col gap-3 border-b border-hairline pb-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="space-y-2">{bar('h-5 w-44')}{bar('h-3 w-72 max-w-full')}</div>
          {tab && <div className="h-9 w-64 rounded-lg bg-surface-card" />}
        </div>
      )}
      {tabLebar && <div className="flex h-11 items-center gap-10 border-b border-hairline px-4">{bar('h-4 w-24')}{bar('h-4 w-28')}</div>}
      {bilah === 'kartu' && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-hairline bg-surface p-3">
          <div className="h-11 min-w-0 flex-1 basis-64 rounded-lg bg-surface-card" />
          <div className="h-11 w-44 rounded-md bg-surface-card" />
        </div>
      )}
      {bilah === 'luar' && (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="w-full space-y-1.5 sm:max-w-sm">{bar('h-3.5 w-24')}<div className="h-11 rounded-md bg-surface-card" /></div>
          <div className="h-11 w-44 rounded-lg bg-surface-card" />
        </div>
      )}
      <div className="overflow-hidden rounded-xl border border-hairline bg-surface">
        {toolbar}
        <div className="grid gap-4 border-b border-hairline bg-surface-soft/70 px-4 py-3" style={{ gridTemplateColumns: kolomTabel }}>
          {Array.from({ length: columns }).map((_, j) => <div key={j} className={`h-3 rounded bg-surface-cream-strong/70 ${j === columns - 1 ? 'ml-auto w-10' : 'w-2/3'}`} />)}
        </div>
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="grid items-center gap-4 border-b border-hairline px-4 py-4 last:border-b-0" style={{ gridTemplateColumns: kolomTabel }}>
            <div className="space-y-2">{bar(i % 2 ? 'h-4 w-2/3' : 'h-4 w-3/4')}{bar('h-3 w-1/2')}</div>
            {Array.from({ length: Math.max(columns - 2, 0) }).map((_, j) => <div key={j} className={`h-4 rounded bg-surface-card ${j % 2 ? 'w-1/2' : 'w-4/5'}`} />)}
            <div className="ml-auto flex gap-1">{[1, 2, 3].map((k) => <div key={k} className="size-8 rounded-md bg-surface-card" />)}</div>
          </div>
        ))}
      </div>
    </Kerangka>
  );
}
