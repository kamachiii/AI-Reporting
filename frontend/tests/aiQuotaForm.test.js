import assert from 'node:assert/strict';
import test from 'node:test';
import { amountForInput, buildQuotaPayload, createQuotaDraft } from '../src/utils/aiQuotaForm.js';
import { formatQuotaUSD } from '../src/utils/aiQuotaFormat.js';

test('formats usage costs without rounding small or high-precision values', () => {
  assert.equal(formatQuotaUSD('123456789012.12345678'), 'USD 123.456.789.012,12345678');
  assert.equal(formatQuotaUSD('0.00000001'), 'USD 0,00000001');
  assert.equal(formatQuotaUSD('0E-8'), 'USD 0,00');
  assert.equal(formatQuotaUSD(null), 'Belum tersedia');
});

const validDraft = {
  dailyTokenQuota: '1000',
  cycleCostQuota: '2.50',
  monthlyCostQuota: '12',
  period: 'weekly',
  resetTime: '04:15',
  timezone: 'Asia/Jakarta',
  startsAt: '',
  endsAt: '',
  graceDays: '7',
  suspended: false,
};

test('draft defaults to an active daily WIB configuration when fields are absent', () => {
  const draft = createQuotaDraft({});
  assert.equal(draft.period, 'daily');
  assert.equal(draft.resetTime, '00:00');
  assert.equal(draft.timezone, 'Asia/Jakarta');
  assert.equal(draft.graceDays, '0');
  assert.equal(draft.suspended, false);
});

test('USD caps from the API show without meaningless trailing zeros', () => {
  const draft = createQuotaDraft({
    daily_cost_quota_usd: '10.00000000',
    monthly_cost_quota_usd: '2.50000000',
  });
  assert.equal(draft.cycleCostQuota, '10');
  assert.equal(draft.monthlyCostQuota, '2.5');
});

test('amountForInput keeps every significant digit and never rounds', () => {
  assert.equal(amountForInput('2.50000001'), '2.50000001');
  assert.equal(amountForInput('0.00000001'), '0.00000001');
  assert.equal(amountForInput('123456789012.12345678'), '123456789012.12345678');
  assert.equal(amountForInput('100.00000000'), '100');
  assert.equal(amountForInput('0.10000000'), '0.1');
  assert.equal(amountForInput('12'), '12');
  assert.equal(amountForInput(10), '10');
  assert.equal(amountForInput(null), '');
  assert.equal(amountForInput(undefined), '');
  assert.equal(amountForInput(''), '');
  assert.equal(amountForInput('0E-8'), '0E-8');
});

test('a draft built from the API value saves back as the same amount', () => {
  const draft = createQuotaDraft({ daily_cost_quota_usd: '10.00000000', monthly_cost_quota_usd: null });
  const payload = buildQuotaPayload({ ...validDraft, cycleCostQuota: draft.cycleCostQuota, monthlyCostQuota: draft.monthlyCostQuota });
  assert.equal(payload.daily_cost_quota_usd, '10');
  assert.equal(payload.monthly_cost_quota_usd, null);
});

test('accepts token quotas through the PostgreSQL INTEGER maximum', () => {
  const payload = buildQuotaPayload({ ...validDraft, dailyTokenQuota: '2147483647' });
  assert.equal(payload.daily_token_quota, 2147483647);
});

test('keeps valid USD caps as exact decimal strings in the patch', () => {
  const payload = buildQuotaPayload({ ...validDraft, cycleCostQuota: '2.50000001' });
  assert.equal(payload.daily_cost_quota_usd, '2.50000001');
  assert.equal(payload.monthly_cost_quota_usd, '12');
  assert.equal(buildQuotaPayload({ ...validDraft, cycleCostQuota: '.5' }).daily_cost_quota_usd, '.5');
});

test('creates a patch with editable settings and nullable values for cleared limits and dates', () => {
  const payload = buildQuotaPayload({
    ...validDraft,
    dailyTokenQuota: '',
    cycleCostQuota: '',
    monthlyCostQuota: '',
  });
  assert.deepEqual(payload, {
    daily_token_quota: null,
    daily_cost_quota_usd: null,
    monthly_cost_quota_usd: null,
    quota_period: 'weekly',
    quota_reset_time: '04:15',
    quota_timezone: 'Asia/Jakarta',
    subscription_starts_at: null,
    subscription_ends_at: null,
    subscription_grace_days: 7,
    subscription_suspended: false,
  });
});

test('displays subscription dates in an explicit Indonesian date-time format', () => {
  const draft = createQuotaDraft({
    subscription_starts_at: '2026-10-29T03:00:00Z',
    subscription_ends_at: '2026-11-29T03:00:00Z',
  });
  assert.match(draft.startsAt, /^\d{2}\/\d{2}\/\d{4} \d{2}:\d{2}$/);
  assert.match(draft.endsAt, /^\d{2}\/\d{2}\/\d{4} \d{2}:\d{2}$/);
});

test('parses explicit local date-time input into timezone-aware ISO values', () => {
  const payload = buildQuotaPayload({
    ...validDraft,
    startsAt: '29/10/2026 10:30',
    endsAt: '29/10/2026 11:30',
  });
  assert.equal(payload.subscription_starts_at, new Date(2026, 9, 29, 10, 30).toISOString());
  assert.equal(payload.subscription_ends_at, new Date(2026, 9, 29, 11, 30).toISOString());
});

test('rejects malformed or impossible subscription date-times', () => {
  assert.throws(() => buildQuotaPayload({ ...validDraft, startsAt: '2026-10-29T10:30' }), /DD\/MM\/YYYY HH:mm/);
  assert.throws(() => buildQuotaPayload({ ...validDraft, startsAt: '31/02/2026 10:30' }), /Tanggal mulai tidak valid/);
});

test('rejects invalid limits, timezone, period, and subscription range before sending', () => {
  assert.throws(() => buildQuotaPayload({ ...validDraft, dailyTokenQuota: '999' }), /1.000 dan 2.147.483.647/);
  assert.throws(() => buildQuotaPayload({ ...validDraft, dailyTokenQuota: '2147483648' }), /1.000 dan 2.147.483.647/);
  assert.throws(() => buildQuotaPayload({ ...validDraft, cycleCostQuota: '0' }), /lebih besar dari 0/);
  assert.throws(() => buildQuotaPayload({ ...validDraft, timezone: 'Not/AZone' }), /zona waktu IANA/);
  assert.throws(() => buildQuotaPayload({ ...validDraft, period: 'yearly' }), /Periode kuota/);
  assert.throws(() => buildQuotaPayload({ ...validDraft, graceDays: '' }), /Masa tenggang/);
  assert.throws(() => buildQuotaPayload({ ...validDraft, startsAt: '01/11/2026 00:00', endsAt: '01/10/2026 00:00' }), /mendahului/);
});

test('biaya ringkas untuk kartu: dibulatkan, nilai kecil tidak jadi nol', async () => {
  const { formatBiayaRingkas } = await import('../src/utils/aiQuotaFormat.js');
  assert.equal(formatBiayaRingkas('2.4168532181'), 'USD 2,42');
  assert.equal(formatBiayaRingkas('0.05011403'), 'USD 0,0501');
  assert.equal(formatBiayaRingkas('0.00000001'), '< USD 0,0001');
  assert.equal(formatBiayaRingkas('0'), 'USD 0,00');
  assert.equal(formatBiayaRingkas('1234567.5'), 'USD 1.234.567,50');
  assert.equal(formatBiayaRingkas(null), null);
});
