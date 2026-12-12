import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { judulInsiden } from '../src/utils/errorIncident.js';
import { failureHeading } from '../src/utils/errorChat.js';

test('judul insiden memakai label kode sebab yang dikenal', () => {
  assert.equal(judulInsiden({ reason_code: 'access_denied', summary: 'Kegagalan aplikasi perlu ditinjau.' }), 'Akses Data Ditolak');
});

test('kode yang belum dikenal dibaca apa adanya', () => {
  assert.equal(judulInsiden({ reason_code: 'kode_baru_contoh' }), 'Kode baru contoh');
});

// Kode galat yang dikirim backend harus punya judul berbahasa Indonesia; tanpa ini judul insiden
// jatuh ke kode mentah berbahasa Inggris ("Query check failed").
test('setiap kode galat backend punya judul', () => {
  const akar = fileURLToPath(new URL('../../backend/app/', import.meta.url));
  const kode = new Set();
  const telusur = (dir) => {
    for (const nama of readdirSync(dir, { withFileTypes: true })) {
      const jalur = join(dir, nama.name);
      if (nama.isDirectory()) { if (nama.name !== '__pycache__') telusur(jalur); continue; }
      if (!nama.name.endsWith('.py')) continue;
      const isi = readFileSync(jalur, 'utf8');
      for (const m of isi.matchAll(/(?:\bcode|reason_code)\s*[=:]\s*['"]([a-z_]+)['"]/g)) kode.add(m[1]);
      for (const m of isi.matchAll(/\bfailure\(\s*['"]([a-z_]+)['"]/g)) kode.add(m[1]);
    }
  };
  telusur(akar);
  assert.ok(kode.size >= 10, `kode backend terbaca ${kode.size}`);
  const tanpaJudul = [...kode].filter((k) => failureHeading({ code: k }) === 'Permintaan Belum Selesai').sort();
  assert.deepEqual(tanpaJudul, []);
});

test('tanpa kode, judul jatuh ke ringkasan', () => {
  assert.equal(judulInsiden({ summary: 'Kegagalan aplikasi perlu ditinjau.' }), 'Kegagalan aplikasi perlu ditinjau.');
  assert.equal(judulInsiden(null), 'Kegagalan aplikasi');
});
