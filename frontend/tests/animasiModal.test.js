// Menjaga semua modal tetap beranimasi saat dibuka DAN ditutup.
//
// Tiga kesalahan yang pernah terjadi dan masing-masing mematikan animasi:
//   1. Modal memakai `AnimatePresence`, tetapi pemanggilnya me-mount secara
//      kondisional (`{buka && <Modal/>}`), sehingga komponennya dilepas
//      seketika dan animasi keluar tidak pernah berjalan.
//   2. Modal dilepas lebih awal lewat `if (!isOpen) return null`, sehingga
//      panel menghilang tanpa memudar.
//   3. Dialog bawaan browser (`<dialog>` + showModal) muncul/hilang seketika
//      karena tidak punya animasi sendiri. (Sudah dilarang sepenuhnya oleh kesehatanKode.test.js.)
//
// Pengecualian bagi modal yang menunda sendiri penutupannya (`setTimeout(onClose, 180)`): modal itu memudarkan
// ModalFrame lebih dulu, baru meminta pemanggil melepasnya, jadi pemasangan kondisional tidak mematikan animasinya.
//
// Tidak satu pun terlihat dari tes unit biasa: halamannya tetap berfungsi,
// hanya kehilangan animasi. Karena itu diperiksa langsung dari kode sumber.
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

const SEMUA = berkasSumber(AKAR).map((jalur) => ({
  jalur,
  nama: relative(AKAR, jalur),
  isi: readFileSync(jalur, 'utf8'),
}));

const MENUNDA_SENDIRI = (isi) => /setTimeout\(onClose/.test(isi);

/** Nama komponen modal yang memakai wadah bersama ModalFrame dan tidak menunda penutupannya sendiri. */
const MODAL_FRAME = SEMUA.flatMap(({ nama, isi }) => {
  if (!isi.includes('<ModalFrame') || MENUNDA_SENDIRI(isi)) return [];
  const cocok = isi.match(/export default function (\w+)/);
  return cocok ? [{ nama, komponen: cocok[1] }] : [];
});

test('modal tidak dilepas sendiri dengan if (!isOpen) return null', () => {
  const pelanggaran = [];
  for (const { nama, isi } of SEMUA) {
    if (!isi.includes('<ModalFrame') || MENUNDA_SENDIRI(isi)) continue;
    isi.split('\n').forEach((baris, indeks) => {
      if (/if\s*\(\s*!isOpen\s*\)\s*return\s+null/.test(baris)) {
        pelanggaran.push(`${nama}:${indeks + 1}`);
      }
    });
  }
  assert.deepEqual(pelanggaran, [], `modal menghilang tanpa animasi: ${pelanggaran.join(', ')}`);
});

test('pemanggil tidak me-mount modal ber-ModalFrame secara kondisional', () => {
  // `{buka && <CompanyModal/>}` melepas komponen seketika saat ditutup; animasi
  // keluarnya tidak akan pernah tampil, sebaik apa pun isi modalnya.
  const pelanggaran = [];
  for (const { nama, isi } of SEMUA) {
    const baris = isi.split('\n');
    baris.forEach((satu, indeks) => {
      if (!/^\s*\{[\w.!?]+ && \(?\s*$/.test(satu)) return;
      const berikut = `${baris[indeks + 1] || ''}${baris[indeks + 2] || ''}`;
      for (const modal of MODAL_FRAME) {
        if (berikut.includes(`<${modal.komponen}`)) {
          pelanggaran.push(`${nama}:${indeks + 1} -> ${modal.komponen}`);
        }
      }
    });
  }
  assert.deepEqual(pelanggaran, [], `modal di-mount kondisional: ${pelanggaran.join(', ')}`);
});

test('tidak ada modal yang masih memakai AnimatePresence', () => {
  // AnimatePresence hanya bisa memainkan animasi keluar bila komponennya masih
  // ter-mount; pola pemanggil di proyek ini tidak menjamin itu. Wadah bersama
  // ModalFrame yang mengurusnya.
  //
  // Dikecualikan: AnimatePresence untuk laci/sidebar di halaman chat, yang
  // kondisinya berada DI DALAM AnimatePresence sehingga anaknya tetap ter-mount
  // selama animasi keluar berjalan.
  const pelanggaran = SEMUA
    .filter(({ isi }) => isi.includes('<AnimatePresence') && isi.includes('fixed inset-0'))
    .map(({ nama }) => nama);
  assert.deepEqual(pelanggaran, [], `masih memakai AnimatePresence: ${pelanggaran.join(', ')}`);
});

test('modalFrame memakai transisi masuk dan keluar, bukan animasi sekali jalan', () => {
  const isi = readFileSync(join(AKAR, 'components/Admin/common/ModalFrame.jsx'), 'utf8');
  // Elemen harus dilepas lewat pewaktu, bukan menunggu callback animasi:
  // callback yang tidak pernah datang adalah penyebab overlay menelan klik.
  assert.match(isi, /setTimeout\(/, 'modal harus dilepas lewat pewaktu');
  assert.match(isi, /transition: `opacity/, 'panel harus punya transisi opasitas');
  assert.match(isi, /scale\(0\.96\)/, 'panel harus menyusut saat keluar');
  // Review 4.9: warna scrim dari token tema; alfa tetap mengikuti `aktif` sehingga transisi warna latar berjalan.
  assert.match(isi, /backgroundColor: `color-mix\(in srgb, var\(--color-scrim\) \$\{aktif \? latar : 0\}%, transparent\)`/, 'latar harus menggelap bertahap');
  assert.match(isi, /latar = 50,/, 'kegelapan latar bawaan tetap 50%');
});
