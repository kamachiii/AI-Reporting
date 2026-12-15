// Logika murni tabel admin: urutan, pencarian, dan posisi menu. Dipakai bersama oleh semua tabel supaya
// perilakunya sama dan bisa diuji tanpa merender komponen.

/**
 * Membandingkan dua nilai sel. Angka dan boolean dibandingkan sebagai angka, selebihnya sebagai teks tanpa
 * membedakan huruf besar/kecil. Nilai kosong (null/undefined) dianggap teks kosong sehingga berada di awal.
 */
export function bandingkan(a, b) {
  const x = a === true || a === false ? Number(a) : (a ?? '');
  const y = b === true || b === false ? Number(b) : (b ?? '');
  if (typeof x === 'number' && typeof y === 'number') return x - y;
  const tx = String(x).toLowerCase();
  const ty = String(y).toLowerCase();
  if (tx < ty) return -1;
  if (tx > ty) return 1;
  return 0;
}

/** Klik judul kolom: kolom baru mulai naik; kolom yang sama dan sedang naik berbalik turun. */
export function ubahUrutan(urutan, kunci) {
  const arah = urutan.key === kunci && urutan.direction === 'asc' ? 'desc' : 'asc';
  return { key: kunci, direction: arah };
}

/**
 * Mengurutkan salinan daftar. `akses` memetakan kunci kolom ke fungsi pengambil nilai bila kolom itu tidak
 * sama dengan properti barisnya (kolom turunan seperti status koneksi). Sort stabil, jadi baris bernilai sama
 * tetap pada urutan semula.
 */
export function urutkan(items, urutan, akses = {}) {
  const ambil = akses[urutan.key] || ((item) => item?.[urutan.key]);
  const tanda = urutan.direction === 'desc' ? -1 : 1;
  return [...items].sort((a, b) => tanda * bandingkan(ambil(a), ambil(b)));
}

/** Benar bila salah satu nilai memuat kata kunci (tanpa membedakan huruf). Kata kunci kosong cocok dengan semua. */
export function cocokCari(kataKunci, nilai) {
  const q = String(kataKunci || '').trim().toLowerCase();
  if (!q) return true;
  return nilai.some((v) => v !== null && v !== undefined && String(v).toLowerCase().includes(q));
}

/**
 * Posisi menu melayang (pojok kiri-atas) di bawah tombol pemicunya. Menu dirapatkan ke tepi kanan tombol,
 * tetap di dalam layar, dan membuka ke atas bila tidak muat di bawah.
 */
export function posisiMenu({ rect, lebarMenu, tinggiMenu, layar, jarak = 8 }) {
  const left = Math.max(jarak, Math.min(rect.right - lebarMenu, layar.lebar - lebarMenu - jarak));
  const top = rect.bottom + tinggiMenu + jarak <= layar.tinggi
    ? rect.bottom + 2
    : Math.max(jarak, rect.top - tinggiMenu - 2);
  return { top, left };
}
