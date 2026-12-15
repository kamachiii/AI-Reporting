import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('answer charts are a lazy boundary, not a static Recharts dependency', () => {
  // Review 4.4: blok grafik dipindah ke jawaban/GrafikHasil.jsx; kartu jawaban hanya merendernya.
  const answer = readFileSync(new URL('../src/components/User/AssistantAnswerCard.jsx', import.meta.url), 'utf8');
  const grafik = readFileSync(new URL('../src/components/User/jawaban/GrafikHasil.jsx', import.meta.url), 'utf8');
  assert.doesNotMatch(answer, /from ['"]recharts['"]/);
  assert.doesNotMatch(grafik, /from ['"]recharts['"]/);
  assert.match(answer, /<GrafikHasil /);
  assert.match(grafik, /lazy\(\(\) => import\('\.\.\/AnalyticsChart'\)\)/);
  assert.match(grafik, /<ChartViewport[\s\S]*<Suspense[\s\S]*<AnalyticsChart/);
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
