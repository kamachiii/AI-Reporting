/** Internal request context is kept by the backend, not rendered as an answer. */
export function historyFailureMessage(parsed, id, createdAt) {
  if (parsed?.source !== 'vanna_error') return null;
  return {
    id, role: 'assistant', status: 'error', createdAt,
    text: typeof parsed.ringkasan === 'string' ? parsed.ringkasan : 'Permintaan belum berhasil diproses.',
    question: typeof parsed.question === 'string' ? parsed.question : '',
    errorKind: parsed.failure?.code || (parsed.error_kind === 'provider' ? 'provider' : 'general'),
    failure: parsed.failure || null,
    ...(parsed.usage && typeof parsed.usage === 'object' && !Array.isArray(parsed.usage) ? { usage: parsed.usage } : {}),
    mode:'vanna',
  };
}
