// Logika murni tab Role Perusahaan (tanpa React/DOM): turunan pilihan kategori, bentuk badan permintaan,
// dan hitungan tinggi kartu. Dipindah apa adanya dari RolePerusahaanTab.jsx; diuji di tests/rolePerusahaan.test.js.
import {
  diffKategori, efektifDenganTolak, gabungScope, idUntukSimpan, kategoriEfektif,
} from './kategoriIzin.js';

// Baris yang cocok dengan kata kunci (tanpa leluhur yang hanya ikut tampil sebagai konteks).
// Inilah sasaran aksi massal "pilih semua hasil" / "kosongkan hasil".
export function cariHasil(datar, cari) {
  const pola = (cari || '').trim().toLowerCase();
  if (!pola) return [];
  return datar.filter(
    (node) => `${node.nama || ''} ${node.kode || ''}`.toLowerCase().includes(pola),
  );
}

// Berapa id dalam `ids` (subtree satu simpul) yang sedang dipilih.
export function hitungTerpilih(ids, dipilih) {
  return ids.filter((id) => dipilih.has(id)).length;
}

// 'penuh' bila seluruh subtree dipilih, 'sebagian' bila sebagian, 'kosong' bila tidak ada.
export function statusSubtree(ids, dipilih) {
  const terpilih = hitungTerpilih(ids, dipilih);
  if (terpilih === ids.length) return 'penuh';
  return terpilih > 0 ? 'sebagian' : 'kosong';
}

// Salinan `prev` dengan `ids` ditambahkan (tambah=true) atau dibuang.
export function ubahIds(prev, ids, tambah) {
  const next = new Set(prev);
  for (const id of ids) {
    if (tambah) next.add(id); else next.delete(id);
  }
  return next;
}

// Salinan `prev` dengan satu id dibalik: ada -> dibuang, tidak ada -> ditambah.
export function balikId(prev, id) {
  const next = new Set(prev);
  if (next.has(id)) next.delete(id); else next.add(id);
  return next;
}

// Kategori yang benar-benar terbuka untuk satu cakupan. Semua cabang: izin itu sendiri (beserta turunannya).
// Satu cabang: hak semua cabang yang tersimpan DITAMBAH hak cabang itu, lalu kategori yang dicabut di cabang itu
// ditutup (cabut selalu menang). Sama dengan aturan backend; dipakai untuk angka "efektif" di layar dan dialog simpan.
export function efektifCakupan({ kategori, branch, izin, tolak, grant }) {
  const sendiri = kategoriEfektif(kategori, izin);
  if (!branch) return sendiri;
  const semuaCabang = grant?.semua_cabang;
  const izinSemua = Array.isArray(semuaCabang) ? semuaCabang : (semuaCabang?.izin || []);
  const semua = kategoriEfektif(kategori, new Set(izinSemua));
  return efektifDenganTolak(kategori, gabungScope(semua, sendiri), kategoriEfektif(kategori, tolak || new Set()));
}

// Efek gabungan untuk cabang terpilih dari pilihan yang sedang tampil (dipilih = hak cabang itu saat mode cabang).
export function hitungEfektifCabang({ kategori, branch, dipilih, ditolak, grant }) {
  return efektifCakupan({ kategori, branch, izin: dipilih, tolak: ditolak, grant });
}

// Isi dialog konfirmasi simpan: selisih izin/cabut, angka efektif sebelum (yang tersimpan) dan sesudah, dan id yang dikirim.
export function susunKonfirmasi({
  kategori, branch, awal, awalTolak, ditolak, simpanIds, grant,
}) {
  const tolakIds = branch ? idUntukSimpan(kategori, ditolak) : [];
  return {
    scope: branch ? `cabang ${branch}` : 'semua cabang',
    diff: diffKategori(kategori, new Set(idUntukSimpan(kategori, awal)), new Set(simpanIds)),
    diffTolak: diffKategori(kategori, new Set(branch ? idUntukSimpan(kategori, awalTolak) : []), new Set(tolakIds)),
    efektifAwal: efektifCakupan({ kategori, branch, izin: awal, tolak: awalTolak, grant }).size,
    efektifBaru: efektifCakupan({ kategori, branch, izin: new Set(simpanIds), tolak: ditolak, grant }).size,
    ids: simpanIds,
    tolakIds,
  };
}

// Badan PUT hak kategori. Dikunci oleh tests/komponen/halaman/RolePerusahaanTab.spec.jsx.
export function badanSimpanHak({ company, branch, konfirmasi }) {
  return {
    company_code: company,
    branch_code: branch || null,
    izin_ids: konfirmasi.ids,
    tolak_ids: konfirmasi.tolakIds,
  };
}

// Badan pembuatan role perusahaan: semua isian dipangkas.
export function badanBuatRole(company, form) {
  return {
    company_code: company,
    role: form.role.trim(),
    label: form.label.trim(),
    description: form.description.trim(),
  };
}

// Setelan role dari server: mode cabang hanya 'all' atau 'own'; kolom yang ditutup selalu berupa larik.
export function cakupanDariServer(data) {
  return {
    allowed_branches_mode: data?.allowed_branches_mode === 'all' ? 'all' : 'own',
    denied_columns: Array.isArray(data?.denied_columns) ? data.denied_columns : [],
  };
}

// Tinggi kartu awal sebelum diukur: tinggi jendela dikurangi 420, minimal 420.
export function batasKartuAwal(tinggiJendela) {
  return Math.max(420, tinggiJendela - 420);
}

// Tinggi kartu dari posisinya di layar. `atas` = jarak atas kartu dari awal halaman, `tetap` = tinggi
// bagian tetap kartu (judul, keterangan, saringan, footer). Tidak boleh lebih pendek dari tetap + 240,
// supaya daftar kategori tidak habis di jendela pendek.
export function hitungBatasKartu({ tinggiLayar, atas, tetap }) {
  const ruang = Math.round(tinggiLayar - atas - 24);
  return Math.max(480, ruang, tetap + 240);
}
