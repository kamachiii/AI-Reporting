import { formatBiaya, formatBiayaRingkas } from './aiQuotaFormat.js';

export function formatTokenUsage(usage) {
  if (!usage) return null;
  const reported = usage.reported_tokens?.total ?? 0;
  const estimated = usage.estimated_tokens ?? 0;
  const number = (value) => value.toLocaleString('id-ID');
  return `${number(reported)} token provider${estimated ? ` + ≈${number(estimated)} perkiraan` : ''}${usage.usage_complete ? '' : ' · pemakaian belum lengkap'}`;
}

// ringkas: angka dibulatkan untuk kartu; tanpa ringkas: angka persis.
export function formatManualCosts(costs, { ringkas = false } = {}) {
  return (costs || []).filter((c) => c.currency && c.estimated_cost != null)
    .map((c) => (ringkas ? formatBiayaRingkas : formatBiaya)(c.estimated_cost, c.currency) ?? `${c.currency} ${c.estimated_cost}`).join(' + ');
}

export function templateVariables(questions) {
  return [...new Set([...questions.matchAll(/\{\{([a-zA-Z][a-zA-Z0-9_]{0,39})\}\}/g)].map((m) => m[1]))].sort();
}
