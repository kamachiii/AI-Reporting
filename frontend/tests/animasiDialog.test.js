// Menjaga dialog bawaan browser (<dialog> + showModal) tetap beranimasi.
//
// Dialog native muncul dan hilang seketika: ia tidak punya animasi sendiri, dan
// begitu close() dipanggil elemennya langsung lenyap sehingga animasi keluar
// tidak akan pernah terlihat. Perbaikannya dua bagian, dan keduanya harus ada:
//   1. kelas .dialog-animasi/.dialog-laci di elemen <dialog>-nya, dan
//   2. penutupan yang ditunda selama durasi animasi.
// Karena itu keduanya diperiksa langsung dari kode sumber.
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

const DIALOG_NATIVE = berkasSumber(AKAR)
  .map((jalur) => ({ nama: relative(AKAR, jalur), isi: readFileSync(jalur, 'utf8') }))
  .filter(({ isi }) => isi.includes('showModal('));

test('setiap dialog bawaan browser punya animasi masuk dan keluar', () => {
  assert.ok(DIALOG_NATIVE.length > 0, 'tidak ada dialog bawaan browser yang diperiksa');
  for (const { nama, isi } of DIALOG_NATIVE) {
    assert.match(isi, /dialog-(animasi|laci)/, `${nama} belum memasang kelas animasi dialog`);
    // Penutupan harus ditunda: lewat onClose tertunda, atau lewat .close() yang
    // dijadwalkan setelah durasi animasi.
    const ditunda = /setTimeout\(onClose/.test(isi)
      || /setTimeout\([\s\S]{0,260}?\.close\(\)/.test(isi);
    assert.ok(ditunda, `${nama} belum menahan penutupan untuk animasi keluar`);
  }
});

test('CSS menyediakan animasi untuk dialog dan laci, masuk maupun keluar', () => {
  const css = readFileSync(join(AKAR, 'index.css'), 'utf8');
  assert.match(css, /dialog\.dialog-animasi\[open\]/, 'dialog butuh animasi masuk');
  assert.match(css, /dialog\.dialog-animasi\.dialog-keluar/, 'dialog butuh animasi keluar');
  assert.match(css, /dialog\.dialog-laci\[open\]/, 'laci butuh animasi masuk');
  assert.match(css, /dialog\.dialog-laci\.dialog-keluar/, 'laci butuh animasi keluar');
  assert.match(css, /::backdrop/, 'latar dialog ikut harus beranimasi');
});
