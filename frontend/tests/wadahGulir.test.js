// Wadah gulir yang membungkus tabel harus menjadi acuan posisi (`relative`).
//
// Anak berposisi `absolute` — teks `sr-only` untuk pembaca layar, penanda,
// menu tindakan — mencari induk terdekat yang berposisi. Kalau wadah gulirnya
// tidak `relative`, anak itu lolos ke halaman: isinya memang tidak terlihat,
// tetapi lebarnya menambah lebar dokumen sehingga SELURUH halaman bisa digeser
// ke samping di layar sempit. Gejalanya halus — tabelnya sendiri tampak normal
// dan baru terasa saat halaman bergeser tanpa sebab — jadi diperiksa dari kode.
//
// Yang diperiksa hanya wadah yang LANGSUNG membungkus <table> (baris berikutnya
// diawali <table>), karena di situlah `sr-only` dan menu baris berada.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import test from 'node:test';
import assert from 'node:assert/strict';

const AKAR = new URL('../src', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');

function berkasSumber(direktori) {
  const hasil = [];
  for (const nama of readdirSync(direktori)) {
    const jalur = join(direktori, nama);
    if (statSync(jalur).isDirectory()) {
      hasil.push(...berkasSumber(jalur));
    } else if (/\.jsx$/.test(nama)) {
      hasil.push(jalur);
    }
  }
  return hasil;
}

test('wadah gulir yang membungkus tabel selalu berposisi relative', () => {
  const pelanggaran = [];
  for (const jalur of berkasSumber(AKAR)) {
    const nama = relative(AKAR, jalur);
    const baris = readFileSync(jalur, 'utf8').split('\n');
    baris.forEach((isi, indeks) => {
      if (!isi.includes('overflow-x-auto')) return;
      if (!/class(Name)?=/.test(isi)) return;
      // Baris berikutnya yang tidak kosong harus berupa <table ...>.
      let lanjut = indeks + 1;
      while (lanjut < baris.length && !baris[lanjut].trim()) lanjut += 1;
      if (!/^\s*<table\b/.test(baris[lanjut] || '')) return;
      if (/\brelative\b/.test(isi)) return;
      pelanggaran.push(`${nama}:${indeks + 1}`);
    });
  }
  assert.deepEqual(pelanggaran, [], `wadah tabel tanpa relative: ${pelanggaran.join(', ')}`);
});
