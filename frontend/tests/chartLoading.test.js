import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('answer charts are a lazy boundary, not a static Recharts dependency', () => {
  // Kartu jawaban hanya merender blok; grafik blok dimuat malas supaya Recharts tidak masuk bundel utama chat.
  const baca = (nama) => readFileSync(new URL(`../src/components/User/${nama}`, import.meta.url), 'utf8');
  const malas = baca('blok/GrafikMalas.jsx');
  assert.match(malas, /lazy\(\(\) => import\('\.\/GrafikBlok'\)\)/);
  assert.match(malas, /<Suspense[\s\S]*<GrafikBlok/);
  for (const nama of ['AssistantAnswerCard.jsx', 'blok/BlokHasil.jsx', 'blok/BlokPerbandingan.jsx', 'blok/GrafikMalas.jsx']) {
    const sumber = baca(nama);
    assert.doesNotMatch(sumber, /from ['"]recharts['"]/, nama);
    assert.doesNotMatch(sumber, /from '\.\/GrafikBlok'/, nama);
  }
});

// Dashboard penjualan milik workspace pengguna sudah dihapus. Kalau ia kembali,
// ia kembali bersama Recharts di bundel utama — jadi kepergiannya dijaga tes.
test('workspace pengguna tidak lagi memuat dashboard penjualan', () => {
  const workspace = readFileSync(new URL('../src/components/User/UserWorkspace.jsx', import.meta.url), 'utf8');
  assert.doesNotMatch(workspace, /Dashboard\/DashboardTab/);
  assert.doesNotMatch(workspace, /DashboardTab/);
  assert.doesNotMatch(workspace, /from ['"]recharts['"]/);
});

test('history restoration owns the initial catalog request without a competing automatic loader', () => {
  // Pemuatan katalog riwayat pindah dari UserWorkspace.jsx ke hook useSesiRiwayat saat berkas dipecah.
  const workspace = readFileSync(new URL('../src/components/User/useSesiRiwayat.js', import.meta.url), 'utf8');
  const hook = readFileSync(new URL('../src/hooks/useResource.js', import.meta.url), 'utf8');
  assert.match(workspace, /useResource\(loadCatalog, \{ autoLoad: false \}\)/);
  assert.match(hook, /if \(autoLoad\) store\.load\(\)/);
});
