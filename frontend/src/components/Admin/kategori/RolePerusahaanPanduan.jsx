// Panduan jalur akses di kepala tab Role Perusahaan (dipindah apa adanya dari RolePerusahaanTab.jsx).
// Props: adminSistem (tautan Katalog Data/Kategori hanya untuk admin sistem), jumlahKategori, jumlahRole.
import AlurAkses from './AlurAkses';

const LANGKAH = [
  ['Pilih role', 'Klik satu role di daftar kiri. Garis kecil di tiap role menunjukkan kelompok data yang sudah dibuka.'],
  ['Centang kategori', 'Centang kategori yang boleh dibuka role itu. Induk yang dicentang membawa semua sub-kategorinya.'],
  ['Simpan hak kategori', 'Perubahan baru berlaku setelah disimpan. Hak khusus satu cabang diatur lewat pilihan "Berlaku di".'],
];

export default function RolePerusahaanPanduan({ adminSistem, jumlahKategori, jumlahRole }) {
  return (
    <AlurAkses
      aktif="role"
      kunciPanduan="role"
      angka={{ kategori: jumlahKategori, role: jumlahRole }}
      tautan={{
        objek: adminSistem ? '/admin/katalog-data' : undefined,
        kategori: adminSistem ? '/admin/kategori-akses' : undefined,
        pengguna: '/admin/pengguna',
      }}
    >
      <p className="max-w-3xl text-muted">
        <strong className="font-medium text-ink">Role</strong> adalah peran pengguna, misalnya Sales Manager.
        <strong className="font-medium text-ink"> Kategori</strong> adalah kelompok tabel dan view data
        {adminSistem ? ' yang disusun di Kategori Akses' : ' yang disusun oleh admin sistem'}. Memberi satu kategori ke sebuah role
        berarti role itu bisa membuka semua tabel di dalamnya, termasuk sub-kategorinya.
      </p>
      <ol className="mt-3 grid gap-3 sm:grid-cols-3">
        {LANGKAH.map(([judul, isi], i) => (
          <li key={judul} className="flex gap-2.5">
            <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-hairline text-[11px] font-medium text-muted">{i + 1}</span>
            <span><span className="block text-sm font-medium text-ink">{judul}</span><span className="block text-xs text-muted">{isi}</span></span>
          </li>
        ))}
      </ol>
    </AlurAkses>
  );
}
