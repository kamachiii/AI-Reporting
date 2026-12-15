// Panduan jalur akses di kepala tab Kategori Akses (dipindah apa adanya dari KategoriTab.jsx).
// Props: totalObjek, jumlahKategori, jumlahSumber (daftar sumber data), sumberAktif (jumlah sumber yang memakai aturan kategori).
import AlurAkses from './AlurAkses';

const LANGKAH = [
  ['Susun kategori', 'Buat dan rapikan pohon kategori di bawah. Kategori yang sudah ada boleh langsung dipakai.'],
  ['Petakan objek', 'Untuk tiap sumber data, masukkan tabel dan view ke kategori yang sesuai.'],
  ['Tinjau lalu aktifkan', 'Setelah semua objek punya kategori, lihat dampaknya ke role, lalu aktifkan aturan kategori untuk sumber itu.'],
];

export default function KategoriPanduan({ totalObjek, jumlahKategori, jumlahSumber, sumberAktif }) {
  return (
    <AlurAkses aktif="kategori" kunciPanduan="kategori" angka={{ objek: totalObjek, kategori: jumlahKategori }} tautan={{ objek: '/admin/katalog-data', role: '/admin/role-perusahaan', pengguna: '/admin/pengguna' }}>
      <p className="max-w-3xl text-muted">
        <strong className="font-medium text-ink">Objek</strong> adalah satu tabel atau view di database sumber.
        <strong className="font-medium text-ink"> Kategori</strong> adalah kelompok objek yang punya arti bagi bisnis,
        misalnya &quot;Servis &amp; Bengkel&quot;, dan boleh berisi sub-kategori. Role tidak diberi akses ke tabel satu per satu,
        tetapi ke kategori.
      </p>
      <ol className="mt-3 grid gap-3 sm:grid-cols-3">
        {LANGKAH.map(([judul, isi], i) => (
          <li key={judul} className="flex gap-2.5">
            <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-hairline text-[11px] font-medium text-muted">{i + 1}</span>
            <span><span className="block text-sm font-medium text-ink">{judul}</span><span className="block text-xs text-muted">{isi}</span></span>
          </li>
        ))}
      </ol>
      {jumlahSumber > 0 && (
        <p className="mt-3 text-xs text-muted">
          Sekarang: {sumberAktif} sumber memakai aturan kategori
          {jumlahSumber - sumberAktif > 0 && `, ${jumlahSumber - sumberAktif} belum`}.
        </p>
      )}
    </AlurAkses>
  );
}
