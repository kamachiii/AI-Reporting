import { Batang, Kerangka, KerangkaBaris, KerangkaBilah, KerangkaKartu, KerangkaKpi, KerangkaTab, KerangkaTabelKartu } from '../../common/kerangka';

// Skeleton halaman admin. Tiap satu meniru susunan halaman aslinya (tab, bilah pemilih, deretan angka, kartu),
// dan hanya memuat bagian yang memang belum tampil saat data dimuat, supaya isi tidak melompat.
const KPI_EMPAT = 'grid grid-cols-2 gap-3 lg:grid-cols-4';

export function KerangkaKuota() {
  return (
    <Kerangka label="Memuat data kuota…" className="space-y-5">
      <KerangkaTab jumlah={2} />
      <KerangkaBilah pemilih={2} />
      <div className="space-y-4">
        <KerangkaKpi jumlah={4} kelas={KPI_EMPAT} />
        <div className="space-y-2 rounded-xl border border-hairline bg-surface p-5"><Batang className="h-4 w-32" /><Batang className="h-3 w-2/3" /></div>
        <KerangkaTabelKartu baris={4} kolom={5} judul />
      </div>
    </Kerangka>
  );
}

export function KerangkaRiwayatKuota() {
  return (
    <Kerangka label="Memuat riwayat pemakaian…" className="space-y-4">
      <KerangkaKpi jumlah={4} kelas={KPI_EMPAT} />
      <div className="rounded-xl border border-hairline bg-surface p-5"><Batang className="h-4 w-40" /><div className="mt-4 h-44 rounded bg-surface-card" /></div>
    </Kerangka>
  );
}

// Isi satu tab Evaluasi; bentuknya mengikuti tab yang sedang dibuka.
export function KerangkaPanelEvaluasi({ tab = 'ringkasan' }) {
  return (
    <Kerangka label="Memuat data evaluasi…" className="space-y-5">
      {tab === 'ringkasan' && <KerangkaKartu baris={3} />}
      {tab === 'riwayat' && <KerangkaTabelKartu baris={6} kolom={5} />}
      {tab === 'kasus' && <KerangkaKartu baris={6} />}
    </Kerangka>
  );
}

// Halaman Evaluasi penuh: header (pemilih cabang + tombol), tab, lalu isi tab.
export function KerangkaEvaluasi() {
  return (
    <Kerangka label="Memuat daftar cabang…" className="space-y-6">
      <KerangkaBilah pemilih={1} tombol />
      <KerangkaKpi jumlah={4} kelas={KPI_EMPAT} />
      <div><KerangkaTab jumlah={3} /><div className="pt-5"><KerangkaKartu baris={3} /></div></div>
    </Kerangka>
  );
}

export function KerangkaKategori() {
  return (
    <Kerangka label="Memuat katalog kategori…" className="space-y-6">
      <KerangkaKartu baris={5} />
      <KerangkaKartu baris={3} />
    </Kerangka>
  );
}

export function KerangkaDelegasi() {
  return (
    <Kerangka label="Memuat delegasi…" className="space-y-5">
      <div className="flex items-start gap-2.5 rounded-md border border-hairline bg-surface-soft px-3 py-3">
        <div className="size-3.5 shrink-0 rounded bg-surface-card" />
        <div className="w-full space-y-2"><Batang className="h-3 w-full" /><Batang className="h-3 w-2/3" /></div>
      </div>
      <div className="grid items-start gap-4 xl:grid-cols-2"><KerangkaKartu baris={3} /><KerangkaKartu baris={3} /></div>
    </Kerangka>
  );
}

export function KerangkaRolePerusahaan() {
  return (
    <Kerangka label="Memuat data perusahaan…" className="space-y-6">
      <KerangkaBilah pemilih={1} tombol />
      <div className="grid gap-4 lg:grid-cols-[16rem_minmax(0,1fr)] xl:grid-cols-[18rem_minmax(0,1fr)]">
        <KerangkaKartu baris={6} />
        <KerangkaKartu baris={5} />
      </div>
    </Kerangka>
  );
}

// Daftar baris di dalam panel yang sudah punya kartu sendiri (dataset, glosarium, KB global), atau berdiri sendiri bila `kartu`.
export function KerangkaPanelDaftar({ label = 'Memuat…', baris = 4, kartu = false, aksi = true }) {
  return (
    <Kerangka label={label}>
      {kartu
        ? <div className="overflow-hidden rounded-xl border border-hairline bg-surface"><KerangkaBaris baris={baris} aksi={aksi} /></div>
        : <KerangkaBaris baris={baris} aksi={aksi} />}
    </Kerangka>
  );
}

// Panel Katalog Data (Deskripsi, Relasi, Usulan): kartu pengantar berjudul, lalu tabel atau kartu isi.
export function KerangkaPanelKatalog({ label = 'Memuat…', isi = 'tabel' }) {
  return (
    <Kerangka label={label} className="space-y-4">
      <div className="space-y-2 rounded-lg border border-hairline bg-surface p-4" aria-hidden="true">
        <Batang className="h-4 w-48" /><Batang className="h-3 w-full max-w-2xl" /><Batang className="h-3 w-2/3 max-w-xl" />
      </div>
      {isi === 'tabel' ? <KerangkaTabelKartu baris={5} kolom={5} /> : <><KerangkaKartu baris={2} /><KerangkaKartu baris={2} /></>}
    </Kerangka>
  );
}
