import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ROLE_METADATA, SECURITY_PRESETS, validateColumnPattern } from '../src/components/Admin/roles/roleConstants.js';

const akarBackend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', 'backend');
const berkasRoleGuard = path.join(akarBackend, 'app', 'services', 'role_guard.py');
const opsiBackend = { skip: fs.existsSync(berkasRoleGuard) ? false : 'Direktori backend/ tidak ada (frontend dijalankan terpisah).' };

test('validateColumnPattern menerima tabel.kolom, kolom polos, dan pola prefix_*', () => {
  for (const pola of ['untt_penjualan.hjpokok', '_privat.kolom', 'untt_*', ' srvt_* ', '_*']) {
    assert.deepEqual(validateColumnPattern(pola), { valid: true, error: null }, pola);
  }
});

// Kolom polos (tanpa tabel) ditolak backend (_NAMA_KOLOM_RE di routers/admin/roles.py), jadi harus ditolak sejak di form.
test('validateColumnPattern menolak kosong, kolom tanpa tabel, spasi, dan sintaks yang tidak dikenal', () => {
  for (const pola of ['', '   ', null, undefined]) {
    assert.equal(validateColumnPattern(pola).valid, false);
    assert.match(validateColumnPattern(pola).error, /tidak boleh kosong/);
  }
  for (const pola of ['nama', 'a.b.c', 'tabel.', '.kolom', '9tabel.kolom', 'tabel kolom', 'tabel-kolom', '*', 'a*b_*', 'untt_**', '*_*']) {
    const hasil = validateColumnPattern(pola);
    assert.equal(hasil.valid, false, pola);
    assert.ok(hasil.error, pola);
  }
});

test('setiap kolom pada preset keamanan lolos validasi yang sama dengan input admin', () => {
  for (const preset of SECURITY_PRESETS) {
    assert.ok(preset.columns.length > 0, preset.id);
    for (const kolom of preset.columns) {
      assert.equal(validateColumnPattern(kolom).valid, true, `${preset.id}: ${kolom}`);
    }
  }
});

test('preset keamanan punya id unik dan teks lengkap', () => {
  const id = SECURITY_PRESETS.map(preset => preset.id);
  assert.equal(new Set(id).size, id.length);
  for (const preset of SECURITY_PRESETS) {
    assert.ok(preset.title && preset.desc, preset.id);
    assert.equal(new Set(preset.columns).size, preset.columns.length, `${preset.id} punya kolom ganda`);
  }
});

test('metadata role lengkap dan cakupan bawaannya salah satu dari all atau own', () => {
  for (const [role, meta] of Object.entries(ROLE_METADATA)) {
    for (const medan of ['title', 'category', 'department', 'desc', 'badgeClass']) {
      assert.ok(meta[medan], `${role}.${medan}`);
    }
    assert.ok(['all', 'own'].includes(meta.defaultScope), `${role}.defaultScope`);
  }
});

test('role bisnis di frontend sama dengan BISNIS_ROLES di backend', opsiBackend, () => {
  const sumber = fs.readFileSync(berkasRoleGuard, 'utf8');
  const blok = /BISNIS_ROLES\s*=\s*frozenset\(\{([^}]*)\}\)/.exec(sumber);
  assert.ok(blok, 'BISNIS_ROLES tidak ditemukan di role_guard.py');
  const backend = [...blok[1].matchAll(/"([a-z_]+)"/g)].map(cocok => cocok[1]).sort();
  assert.deepEqual(Object.keys(ROLE_METADATA).sort(), backend);
});
