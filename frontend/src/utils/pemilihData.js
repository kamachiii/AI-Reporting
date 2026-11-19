// Penyaring daftar pilihan untuk pemilih bermodal (perusahaan, cabang, model).
//
// Dipisah dari komponennya supaya aturan pencocokan bisa diuji tanpa DOM:
// pencarian harus menemukan kode teknis ("CMP_01") maupun nama yang dibaca
// admin ("AutoDealer Corp"), tanpa peduli huruf besar-kecil.

export function saringPilihan(pilihan, kata) {
  const pola = (kata || '').trim().toLowerCase();
  if (!pola) return pilihan || [];
  return (pilihan || []).filter((item) => {
    const teks = [item?.label, item?.hint, item?.value, item?.keterangan]
      .filter(Boolean).join(' ').toLowerCase();
    return pola.split(/\s+/).every((potong) => teks.includes(potong));
  });
}

// Label yang ditampilkan pada tombol pemicu. Nilai kosong berarti "semua"
// (mis. cakupan semua cabang) sehingga memakai `cadangan`.
export function labelTerpilih(pilihan, nilai, cadangan = '') {
  if (nilai === '' || nilai === null || nilai === undefined) return cadangan;
  const ketemu = (pilihan || []).find((item) => String(item.value) === String(nilai));
  return ketemu ? ketemu.label : cadangan;
}

// Dua huruf untuk lingkaran monogram di kartu pilihan. Nama dua kata memakai
// huruf awal kata pertama dan terakhir ("AutoDealer Corp" -> AC); satu kata
// memakai dua huruf pertamanya ("Localhost" -> LO). Pemisah garis bawah dan
// tanda hubung diperlakukan seperti spasi supaya "user_jkt" -> UJ, bukan US
// yang sama untuk semua akun "user_*".
export function inisial(item) {
  const bagian = String(item?.label || item?.value || '')
    .trim().split(/[\s_-]+/).filter((k) => /[a-z0-9]/i.test(k[0] || ''));
  if (!bagian.length) return '?';
  if (bagian.length >= 2) {
    const akhir = bagian[bagian.length - 1];
    // Bagian angka ("01" pada CMP_01) memakai digit terakhir supaya monogram
    // jadi C1, bukan C0 yang terlihat seperti nol.
    const hurufAkhir = /^\d/.test(akhir) ? akhir[akhir.length - 1] : akhir[0];
    return (bagian[0][0] + hurufAkhir).toUpperCase();
  }
  return bagian[0].slice(0, 2).toUpperCase();
}
