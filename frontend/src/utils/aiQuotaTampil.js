// Logika murni halaman Kuota AI: teks galat, format angka/tanggal, nada status, persentase pemakaian,
// dan susunan payload per seksi formulir. Tanpa React.
import { buildQuotaPayload, createQuotaDraft } from './aiQuotaForm.js';

export const PERIOD_LABELS = { daily: 'Harian', weekly: 'Mingguan', monthly: 'Bulanan' };
export const STATE_LABELS = {
  active: 'Aktif',
  grace: 'Masa tenggang',
  expired: 'Berakhir',
  suspended: 'Ditangguhkan',
  scheduled: 'Terjadwal',
};
const QUOTA_FIELDS = [
  'daily_token_quota', 'daily_cost_quota_usd', 'monthly_cost_quota_usd',
  'quota_period', 'quota_reset_time', 'quota_timezone',
];
const SUBSCRIPTION_FIELDS = [
  'subscription_starts_at', 'subscription_ends_at',
  'subscription_grace_days', 'subscription_suspended',
];

export function errorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map(item => item.msg).filter(Boolean).join(' ');
  return fallback;
}

export function numberText(value) {
  if (value === null || value === undefined || value === '') return 'Belum tersedia';
  const text = String(value).trim();
  if (/^-?\d+$/.test(text)) return new Intl.NumberFormat('id-ID').format(BigInt(text));
  const number = Number(text);
  return Number.isFinite(number) ? new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 }).format(number) : 'Belum tersedia';
}

export function dateText(value, timezone, emptyLabel = 'Tidak ditetapkan') {
  if (!value) return emptyLabel;
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return 'Tanggal tidak valid';
  try {
    return new Intl.DateTimeFormat('id-ID', {
      timeZone: timezone || 'Asia/Jakarta',
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(date);
  } catch {
    return new Intl.DateTimeFormat('id-ID', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
  }
}

export function stateTone(state) {
  if (state === 'active') return 'positive';
  if (state === 'grace' || state === 'scheduled') return 'warning';
  if (state === 'expired' || state === 'suspended') return 'negative';
  return 'neutral';
}

// Persentase terpakai (0-100, atau null bila batas tidak ada/bukan angka positif) dan label ambangnya.
export function pemakaianKuota(used, limit) {
  const usedNumber = Number(used || 0);
  const limitNumber = Number(limit);
  const percentage = Number.isFinite(limitNumber) && limitNumber > 0
    ? Math.min(100, Math.max(0, usedNumber / limitNumber * 100))
    : null;
  const thresholdLabel = percentage === null ? null
    : percentage >= 100 ? 'Batas tercapai'
      : percentage >= 95 ? 'Hampir habis'
        : percentage >= 80 ? 'Mendekati batas'
          : null;
  return { percentage, thresholdLabel };
}

export function zonaPerangkat() {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || 'zona waktu perangkat';
}

// Payload simpan untuk satu seksi formulir ('quota' atau selain itu = langganan). Melempar Error
// berpesan bila isian tidak valid.
export function payloadSeksi(section, draft) {
  const fields = section === 'quota' ? QUOTA_FIELDS : SUBSCRIPTION_FIELDS;
  const sectionDraft = section === 'quota'
    ? { ...createQuotaDraft(), dailyTokenQuota: draft.dailyTokenQuota, cycleCostQuota: draft.cycleCostQuota, monthlyCostQuota: draft.monthlyCostQuota, period: draft.period, resetTime: draft.resetTime, timezone: draft.timezone }
    : { ...createQuotaDraft(), startsAt: draft.startsAt, endsAt: draft.endsAt, graceDays: draft.graceDays, suspended: draft.suspended };
  const completePayload = buildQuotaPayload(sectionDraft);
  return Object.fromEntries(fields.map(field => [field, completePayload[field]]));
}
