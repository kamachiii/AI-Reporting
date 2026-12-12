import test from 'node:test';
import assert from 'node:assert/strict';
import { hitungKolomTersembunyi } from '../src/utils/kolomTabel.js';

const kotak = (left, right) => ({ getBoundingClientRect: () => ({ left, right, width: right - left }) });
function wadah({ lebar, isi, kolom, menempel = false }) {
  const kepala = kolom.map(([kiri, kanan]) => ({ ...kotak(kiri, kanan), menempel: false }));
  if (menempel) kepala[kepala.length - 1].menempel = true;
  return {
    wadah: { scrollWidth: isi, clientWidth: lebar, querySelectorAll: () => kepala, ...kotak(0, lebar) },
    gaya: (el) => ({ position: el.menempel ? 'sticky' : 'static' }),
  };
}

test('tabel yang muat tidak punya kolom tersembunyi', () => {
  const { wadah: w, gaya } = wadah({ lebar: 800, isi: 800, kolom: [[0, 400], [400, 800]] });
  assert.equal(hitungKolomTersembunyi(w, gaya), 0);
});

test('kolom di luar batas kanan dihitung', () => {
  const { wadah: w, gaya } = wadah({ lebar: 300, isi: 600, kolom: [[0, 250], [250, 450], [450, 600]] });
  assert.equal(hitungKolomTersembunyi(w, gaya), 2);
});

test('kolom yang tertutup kolom aksi menempel ikut dihitung, kolom aksinya tidak', () => {
  // Kolom aksi menempel di 220–300; kolom kedua (200–260) tertutup sebagian olehnya.
  const { wadah: w, gaya } = wadah({ lebar: 300, isi: 700, kolom: [[0, 200], [200, 260], [220, 300]], menempel: true });
  assert.equal(hitungKolomTersembunyi(w, gaya), 1);
});

test('kolom yang hanya tepinya tertutup tetap dianggap terlihat', () => {
  // Kolom kedua 150–230, kolom aksi menempel 220–300: yang tertutup hanya 10 dari 80 px.
  const { wadah: w, gaya } = wadah({ lebar: 300, isi: 700, kolom: [[0, 150], [150, 230], [220, 300], [300, 400]], menempel: false });
  assert.equal(hitungKolomTersembunyi(w, gaya), 1);
});

test('wadah kosong atau tanpa kepala tabel aman', () => {
  assert.equal(hitungKolomTersembunyi(null), 0);
  const { wadah: w, gaya } = wadah({ lebar: 300, isi: 700, kolom: [] });
  assert.equal(hitungKolomTersembunyi(w, gaya), 0);
});
