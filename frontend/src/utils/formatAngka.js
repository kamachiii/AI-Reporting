// Satu formatter angka ringkas untuk blok, KPI, ringkasan, dan sumbu grafik (review 3.10, CR-H10/TD-14).
//
// Sebelumnya ada tiga rumus: sumbu grafik (1 desimal, "Rp -1,2 jt"), blok/KPI (2 desimal, "Rp -1,23 jt"), dan
// ringkasan otomatis (toFixed, tanpa pemisah ribuan, "-Rp 1,23 Juta"). Nilai yang sama tampil berbeda di satu
// kartu jawaban. Kini bagian angka selalu sama: maksimal 2 desimal, format id-ID, tanda minus sebelum "Rp"
// (sama dengan sel tabel). Yang boleh berbeda hanya gaya satuan: pendek (jt, M, T) untuk blok/KPI/sumbu,
// panjang (Juta, Miliar, Triliun) untuk kalimat ringkasan. Sel tabel tetap memakai angka utuh
// (`exactNumbers.formatNumericCell`) karena sel adalah bukti, bukan label ringkas.

export function angkaID(nilai, maksPecahan = 2) {
  const n = Number(nilai);
  if (!Number.isFinite(n)) return '—';
  return new Intl.NumberFormat('id-ID', { maximumFractionDigits: maksPecahan }).format(n);
}

/**
 * Angka utuh id-ID dari teks atau angka. Bilangan bulat panjang (kuota token) dipertahankan persis lewat BigInt;
 * selain itu dibulatkan tanpa desimal. Nilai kosong atau bukan angka memakai `kosong`.
 */
export function angkaPersis(nilai, kosong = '—') {
  if (nilai === null || nilai === undefined || nilai === '') return kosong;
  const teks = String(nilai).trim();
  if (/^-?\d+$/.test(teks)) return new Intl.NumberFormat('id-ID').format(BigInt(teks));
  const n = Number(teks);
  return Number.isFinite(n) ? new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 }).format(n) : kosong;
}

/** Angka kompak id-ID untuk sumbu dan kartu ringkas (1,2 jt, 3 rb). Nilai kosong dibaca 0. */
export function angkaKompak(nilai) {
  return new Intl.NumberFormat('id-ID', { notation: 'compact', maximumFractionDigits: 1 }).format(Number(nilai || 0));
}

const SATUAN = {
  pendek: [[1e12, 'T'], [1e9, 'M'], [1e6, 'jt']],
  panjang: [[1e12, 'Triliun'], [1e9, 'Miliar'], [1e6, 'Juta']],
};

const bulat2 = (x) => Math.round(x * 100) / 100;

/**
 * Angka ringkas. `uang` menambah "Rp", `gaya` memilih satuan pendek/panjang, `ribuan` memakai "rb" di bawah
 * satu juta (hanya untuk label sumbu yang sempit). Di bawah satuan terkecil, uang ditulis bulat dan angka lain
 * dengan maksimal 2 desimal.
 */
export function nominalRingkas(nilai, { uang = false, gaya = 'pendek', ribuan = false } = {}) {
  const n = Number(nilai);
  if (nilai === null || nilai === undefined || nilai === '' || !Number.isFinite(n)) return '—';
  const besar = Math.abs(n);
  const daftar = ribuan && gaya === 'pendek' ? [...SATUAN.pendek, [1e3, 'rb']] : SATUAN[gaya] || SATUAN.pendek;
  let i = daftar.findIndex(([faktor]) => besar >= faktor);
  // Naik satu satuan bila pembulatan mencapai 1.000: 999.995.000 menjadi "1 M", bukan "1.000 jt".
  if (i > 0 && bulat2(besar / daftar[i][0]) >= 1000) i -= 1;
  const satuan = i >= 0 ? daftar[i] : null;
  const isi = satuan ? `${angkaID(besar / satuan[0], 2)} ${satuan[1]}` : angkaID(besar, uang ? 0 : 2);
  return `${n < 0 ? '-' : ''}${uang ? 'Rp ' : ''}${isi}`;
}
