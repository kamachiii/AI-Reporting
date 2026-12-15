const HARI_BULAN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];

// Judul dokumen cetak. Browser memakainya sebagai nama berkas bawaan saat "Simpan sebagai PDF",
// jadi harus terbaca, tanpa karakter yang ditolak sistem berkas, dan memuat cabang serta tanggal.
/** @param {{ nama?: string, cabang?: string, tanggal?: string | number | Date }} [bagian] */
export function namaBerkasLaporan({ nama, cabang, tanggal } = {}) {
  const bersih = (teks) => String(teks ?? '').replace(/\p{Cc}/gu, ' ').replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim();
  const waktu = tanggal ? new Date(tanggal) : null;
  const tgl = waktu && !Number.isNaN(waktu.getTime())
    ? `${waktu.getDate()} ${HARI_BULAN[waktu.getMonth()]} ${waktu.getFullYear()}` : '';
  const bagian = [bersih(nama) || 'Laporan', bersih(cabang), tgl].filter(Boolean);
  return `Laporan ${bagian.join(' - ')}`.replace(/^Laporan Laporan/, 'Laporan').slice(0, 150).trim();
}
