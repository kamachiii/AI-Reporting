import test from 'node:test';
import assert from 'node:assert/strict';

import { diagnoseAuditError } from '../src/utils/auditDiagnosis.js';

test('output Vanna yang tidak terbentuk tidak salah disebut penolakan keamanan', () => {
  for (const [message, filter] of [
    ['VannaOutputError: Agent tidak menghasilkan hasil', { category: 'generation_error' }],
    ['SqlGuardError: verifier menolak (gate output): Agent Vanna tidak menghasilkan SQL tervalidasi dan hasil eksekusi.', {}],
  ]) {
    const result = diagnoseAuditError(message, { ai_json_filter: filter });
    assert.equal(result.type, 'Jawaban Vanna Belum Terbentuk');
    assert.match(result.auditNote, /bukan bukti/);
    assert.equal(result.tabs.length, 0);
  }
});

const pesanParsial = 'Hasil parsial: sebagian laporan gagal atau ditolak verifier.';

test('audit dimensi kosong tidak salah disebut penolakan verifier', () => {
  const diagnosis = diagnoseAuditError(
    'Rincian per mekanik belum tersedia karena data cabang kosong.',
    { ai_json_filter: {
      result_quality: 'dimension_data_unavailable',
      dimensions: ['mekanik'],
      verifier_trace: { passed: 1, rejected: 0 },
    } },
  );

  assert.equal(diagnosis.type, 'Data Dimensi Tidak Tersedia');
  assert.match(diagnosis.recommendation, /mekanik/);
  assert.match(diagnosis.auditNote, /SQL dapat lolos verifier/);
  assert.doesNotMatch(diagnosis.type, /Verifier/);
});

test('audit fanout lama diklasifikasikan parsial dan menjelaskan jejak verifier per tab', () => {
  const diagnosis = diagnoseAuditError(pesanParsial, {
    ai_json_filter: JSON.stringify({
      mode: 'vanna_sdk_fanout_multi_domain',
      tabs_sql: { sub_mobil: 'SELECT 1' },
      verifier_trace: {
        sub_mobil: { checked: 1, passed: 1, rejected: 0, reasons: [] },
        sub_servis: {
          checked: 5,
          passed: 0,
          rejected: 5,
          reasons: [
            'budget:depth 16', 'intent:kontrak domain',
            'intent:missing_dimension:month',
          ],
        },
      },
    }),
  });

  assert.equal(diagnosis.type, 'Hasil Fanout Parsial');
  assert.doesNotMatch(diagnosis.type, /Diblokir oleh Verifier/);
  assert.equal(diagnosis.tabs.length, 1);
  assert.equal(diagnosis.tabs[0].title, 'Servis Berkala 20.000 KM (seluruh periode)');
  assert.match(diagnosis.tabs[0].description, /5 kandidat ditolak verifier, 0 lolos/);
  assert.match(diagnosis.auditNote, /penyebab akhir tab.*tidak tercatat/i);
  assert.deepEqual(diagnosis.tabs[0].reasons, [
    'Batas kompleksitas query (kedalaman 16)',
    'SQL tidak sesuai kontrak laporan/domain',
    'Kolom dimensi bulan yang diminta tidak ada di hasil SQL',
  ]);
});

test('audit baru menampilkan timeout sebagai kegagalan pemrosesan tab dan durasi aman', () => {
  const diagnosis = diagnoseAuditError('Hasil parsial: sebagian tab tidak memiliki hasil tervalidasi.', {
    ai_json_filter: {
      mode: 'vanna_sdk_fanout_3s',
      verifier_trace: {},
      tab_failures: [{
        id: 'service',
        title: 'Jasa Servis Bengkel',
        kind: 'timeout',
        verifier: { checked: 1, passed: 0, rejected: 1, reasons: ['budget:depth 16'] },
        timing_ms: { total: 300001, provider: 280000, verifier: 15000, sql: 0 },
      }],
    },
  });

  assert.equal(diagnosis.tabs[0].title, 'Jasa Servis Bengkel');
  assert.match(diagnosis.tabs[0].description, /Waktu pemrosesan tab habis/);
  assert.match(diagnosis.tabs[0].description, /1 kandidat ditolak verifier/);
  assert.match(diagnosis.tabs[0].timingSummary, /provider 4 menit 40 detik/);
  assert.doesNotMatch(JSON.stringify(diagnosis), /300001|SELECT/);
});

test('audit parsial tanpa jejak per tab tidak mengarang penyebab', () => {
  const diagnosis = diagnoseAuditError('Sebagian laporan gagal.', {
    ai_json_filter: { mode: 'vanna_sdk_fanout_3s' },
  });

  assert.equal(diagnosis.type, 'Hasil Fanout Parsial');
  assert.equal(diagnosis.auditNote, 'Log ini tidak menyimpan rincian kegagalan per tab.');
  assert.deepEqual(diagnosis.tabs, []);
});
