// Logika murni tab Kategori Akses (tanpa React/DOM): parameter permintaan, kunci reset, CSV pratinjau aktivasi,
// dan bentuk badan permintaan. Dipindah apa adanya dari KategoriTab.jsx; diuji di tests/kategoriAkses.test.js.
import { idSubtree } from './kategoriIzin.js';

export const UKURAN_HALAMAN = 100;
const BATAS_ID_FILTER = 500;
const KOLOM_CSV = ['role', 'cabang', 'pengguna', 'izin_lama', 'izin_kategori', 'ditutup', 'contoh_ditutup'];

// Identitas satu objek katalog di Map pilihan: tipe + nama tabel huruf kecil.
export function kunciObjek(item) {
  return `${item.tipe}|${item.tabel.toLowerCase()}`;
}

// Keadaan awal tab dari query string: ?sumber=..&sub=terpetakan&hal=..
export function keadaanAwalDariUrl(searchParams) {
  return {
    sumberId: searchParams.get('sumber') || '',
    subTab: searchParams.get('sub') === 'terpetakan' ? 'terpetakan' : 'katalog',
    offset: Math.max(0, Number(searchParams.get('hal') || 0)),
  };
}

// Query string dari keadaan tab; nilai bawaan tidak ditulis.
export function paramUrl({ sumberId, subTab, offset }) {
  const next = new URLSearchParams();
  if (sumberId) next.set('sumber', sumberId);
  if (subTab !== 'katalog') next.set('sub', subTab);
  if (offset) next.set('hal', String(offset));
  return next;
}

// Parameter daftar katalog (objek sumber). `cari` dipangkas dan hanya dikirim bila tidak kosong.
export function paramKatalog({ limit = UKURAN_HALAMAN, offset, hanyaBelum, cari, tipe }) {
  const params = { limit, offset, hanya_belum: hanyaBelum };
  if (cari.trim()) params.cari = cari.trim();
  if (tipe) params.tipe = tipe;
  return params;
}

// Parameter daftar objek terpetakan, opsional disaring ke sekumpulan kategori.
export function paramTerpetakan({ offset, cari, kategoriFilter }) {
  const params = { limit: UKURAN_HALAMAN, offset };
  if (cari.trim()) params.cari = cari.trim();
  if (kategoriFilter) params.kategori_ids = kategoriFilter.ids.join(',');
  return params;
}

// Saringan "objek di kategori ini": kategori itu dan turunannya, paling banyak 500 id.
export function saringanKategori(node) {
  return { id: node.id, nama: node.nama, ids: idSubtree(node).slice(0, BATAS_ID_FILTER) };
}

// Kunci yang berubah bila salah satu saringan daftar berubah (dipakai mereset halaman dan pilihan).
export function kunciFilter({ sumberId, hanyaBelum, tipe, cariDebounce, subTab, kategoriFilter }) {
  return JSON.stringify([
    sumberId, hanyaBelum, tipe, cariDebounce, subTab, kategoriFilter?.ids?.join(',') ?? '',
  ]);
}

export function jumlahHalaman(total) {
  return Math.max(1, Math.ceil((total || 0) / UKURAN_HALAMAN));
}

export function semuaBarisDipilih(baris, dipilih) {
  return baris.length > 0 && baris.every((i) => dipilih.has(kunciObjek(i)));
}

export function totalObjekSumber(sumber) {
  return sumber.reduce((jumlah, s) => jumlah + (s.ringkasan?.katalog_tabel ?? 0), 0);
}

// Tab pembuka detail sumber: masih ada objek tanpa kategori -> katalog; sudah tuntas -> terpetakan.
export function subTabPembuka(item) {
  return (item?.ringkasan?.belum_dipetakan ?? 0) > 0 ? 'katalog' : 'terpetakan';
}

export function badanKategoriBaru(baru) {
  return {
    nama: baru.nama.trim(),
    kode: baru.kode.trim() || null,
    parent_id: baru.parent ? Number(baru.parent) : null,
  };
}

export function badanPetakan(tujuan, objek) {
  return {
    kategori_id: Number(tujuan),
    objek: objek.map((i) => ({ tipe: i.tipe, tabel: i.tabel, kolom: null })),
    ganti: false,
  };
}

// Objek yang baru dilepas dikelompokkan per kategori asalnya supaya bisa dipetakan kembali (Urungkan).
// Objek tanpa kategori_id dilewati.
export function kelompokkanUrungkan(undoLepas) {
  const perKategori = new Map();
  for (const item of undoLepas) {
    if (!item.kategori_id) continue;
    const daftar = perKategori.get(item.kategori_id) || [];
    daftar.push({ tipe: item.tipe, tabel: item.tabel, kolom: item.kolom || null });
    perKategori.set(item.kategori_id, daftar);
  }
  return perKategori;
}

// CSV dampak aktivasi: satu baris per role (cabang terpilih atau "semua"), lalu satu baris per cabang.
export function csvPratinjau(pratinjau, cabangPratinjau) {
  const baris = [KOLOM_CSV];
  const cabangAktif = cabangPratinjau || 'semua';
  for (const item of pratinjau?.items || []) {
    baris.push([item.role, cabangAktif, item.pengguna, item.lama_jumlah,
      item.kategori_jumlah, item.ditutup_total, (item.ditutup || []).join(' ')]);
    for (const c of item.per_cabang || []) {
      baris.push([item.role, c.branch_code, item.pengguna, item.lama_jumlah,
        c.kategori_jumlah, c.ditutup_total, (c.ditutup || []).join(' ')]);
    }
  }
  return baris.map((row) => row.map((sel) => `"${String(sel ?? '').replaceAll('"', '""')}"`).join(',')).join('\n');
}
