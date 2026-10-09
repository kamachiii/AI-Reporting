/** Internal request context is kept by the backend, not rendered as an answer. */
export function historyFailureMessage(parsed, id, createdAt) {
  if (parsed?.source !== 'vanna_error') return null;
  return {
    id, role: 'assistant', status: 'error', createdAt,
    text: typeof parsed.ringkasan === 'string' ? parsed.ringkasan : 'Permintaan belum berhasil diproses.',
    question: typeof parsed.question === 'string' ? parsed.question : '',
    errorKind: parsed.error_kind === 'provider' ? 'provider' : 'verifier',
  };
}
