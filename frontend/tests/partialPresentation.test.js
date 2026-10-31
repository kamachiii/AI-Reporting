import test from 'node:test';
import assert from 'node:assert/strict';
import { partialAnswerPresentation } from '../src/utils/partialPresentation.js';

const headline = 'Hasil utama tersedia, tetapi pemeriksaan pendukung gagal. Permintaan belum selesai seluruhnya.';
const reason = 'Aplikasi gagal membaca informasi kolom hasil. Hasil belum dapat ditampilkan; kondisi data belum dapat disimpulkan.';
const answer = { is_partial: true, partial_reason: headline,
  failure: { code: 'partial_result', safe_reason: headline, parts: [
    { id: 'supporting', title: 'Pemeriksaan tambahan', failure: { code: 'application_failure', safe_reason: reason } },
  ] }, ringkasan: `${headline} Pemeriksaan tambahan: ${reason}` };

test('actual structured partial notice does not become a second executive summary', () => {
  const result = partialAnswerPresentation(answer);
  assert.equal(result.narrative, '');
  assert.deepEqual(result.notice, { headline, parts: [{ title: 'Pemeriksaan tambahan', reason }] });
  assert.equal(answer.ringkasan, `${headline} Pemeriksaan tambahan: ${reason}`);
});
test('data and a distinct business explanation after the notice stay unchanged', () => {
  const metrics = 'Maret 2024: 1 unit, omzet Rp 7. Nilai ini belum membuktikan penyebab penurunan.';
  assert.equal(partialAnswerPresentation({ ...answer, ringkasan: answer.ringkasan + ' ' + metrics }).narrative, metrics);
});
test('similar wording and notice text quoted inside analysis are not filtered', () => {
  for (const narrative of ['Hasil utama tersedia, tetapi pemeriksaan lain belum dijalankan.',
    `Maret: 1 unit. Pengguna mengutip: “${headline}”`, `**${headline}** Statistik: 1 unit.`]) {
    assert.equal(partialAnswerPresentation({ ...answer, ringkasan: narrative }).narrative, narrative);
  }
});
test('nested failures retain domain paths and real leaf causes', () => {
  const result = partialAnswerPresentation({ ...answer, failure: { code: 'partial_result', parts: [
    { id: 'service', title: 'Servis', failure: { code: 'partial_result', parts: answer.failure.parts } },
  ] } });
  assert.deepEqual(result.notice.parts, [{ title: 'Servis / Pemeriksaan tambahan', reason }]);
  assert.ok(result.narrative.includes('Pemeriksaan tambahan'));
});
test('complete and legacy answers do not acquire a guessed failure cause', () => {
  assert.deepEqual(partialAnswerPresentation({ ringkasan: '1 unit, Rp 7.' }), { notice: null, narrative: '1 unit, Rp 7.' });
  const legacy = partialAnswerPresentation({ is_partial: true, ringkasan: '1 unit, Rp 7.' });
  assert.deepEqual(legacy.notice.parts, []);
  assert.equal(legacy.narrative, '1 unit, Rp 7.');
});
test('unknown cause is explicit and private error fields never become presentation', () => {
  const result = partialAnswerPresentation({ is_partial: true, failure: { code: 'partial_result', parts: [
    { id: 'support', failure: { code: 'application_failure', admin_detail: 'PRIVATE', message: 'PRIVATE' } },
  ] } });
  assert.equal(result.notice.parts[0].reason, 'Penyebab belum tercatat.');
  assert.ok(!JSON.stringify(result).includes('PRIVATE'));
});
test('missing child metadata and a reused failure object keep both domain paths', () => {
  const shared = { code: 'application_failure', safe_reason: reason };
  const result = partialAnswerPresentation({ is_partial: true, failure: { code: 'partial_result', parts: [
    { title: 'Penjualan', failure: shared }, { title: 'Servis', failure: shared }, { title: 'Pembelian' },
  ] } });
  assert.deepEqual(result.notice.parts, [
    { title: 'Penjualan', reason }, { title: 'Servis', reason },
    { title: 'Pembelian', reason: 'Penyebab belum tercatat.' },
  ]);
});
