// Menjaga agar dua tab tidak mengerjakan pekerjaan yang sama.
//
// Dua kali pemilik proyek menemukan menu kembar yang lolos: dua "Dashboard",
// lalu dua "Pengguna". Tes lama hanya mengunci label Dashboard, jadi duplikat
// berikutnya dengan nama lain tidak tertangkap. Dua penjaga di bawah menjaga
// KELASNYA, bukan satu kejadian.

import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import assert from 'node:assert/strict';

import { TAB_ADMIN } from '../src/utils/tabAdmin.js';
import { TINGKAT, bolehTab, tingkatAdmin } from '../src/utils/aksesAdmin.js';

const AKAR_ADMIN = new URL('../src/components/Admin', import.meta.url)
  .pathname.replace(/^\/([A-Za-z]:)/, '$1');

const adminSistem = { role: 'admin', is_platform_admin: true };
const adminPerusahaan = { is_company_admin: true, admin_branches: [] };
const adminCabang = { is_company_admin: true, admin_branches: ['TST_01'] };
const penggunaBiasa = { role: 'user' };

// ---------------------------------------------------------------- penjaga 1

test('tidak ada dua tab bersubjek sama yang bisa dibuka tingkat admin yang sama', () => {
  for (const tingkat of [adminSistem, adminPerusahaan, adminCabang]) {
    const terlihat = TAB_ADMIN.filter((tab) => bolehTab(tingkat, tab.akses));
    const perSubjek = new Map();
    for (const tab of terlihat) {
      assert.ok(tab.subjek, `tab '${tab.label}' tidak punya subjek`);
      const sudah = perSubjek.get(tab.subjek);
      assert.equal(
        sudah, undefined,
        `dua tab untuk pekerjaan yang sama ('${tab.subjek}'): ` +
        `'${sudah?.label}' dan '${tab.label}'`,
      );
      perSubjek.set(tab.subjek, tab);
    }
  }
});

test('setiap tab menyatakan subjeknya', () => {
  for (const tab of TAB_ADMIN) {
    assert.ok(tab.subjek && tab.subjek.length > 0, `tab '${tab.label}' tanpa subjek`);
  }
});

// ---------------------------------------------------------------- penjaga 2

// Endpoint yang mengubah data. Yang dibaca bersama boleh; yang ditulis tidak.
const POLA_MUTASI = /^(create|update|delete|set|buat|ubah|hapus|simpan|petakan|lepas|grant|revoke|toggle|aktifkan|nonaktif)/i;

// Endpoint mutasi yang memang dipakai lebih dari satu tab, beserta alasannya.
// Daftar ini harus tetap pendek: setiap tambahan berarti ada catatan yang
// dapat diubah dari dua layar dengan aturan yang bisa berbeda.
const DIPAKAI_BERSAMA = {
  createTenant: 'menautkan cabang ke database — lihat catatan di bawah',
  updateTenantDb: 'mengganti database sebuah cabang',
  deleteTenant: 'memutus koneksi cabang dari database',
};

test('endpoint mutasi tidak boleh dipakai dua tab tanpa alasan tertulis', () => {
  const peta = new Map();
  for (const tab of TAB_ADMIN) {
    for (const nama of endpointTab(tab.id)) {
      if (!POLA_MUTASI.test(nama)) continue;
      if (!peta.has(nama)) peta.set(nama, new Set());
      peta.get(nama).add(tab.label);
    }
  }

  const pelanggar = [];
  for (const [nama, tabs] of peta) {
    if (tabs.size > 1 && !(nama in DIPAKAI_BERSAMA)) {
      pelanggar.push(`${nama} dipakai ${[...tabs].join(' + ')}`);
    }
  }
  assert.deepEqual(pelanggar, [],
    'Dua layar bisa mengubah catatan yang sama. Beri alasan di ' +
    'DIPAKAI_BERSAMA, atau satukan pintunya:\n  ' + pelanggar.join('\n  '));
});

test('alasan yang tertulis hanya untuk endpoint yang benar-benar dipakai bersama', () => {
  const peta = new Map();
  for (const tab of TAB_ADMIN) {
    for (const nama of endpointTab(tab.id)) {
      if (!peta.has(nama)) peta.set(nama, new Set());
      peta.get(nama).add(tab.label);
    }
  }
  for (const nama of Object.keys(DIPAKAI_BERSAMA)) {
    const tabs = peta.get(nama);
    assert.ok(tabs, `${nama} tidak dipanggil tab mana pun — hapus dari daftar`);
    assert.ok(tabs.size > 1, `${nama} hanya dipakai ${[...tabs][0]} — hapus dari daftar`);
  }
});

// ---------------------------------------------------------------- penjaga 3

// Mendaftarkan database baru hanya boleh dari satu layar. Modal
// "Hubungkan Database" dipakai dua tab, jadi tanpa penjaga ini tombolnya
// muncul lagi di layar lain dan verifikasi koneksi punya dua jalur.
test('hanya tab Database & Tenant yang boleh mendaftarkan database baru', () => {
  const pemanggil = [
    ['tenants', 'TenantsTab.jsx', true],
    ['company', 'CompanyBranchesTab.jsx', false],
  ];
  for (const [id, berkas, boleh] of pemanggil) {
    const teks = readFileSync(join(AKAR_ADMIN, berkas), 'utf8');
    const memakai = /<ConnectDbModal[\s\S]*?\/>/.exec(teks);
    assert.ok(memakai, `${berkas} tidak lagi memakai ConnectDbModal`);
    const dimatikan = /bolehTambahDatabase=\{false\}/.test(memakai[0]);
    assert.equal(
      dimatikan, !boleh,
      boleh
        ? `${berkas} harus membiarkan tombol Tambah Database (default aktif)`
        : `${berkas} harus mematikan pendaftaran database baru — daftarkan lewat tab Database & Tenant`,
    );
    assert.ok(id);
  }
});

// ---------------------------------------------------------------- bantu

// Peta komponen per tab. Sub-tab yang dirender sendiri oleh sebuah tab ikut
// dihitung: tab pengguna memuat RolesTab, dan melewatkannya membuat separuh
// endpoint tab itu tidak pernah diperiksa.
const KOMPONEN = {
  dashboard: ['AdminDashboard.jsx', 'dashboard'],
  company: ['CompanyBranchesTab.jsx', 'company'],
  tenants: ['TenantsTab.jsx', 'tenants'],
  kb: ['KnowledgeBaseTab.jsx', 'kb'],
  ai: ['AIConfigTab.jsx', 'ai'],
  'ai-quotas': ['AIQuotasPage.jsx'],
  users: ['PenggunaTab.jsx', 'UsersTab.jsx', 'users', 'wilayah'],
  // Review 4.4: bagian tab dipecah ke berkas Kategori*.jsx; semuanya ikut diperiksa.
  kategori: ['kategori/KategoriTab.jsx', 'kategori/KategoriKatalog.jsx', 'kategori/KategoriSumberData.jsx',
    'kategori/KategoriPratinjauAktivasi.jsx', 'kategori/KategoriPemetaanPanel.jsx', 'kategori/KategoriTambahModal.jsx',
    'kategori/KategoriUbahModal.jsx'],
  delegasi: ['kategori/DelegasiTab.jsx'],
  // Review 4.4: bagian tab dipecah ke berkas RolePerusahaan*.jsx; semuanya ikut diperiksa.
  perusahaan: ['kategori/RolePerusahaanTab.jsx', 'kategori/RolePerusahaanDaftar.jsx', 'kategori/RolePerusahaanHakPanel.jsx',
    'kategori/RolePerusahaanSimpanModal.jsx', 'kategori/RolePerusahaanBuatModal.jsx', 'kategori/RolePerusahaanSetelanModal.jsx'],
  audit: ['AuditLogTab.jsx', 'audit'],
  errors: ['ErrorCenterTab.jsx'],
};

// Komponen tidak memanggil `api.` langsung; pemanggilnya hook `use*.js` yang diimpor komponen itu. Hook yang diimpor
// (secara relatif) ikut dihitung sebagai milik tab; komponen anak yang diimpor tidak diikuti (aturan lama).
function berkasDenganHook(awal) {
  const hasil = new Set(awal);
  const antre = [...awal];
  while (antre.length) {
    const f = antre.pop();
    const teks = readFileSync(f, 'utf8');
    for (const m of teks.matchAll(/from\s+'(\.{1,2}\/[^']*\/use[A-Z][A-Za-z0-9]*|\.\/use[A-Z][A-Za-z0-9]*)'/g)) {
      for (const ekstensi of ['.js', '.jsx']) {
        const kandidat = join(dirname(f), m[1] + ekstensi);
        if (!hasil.has(kandidat) && existsSync(kandidat)) { hasil.add(kandidat); antre.push(kandidat); }
      }
    }
  }
  return hasil;
}

const cache = new Map();

function endpointTab(id) {
  if (cache.has(id)) return cache.get(id);
  const nama = new Set();
  for (const entri of KOMPONEN[id] || []) {
    const jalur = join(AKAR_ADMIN, entri.replace(/\//g, process.platform === 'win32' ? '\\' : '/'));
    const berkas = [];
    try {
      if (statSync(jalur).isDirectory()) {
        for (const isi of readdirSync(jalur)) {
          if (isi.endsWith('.jsx') || isi.endsWith('.js')) berkas.push(join(jalur, isi));
        }
      } else {
        berkas.push(jalur);
      }
    } catch {
      continue;
    }
    for (const f of berkasDenganHook(berkas)) {
      const teks = readFileSync(f, 'utf8');
      for (const cocok of teks.matchAll(/\bapi\.([a-zA-Z0-9_]+)/g)) nama.add(cocok[1]);
    }
  }
  cache.set(id, nama);
  return nama;
}
