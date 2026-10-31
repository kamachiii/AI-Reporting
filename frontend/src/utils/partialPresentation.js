const DEFAULT_PARTIAL = 'Permintaan belum terjawab lengkap. Bagian yang berhasil tetap ditampilkan.';
const text = (value) => typeof value === 'string' ? value.trim() : '';
const normalized = (value) => text(value).replace(/\s+/g, ' ');

/** Keep recorded causes visible once, without interpreting or rewriting prose. */
export function partialAnswerPresentation(answer) {
  const narrative = text(answer?.ringkasan);
  if (!answer?.is_partial && answer?.failure?.code !== 'partial_result') {
    return { notice: null, narrative };
  }
  const headline = text(answer.partial_reason) || text(answer.failure?.safe_reason) || DEFAULT_PARTIAL;
  const parts = [];
  const visited = new Set();
  function walk(failure, path = [], depth = 0) {
    if (!failure || typeof failure !== 'object' || depth > 8 || visited.has(failure)) {
      if (path.length) parts.push({ title: path.join(' / '), reason: 'Penyebab belum tercatat.' });
      return;
    }
    visited.add(failure);
    const children = Array.isArray(failure.parts) ? failure.parts : [];
    if (children.length) {
      children.forEach((part, index) => walk(part?.failure,
        [...path, text(part?.title) || text(part?.id) || `Bagian ${index + 1}`], depth + 1));
    } else if (path.length) {
      parts.push({ title: path.join(' / '), reason: text(failure.safe_reason) || 'Penyebab belum tercatat.' });
    }
    visited.delete(failure);
  }
  walk(answer.failure);
  const blocks = [headline, ...parts.map((part) => `${part.title}: ${part.reason}`)];
  let remaining = narrative;
  // Only complete, verbatim leading blocks already shown in the notice can
  // disappear from the summary. Different wording, metrics and explanations
  // remain intact. No fuzzy similarity or broad sentence deletion is used.
  for (let pass = 0; pass < blocks.length + 1; pass++) {
    let changed = false;
    for (const block of blocks) {
      if (normalized(remaining) === normalized(block)) {
        remaining = ''; changed = true; break;
      }
      if (remaining.startsWith(block) && /^\s/.test(remaining.slice(block.length))) {
        remaining = remaining.slice(block.length).trim(); changed = true;
      }
    }
    if (!changed || !remaining) break;
  }
  return { notice: { headline, parts }, narrative: remaining };
}
