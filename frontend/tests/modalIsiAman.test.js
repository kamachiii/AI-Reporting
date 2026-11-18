// Isi modal tidak boleh membaca data yang sudah dikosongkan pemanggil.
//
// ModalFrame menahan elemennya selama durasi animasi keluar (supaya panel
// memudar, bukan hilang seketika). Dua akibat yang menjebak:
//
//   1. Isi modal dirender sekali lagi SESUDAH pemanggil mengosongkan datanya,
//      mis. `setKonfirmasi(null)`.
//   2. Lebih halus: children adalah PROP, jadi React mengevaluasi JSX-nya
//      LEBIH DULU daripada ModalFrame sempat `return null`. Optional chaining
//      tidak menolong — nilainya memang sudah dibaca sebelum ada penjaga.
//
// Karena itu syaratnya bukan "pakai ?." melainkan "bungkus isi dengan
// penjaga": `{data && (...)}`. Nilai turunan seperti `useTerakhir(x)` juga
// bernilai null saat x null, jadi ia ikut diperiksa.

import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import assert from 'node:assert/strict';

const AKAR = new URL('../src/components/Admin', import.meta.url)
  .pathname.replace(/^\/([A-Za-z]:)/, '$1');

function berkasJsx(direktori, hasil = []) {
  for (const nama of readdirSync(direktori)) {
    const jalur = join(direktori, nama);
    if (statSync(jalur).isDirectory()) berkasJsx(jalur, hasil);
    else if (nama.endsWith('.jsx')) hasil.push(jalur);
  }
  return hasil;
}

// Nama yang bisa bernilai null/undefined: state yang diinisialisasi null, dan
// nilai turunan useTerakhir(...) (null selama sumbernya null).
function namaBisaKosong(teks) {
  const nama = new Set();
  for (const c of teks.matchAll(/(?:const|let)\s+\[(\w+)[^\]]*\]\s*=\s*useState\(null\)/g)) {
    nama.add(c[1]);
  }
  for (const c of teks.matchAll(/(?:const|let)\s+(\w+)\s*=\s*useTerakhir\(/g)) {
    nama.add(c[1]);
  }
  return [...nama];
}

function blokModal(teks, awal) {
  const akhir = teks.indexOf('</ModalFrame>', awal);
  return akhir === -1 ? teks.slice(awal) : teks.slice(awal, akhir);
}

// Penjaga yang sah: `{x && (`, `x ? …` (ternary), atau early return
// `if (!x) return null;` sebelum ModalFrame — ketiganya membuat React tidak
// pernah mengevaluasi isi modal ketika datanya kosong.
function dijaga(teks, blok, awalBlok, nama) {
  if (new RegExp(`\\{\\s*${nama}\\s*&&\\s*\\(`).test(blok)) return true;
  const sebelum = teks.slice(0, awalBlok);
  if (new RegExp(`if\\s*\\(\\s*!\\s*${nama}\\s*\\)\\s*return`).test(sebelum)) return true;
  // Ternary: setiap pemakaian `nama.` harus berada di cabang benar sebuah
  // `nama ?`. Diperiksa per kemunculan supaya tidak meloloskan pemakaian liar
  // di tempat lain pada modal yang sama.
  const pola = new RegExp(`(?<![\\w$?.])${nama}\\.`, 'g');
  for (const pakai of blok.matchAll(pola)) {
    const depan = blok.slice(0, pakai.index);
    const guard = depan.lastIndexOf(`${nama} ?`);
    if (guard === -1) return false;
    // `)}` di antara penjaga dan pemakaian berarti cabang itu sudah ditutup.
    if (depan.slice(guard).includes(')}')) return false;
  }
  return true;
}

test('isi ModalFrame dibungkus penjaga untuk data yang bisa kosong', () => {
  const pelanggar = [];

  for (const berkas of berkasJsx(AKAR)) {
    const teks = readFileSync(berkas, 'utf8');
    if (!teks.includes('<ModalFrame')) continue;
    const nama = namaBisaKosong(teks);
    if (!nama.length) continue;

    for (const cocok of teks.matchAll(/<ModalFrame/g)) {
      const blok = blokModal(teks, cocok.index);
      for (const n of nama) {
        const dipakai = new RegExp(`(?<![\\w$?.])${n}\\.`).test(blok);
        if (!dipakai) continue;
        if (!dijaga(teks, blok, cocok.index, n)) {
          pelanggar.push(
            `${berkas.split(/[\\/]/).pop()}: '${n}.' dibaca di dalam ModalFrame`
            + ` tanpa penjaga {${n} && (...)}`,
          );
        }
      }
    }
  }

  assert.deepEqual(pelanggar, [],
    'Children ModalFrame dievaluasi sebelum ModalFrame bisa mengembalikan null, '
    + 'jadi data kosong langsung melempar dan seluruh tab jatuh ke layar galat. '
    + 'Bungkus isi dengan penjaga:\n  ' + pelanggar.join('\n  '));
});

test('pemindai benar-benar menemukan modal dan nama yang bisa kosong', () => {
  const berkas = berkasJsx(AKAR).map((b) => [b, readFileSync(b, 'utf8')]);
  const modal = berkas.filter(([, t]) => t.includes('<ModalFrame')).length;
  const nama = berkas.reduce((n, [, t]) => n + namaBisaKosong(t).length, 0);
  assert.ok(modal >= 8, `hanya ${modal} berkas bermodal ditemukan`);
  assert.ok(nama >= 4, `hanya ${nama} nama bisa-kosong ditemukan; pemindai meleset`);
});
