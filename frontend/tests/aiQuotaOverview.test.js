import assert from 'node:assert/strict';
import test from 'node:test';
import {
  opsiCabang, opsiPerusahaan, persenPakai, rapikanCabang, ringkasTenant,
  saringTenant, sisaHari, tingkatPakai, usdTeks,
} from '../src/utils/aiQuotaOverview.js';

const tenants = [
  {
    branch_code: 'A1', branch_name: 'Alfa', company_name: 'Satu', subscription_state: 'active',
    tokens_used: 100, daily_token_quota: 1000, cycle_cost_usd: '0.1', monthly_cost_usd: '0.00000001',
    cycle_unknown_cost_calls: 1,
  },
  {
    branch_code: 'B1', branch_name: 'Beta', company_name: 'Satu', subscription_state: 'grace',
    tokens_used: '900', daily_token_quota: 1000, cycle_cost_usd: '0E-8', monthly_cost_usd: '0.00000002',
    monthly_unknown_cost_calls: 2,
  },
  {
    branch_code: 'C1', branch_name: 'Gamma', company_name: 'Dua', subscription_state: 'expired',
    tokens_used: 50, daily_token_quota: null, cycle_cost_usd: '0.2', monthly_cost_usd: '1',
  },
];

test('filter kosong berarti semua, perusahaan dan cabang saling mempersempit', () => {
  assert.equal(saringTenant(tenants).length, 3);
  assert.deepEqual(saringTenant(tenants, { perusahaan: ['Satu'] }).map((t) => t.branch_code), ['A1', 'B1']);
  assert.deepEqual(saringTenant(tenants, { perusahaan: ['Satu'], cabang: ['C1'] }), []);
  assert.deepEqual(saringTenant(tenants, { cabang: ['A1', 'C1'] }).map((t) => t.branch_code), ['A1', 'C1']);
});

test('opsi cabang mengikuti perusahaan terpilih dan pilihan usang dibuang', () => {
  assert.deepEqual(opsiPerusahaan(tenants).map((o) => [o.value, o.hint]), [['Dua', '1 cabang'], ['Satu', '2 cabang']]);
  assert.deepEqual(opsiCabang(tenants, ['Dua']).map((o) => o.value), ['C1']);
  assert.deepEqual(rapikanCabang(['A1', 'C1'], tenants, ['Satu']), ['A1']);
  assert.deepEqual(rapikanCabang(['A1', 'C1'], tenants, []), ['A1', 'C1']);
});

test('ringkasan menjumlahkan token dan USD tanpa galat pecahan', () => {
  const ringkas = ringkasTenant(tenants);
  assert.equal(ringkas.jumlah, 3);
  assert.equal(ringkas.status.active, 1);
  assert.equal(ringkas.status.grace, 1);
  assert.equal(ringkas.status.expired, 1);
  assert.equal(ringkas.bermasalah, 2);
  assert.equal(ringkas.tokenTerpakai, '1050');
  // Persentase hanya dari cabang yang punya kuota: (100+900)/2000, bukan 1050/2000.
  assert.equal(ringkas.tokenKuota, '2000');
  assert.equal(ringkas.tokenTerpakaiBerkuota, '1000');
  assert.equal(ringkas.persenToken, 50);
  assert.equal(ringkas.cabangBerkuotaToken, 2);
  assert.equal(ringkas.biayaSiklusUsd, '0.30000000');
  assert.equal(ringkas.biayaBulanUsd, '1.00000003');
  assert.equal(ringkas.tanpaBiayaSiklus, 1);
  assert.equal(ringkas.tanpaBiayaBulan, 2);
  assert.equal(ringkas.mendekatiBatas, 1);
});

test('persen dan tingkat pemakaian membedakan tanpa batas dari nol', () => {
  assert.equal(persenPakai(0, 1000), 0);
  assert.equal(persenPakai(5, null), null);
  assert.equal(persenPakai(5, 0), null);
  assert.equal(tingkatPakai(null), 'tanpa-batas');
  assert.equal(tingkatPakai(0), 'aman');
  assert.equal(tingkatPakai(80), 'waspada');
  assert.equal(tingkatPakai(95), 'kritis');
  assert.equal(tingkatPakai(100), 'penuh');
});

test('sisa hari dan format USD', () => {
  const sekarang = new Date('2026-11-20T00:00:00Z');
  assert.equal(sisaHari(null, sekarang), null);
  assert.equal(sisaHari('2026-11-30T00:00:00Z', sekarang), 10);
  assert.equal(sisaHari('2026-11-19T00:00:00Z', sekarang), -1);
  assert.equal(usdTeks(1n), '0.00000001');
  assert.equal(usdTeks(-150000000n), '-1.50000000');
});
