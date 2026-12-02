// Pilihan klarifikasi dari backend (`clarification_options`): hanya teks, tanpa duplikat, maksimal enam.
const MAKS_PILIHAN = 6;

export function pilihanKlarifikasi(answer) {
  if (!answer || answer.conversation_kind !== 'clarification') return [];
  const opsi = Array.isArray(answer.clarification_options) ? answer.clarification_options : [];
  const hasil = [];
  const terlihat = new Set();
  for (const o of opsi) {
    if (typeof o !== 'string') continue;
    const teks = o.replace(/\s+/g, ' ').trim();
    const kunci = teks.toLocaleLowerCase('id-ID');
    if (!teks || terlihat.has(kunci)) continue;
    terlihat.add(kunci);
    hasil.push(teks);
    if (hasil.length === MAKS_PILIHAN) break;
  }
  return hasil;
}
