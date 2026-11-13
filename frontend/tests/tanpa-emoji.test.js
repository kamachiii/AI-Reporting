// Menjaga UI bebas emoji: pengguna menolak emoji karena terasa "AI banget".
// Ikon memakai lucide-react, bukan karakter emoji.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import assert from 'node:assert/strict';

const AKAR = new URL('../src', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const POLA_EMOJI = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{200D}]/u;

function berkasSumber(direktori) {
  const hasil = [];
  for (const nama of readdirSync(direktori)) {
    const jalur = join(direktori, nama);
    if (statSync(jalur).isDirectory()) {
      hasil.push(...berkasSumber(jalur));
    } else if (/\.(jsx?|tsx?|css)$/.test(nama)) {
      hasil.push(jalur);
    }
  }
  return hasil;
}

test('tidak ada emoji di kode frontend', () => {
  const pelanggaran = [];
  for (const jalur of berkasSumber(AKAR)) {
    const isi = readFileSync(jalur, 'utf8');
    isi.split('\n').forEach((baris, indeks) => {
      if (POLA_EMOJI.test(baris)) {
        pelanggaran.push(`${jalur}:${indeks + 1}`);
      }
    });
  }
  assert.deepEqual(pelanggaran, [], `ganti emoji dengan ikon lucide-react: ${pelanggaran.join(', ')}`);
});