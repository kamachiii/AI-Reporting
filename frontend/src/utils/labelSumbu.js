// Aturan label sumbu-X grafik kategori.
//
// Sampai 14 kategori (mis. 12 bulan) semua label tampil; recharts bawaannya melewati
// label bila ruang sempit sehingga bulan tertentu tampak hilang dari grafik. Lebih dari
// 8 label dimiringkan supaya tidak saling menimpa. Di atas 14 kategori perilaku bawaan
// (label awal dan akhir dipertahankan) dipakai.
export const MAKS_KATEGORI_SEMUA_LABEL = 14;
export const MIRING_DI_ATAS = 8;

export function aturanLabelSumbuX(jumlahKategori) {
  const jumlah = Number.isFinite(jumlahKategori) ? jumlahKategori : 0;
  const semua = jumlah > 0 && jumlah <= MAKS_KATEGORI_SEMUA_LABEL;
  const miring = semua && jumlah > MIRING_DI_ATAS;
  return {
    interval: semua ? 0 : 'preserveStartEnd',
    angle: miring ? -30 : 0,
    textAnchor: miring ? 'end' : 'middle',
    height: miring ? 52 : 30,
  };
}
