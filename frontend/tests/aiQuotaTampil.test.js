import assert from 'node:assert/strict';
import test from 'node:test';
import {
  dateText, errorMessage, numberText, payloadSeksi, pemakaianKuota, stateTone,
} from '../src/utils/aiQuotaTampil.js';

test('errorMessage mengutamakan detail server berupa teks atau daftar', () => {
  assert.equal(errorMessage({ response: { data: { detail: 'Ditolak' } } }, 'x'), 'Ditolak');
  assert.equal(errorMessage({ response: { data: { detail: [{ msg: 'a' }, {}, { msg: 'b' }] } } }, 'x'), 'a b');
  assert.equal(errorMessage(new Error('Network Error'), 'cadangan'), 'cadangan');
});

test('numberText memakai format Indonesia dan menolak nilai bukan angka', () => {
  assert.equal(numberText('1234567'), '1.234.567');
  assert.equal(numberText('9007199254740993'), '9.007.199.254.740.993');
  assert.equal(numberText(12.6), '13');
  assert.equal(numberText(null), 'Belum tersedia');
  assert.equal(numberText(''), 'Belum tersedia');
  assert.equal(numberText('abc'), 'Belum tersedia');
});

test('dateText: kosong, tidak valid, dan zona waktu bermasalah tidak melempar', () => {
  assert.equal(dateText(null, 'Asia/Jakarta'), 'Tidak ditetapkan');
  assert.equal(dateText('', 'Asia/Jakarta', 'Kosong'), 'Kosong');
  assert.equal(dateText('bukan tanggal', 'Asia/Jakarta'), 'Tanggal tidak valid');
  assert.match(dateText('2026-01-01T00:00:00Z', 'Asia/Jakarta'), /2026/);
  assert.match(dateText('2026-01-01T00:00:00Z', 'Zona/Salah'), /2026/);
});

test('stateTone memetakan status langganan ke nada', () => {
  assert.equal(stateTone('active'), 'positive');
  assert.equal(stateTone('grace'), 'warning');
  assert.equal(stateTone('scheduled'), 'warning');
  assert.equal(stateTone('expired'), 'negative');
  assert.equal(stateTone('suspended'), 'negative');
  assert.equal(stateTone('lain'), 'neutral');
});

test('pemakaianKuota: persentase dibatasi 0-100 dan label ambang', () => {
  assert.deepEqual(pemakaianKuota(10, 100), { percentage: 10, thresholdLabel: null });
  assert.equal(pemakaianKuota(80, 100).thresholdLabel, 'Mendekati batas');
  assert.equal(pemakaianKuota(95, 100).thresholdLabel, 'Hampir habis');
  assert.deepEqual(pemakaianKuota(250, 100), { percentage: 100, thresholdLabel: 'Batas tercapai' });
  assert.deepEqual(pemakaianKuota(5, null), { percentage: null, thresholdLabel: null });
  assert.deepEqual(pemakaianKuota(5, 0), { percentage: null, thresholdLabel: null });
  assert.deepEqual(pemakaianKuota(undefined, 10), { percentage: 0, thresholdLabel: null });
});

test('payloadSeksi hanya memuat kolom seksinya', () => {
  const draft = {
    dailyTokenQuota: '1000', cycleCostQuota: '2.5', monthlyCostQuota: '', period: 'weekly',
    resetTime: '04:15', timezone: 'Asia/Jakarta', startsAt: '', endsAt: '', graceDays: '7', suspended: true,
  };
  assert.deepEqual(Object.keys(payloadSeksi('quota', draft)), [
    'daily_token_quota', 'daily_cost_quota_usd', 'monthly_cost_quota_usd',
    'quota_period', 'quota_reset_time', 'quota_timezone',
  ]);
  const langganan = payloadSeksi('subscription', draft);
  assert.deepEqual(Object.keys(langganan), [
    'subscription_starts_at', 'subscription_ends_at', 'subscription_grace_days', 'subscription_suspended',
  ]);
  assert.equal(langganan.subscription_suspended, true);
  assert.equal(langganan.subscription_starts_at, null);
});

test('payloadSeksi melempar pesan untuk isian tidak valid', () => {
  const draft = {
    dailyTokenQuota: '1000', cycleCostQuota: '-3', monthlyCostQuota: '', period: 'daily',
    resetTime: '00:00', timezone: 'Asia/Jakarta', startsAt: '', endsAt: '', graceDays: '0', suspended: false,
  };
  assert.throws(() => payloadSeksi('quota', draft), /lebih besar dari 0/);
});
