const pad = value => String(value).padStart(2, '0');

function localDateTimeValue(value) {
  if (!value) return '';
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return '';
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function nullableAmount(value, label) {
  const text = String(value ?? '').trim();
  if (!text) return null;
  const digits = text.replace('.', '').replace(/^0+/, '');
  if (!/^(?:\d+(?:\.\d{1,8})?|\.\d{1,8})$/.test(text) || Number(text) <= 0 || digits.length > 20) {
    throw new Error(`${label} harus berupa angka lebih besar dari 0 dengan maksimal 8 angka desimal.`);
  }
  return text;
}

function nullableLocalDateTime(value, label) {
  const text = String(value ?? '').trim();
  if (!text) return null;

  const match = /^(\d{2})\/(\d{2})\/(\d{4}) (\d{2}):([0-5]\d)$/.exec(text);
  if (!match) throw new Error(`${label} harus menggunakan format DD/MM/YYYY HH:mm.`);

  const [, dayText, monthText, yearText, hourText, minuteText] = match;
  const day = Number(dayText);
  const month = Number(monthText);
  const year = Number(yearText);
  const hour = Number(hourText);
  const minute = Number(minuteText);
  if (year < 1000 || month < 1 || month > 12 || hour > 23) throw new Error(`${label} tidak valid.`);

  const date = new Date(year, month - 1, day, hour, minute);
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day
      || date.getHours() !== hour || date.getMinutes() !== minute) {
    throw new Error(`${label} tidak valid.`);
  }
  return date.toISOString();
}

// API mengirim nominal dengan 8 angka desimal ("10.00000000"). Isian formulir hanya
// menampilkan angka bermakna ("10", "2.5"). Nilainya tidak diubah: tetap string
// desimal persis tanpa konversi ke Number, jadi presisi 8 angka tidak hilang.
export function amountForInput(value) {
  if (value == null || value === '') return '';
  const text = String(value).trim();
  const match = /^(-?\d+)\.(\d+)$/.exec(text);
  if (!match) return text;
  const fraction = match[2].replace(/0+$/, '');
  return fraction ? `${match[1]}.${fraction}` : match[1];
}

export function createQuotaDraft(tenant = {}) {
  return {
    dailyTokenQuota: tenant.daily_token_quota == null ? '' : String(tenant.daily_token_quota),
    cycleCostQuota: amountForInput(tenant.daily_cost_quota_usd),
    monthlyCostQuota: amountForInput(tenant.monthly_cost_quota_usd),
    period: tenant.quota_period || 'daily',
    resetTime: tenant.quota_reset_time || '00:00',
    timezone: tenant.quota_timezone || 'Asia/Jakarta',
    startsAt: localDateTimeValue(tenant.subscription_starts_at),
    endsAt: localDateTimeValue(tenant.subscription_ends_at),
    graceDays: String(tenant.subscription_grace_days ?? 0),
    suspended: Boolean(tenant.subscription_suspended),
  };
}

export function buildQuotaPayload(draft) {
  let dailyTokenQuota = null;
  if (String(draft.dailyTokenQuota ?? '').trim()) {
    const text = String(draft.dailyTokenQuota).trim();
    dailyTokenQuota = Number(text);
    if (!/^\d+$/.test(text) || !Number.isSafeInteger(dailyTokenQuota) || dailyTokenQuota < 1000 || dailyTokenQuota > 2_147_483_647) {
      throw new Error('Batas token harus bilangan bulat antara 1.000 dan 2.147.483.647.');
    }
  }

  const period = draft.period;
  if (!['daily', 'weekly', 'monthly'].includes(period)) throw new Error('Periode kuota tidak valid.');

  const resetTime = String(draft.resetTime ?? '');
  if (!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(resetTime)) throw new Error('Waktu reset harus menggunakan format HH:MM.');

  const timezone = String(draft.timezone ?? '').trim();
  if (!timezone) throw new Error('Zona waktu wajib diisi.');
  try {
    new Intl.DateTimeFormat('id-ID', { timeZone: timezone });
  } catch {
    throw new Error('Masukkan zona waktu IANA yang valid, misalnya Asia/Jakarta.');
  }

  const graceText = String(draft.graceDays ?? '').trim();
  const graceDays = Number(graceText);
  if (!graceText || !Number.isInteger(graceDays) || graceDays < 0 || graceDays > 30) {
    throw new Error('Masa tenggang harus berupa bilangan bulat antara 0 dan 30 hari.');
  }

  const startsAt = nullableLocalDateTime(draft.startsAt, 'Tanggal mulai');
  const endsAt = nullableLocalDateTime(draft.endsAt, 'Tanggal berakhir');
  if (startsAt && endsAt && new Date(endsAt) < new Date(startsAt)) {
    throw new Error('Tanggal berakhir tidak boleh mendahului tanggal mulai.');
  }

  return {
    daily_token_quota: dailyTokenQuota,
    daily_cost_quota_usd: nullableAmount(draft.cycleCostQuota, 'Batas biaya siklus'),
    monthly_cost_quota_usd: nullableAmount(draft.monthlyCostQuota, 'Batas biaya bulanan'),
    quota_period: period,
    quota_reset_time: resetTime,
    quota_timezone: timezone,
    subscription_starts_at: startsAt,
    subscription_ends_at: endsAt,
    subscription_grace_days: graceDays,
    subscription_suspended: Boolean(draft.suspended),
  };
}
