export function formatTokenUsage(usage) {
  if (!usage) return null;
  const reported = usage.reported_tokens?.total ?? 0;
  const estimated = usage.estimated_tokens ?? 0;
  const number = (value) => value.toLocaleString('id-ID');
  return `${number(reported)} token provider${estimated ? ` + ≈${number(estimated)} perkiraan` : ''}${usage.usage_complete ? '' : ' · pemakaian belum lengkap'}`;
}

export function formatManualCosts(costs) {
  return (costs || []).filter((c) => c.currency && c.estimated_cost != null)
    .map((c) => `${c.currency} ${Number(c.estimated_cost).toLocaleString('id-ID', { maximumFractionDigits: 12 })}`).join(' + ');
}

export function templateVariables(questions) {
  return [...new Set([...questions.matchAll(/\{\{([a-zA-Z][a-zA-Z0-9_]{0,39})\}\}/g)].map((m) => m[1]))].sort();
}
