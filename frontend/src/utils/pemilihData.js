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
