// Bahan dasar skeleton yang dipakai bersama sisi admin dan pengguna.
// Satu tempat untuk warna batang, label status (pembaca layar), dan animasi yang menghormati motion-reduce.
// Skeleton halaman meniru bentuk halaman aslinya dari bahan-bahan ini supaya isi tidak melompat saat data tiba.

export function Batang({ className = '' }) {
  return <div className={`rounded bg-surface-card ${className}`} />;
}

// Pembungkus satu skeleton: dibaca pembaca layar sebagai "memuat", berdenyut kecuali pengguna mematikan animasi.
export function Kerangka({ label = 'Memuat…', className = '', children }) {
  return (
    <div role="status" aria-busy="true" className={`motion-safe:animate-pulse ${className}`}>
      <p className="sr-only">{label}</p>
      {children}
    </div>
  );
}

// Baris tab bergaris bawah (Kuota, Evaluasi).
export function KerangkaTab({ jumlah = 3 }) {
  return (
    <div className="flex gap-1 border-b border-hairline" aria-hidden="true">
      {Array.from({ length: jumlah }).map((_, i) => (
        <div key={i} className="flex min-h-11 items-center px-4"><Batang className={`h-3.5 ${i % 2 ? 'w-16' : 'w-24'}`} /></div>
      ))}
    </div>
  );
}

// Bilah pemilih/filter di dalam kartu tipis (bilahHalaman).
export function KerangkaBilah({ pemilih = 2, tombol = false }) {
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-hairline bg-surface px-4 py-3" aria-hidden="true">
      {Array.from({ length: pemilih }).map((_, i) => <div key={i} className="h-10 w-full rounded-lg bg-surface-card sm:w-44" />)}
      {tombol && <div className="ml-auto h-10 w-36 rounded-lg bg-surface-card" />}
    </div>
  );
}

// Deretan kartu angka (KartuAngka): label kecil di atas, angka besar di bawah.
export function KerangkaKpi({ jumlah = 3, kelas = 'grid grid-cols-2 gap-3 lg:grid-cols-3' }) {
  return (
    <div className={kelas} aria-hidden="true">
      {Array.from({ length: jumlah }).map((_, i) => (
        <div key={i} className="min-w-0 space-y-3 rounded-xl border border-hairline bg-surface p-4">
          <Batang className="h-3 w-24" /><Batang className="h-7 w-20" />{i % 2 === 0 && <Batang className="h-3 w-32" />}
        </div>
      ))}
    </div>
  );
}

// Baris daftar untuk dipasang di dalam kartu yang sudah ada: dua baris teks dan satu blok aksi di kanan.
export function KerangkaBaris({ baris = 4, aksi = true, className = '' }) {
  return (
    <div className={className} aria-hidden="true">
      {Array.from({ length: baris }).map((_, i) => (
        <div key={i} className="flex items-center gap-4 border-b border-hairline px-4 py-3.5 last:border-b-0">
          <div className="min-w-0 flex-1 space-y-2"><Batang className={`h-4 ${i % 2 ? 'w-1/2' : 'w-2/3'}`} /><Batang className="h-3 w-1/3" /></div>
          {aksi && <div className="size-8 shrink-0 rounded-md bg-surface-card" />}
        </div>
      ))}
    </div>
  );
}

// Kartu berjudul dengan baris daftar (panel Kategori, Delegasi, Role).
export function KerangkaKartu({ baris = 4, judul = true, className = '' }) {
  return (
    <div className={`overflow-hidden rounded-xl border border-hairline bg-surface ${className}`} aria-hidden="true">
      {judul && (
        <div className="flex items-center justify-between gap-3 border-b border-hairline px-4 py-4">
          <div className="space-y-2"><Batang className="h-4 w-32" /><Batang className="h-3 w-56 max-w-full" /></div>
          <div className="h-9 w-24 shrink-0 rounded-lg bg-surface-card" />
        </div>
      )}
      <KerangkaBaris baris={baris} />
    </div>
  );
}

// Kartu tabel: kepala kolom + baris. Dipakai tab Riwayat dan daftar yang berbentuk tabel.
export function KerangkaTabelKartu({ baris = 5, kolom = 4, judul = false }) {
  const grid = { gridTemplateColumns: `1.6fr repeat(${Math.max(kolom - 1, 0)}, minmax(0, 1fr))` };
  return (
    <div className="overflow-hidden rounded-xl border border-hairline bg-surface" aria-hidden="true">
      {judul && <div className="space-y-2 border-b border-hairline px-5 py-4"><Batang className="h-4 w-52" /><Batang className="h-3 w-72 max-w-full" /></div>}
      <div className="grid gap-4 border-b border-hairline bg-surface-soft/70 px-4 py-3" style={grid}>
        {Array.from({ length: kolom }).map((_, j) => <div key={j} className="h-3 w-2/3 rounded bg-surface-cream-strong/70" />)}
      </div>
      {Array.from({ length: baris }).map((_, i) => (
        <div key={i} className="grid items-center gap-4 border-b border-hairline px-4 py-4 last:border-b-0" style={grid}>
          <div className="space-y-2"><Batang className={`h-4 ${i % 2 ? 'w-2/3' : 'w-3/4'}`} /><Batang className="h-3 w-1/2" /></div>
          {Array.from({ length: Math.max(kolom - 1, 0) }).map((_, j) => <Batang key={j} className={`h-4 ${j % 2 ? 'w-1/2' : 'w-4/5'}`} />)}
        </div>
      ))}
    </div>
  );
}
