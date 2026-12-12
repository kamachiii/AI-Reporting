// Berapa kolom tabel yang belum terlihat di wadah yang bisa digeser: (sebagian besar) di luar batas kiri/kanan
// wadah, atau tertutup kolom aksi yang menempel di kanan (kolom itu sendiri selalu terlihat, jadi tidak dihitung).
export function hitungKolomTersembunyi(wadah, gaya = (el) => getComputedStyle(el)) {
  if (!wadah || wadah.scrollWidth <= wadah.clientWidth + 1) return 0;
  const kepala = [...wadah.querySelectorAll('thead th')];
  if (kepala.length === 0) return 0;
  const batas = wadah.getBoundingClientRect();
  const terakhir = kepala[kepala.length - 1];
  const menempel = gaya(terakhir).position === 'sticky';
  const kanan = batas.right - (menempel ? terakhir.getBoundingClientRect().width : 0);
  return kepala.filter((th) => {
    if (menempel && th === terakhir) return false;
    // Tersembunyi bila yang terlihat kurang dari separuh lebarnya; tepi yang sedikit tertutup tidak dihitung.
    const kotak = th.getBoundingClientRect();
    const terlihat = Math.min(kotak.right, kanan) - Math.max(kotak.left, batas.left);
    return terlihat < kotak.width / 2;
  }).length;
}
