import { api } from '../../services/api';
import { aliranPutusSebelumSelesai } from '../../utils/errorChat';

/**
 * Kirim satu pertanyaan ke asisten: lewat stream SSE, dan hanya bila stream gagal dengan `safeFallback` (belum ada
 * efek di server) dan belum dibatalkan, ulangi lewat permintaan biasa. `onEvent` menerima tiap kejadian stream.
 * Pembatalan lewat `signal` milik pemanggil (AbortController di UserWorkspace); galat dilempar apa adanya, hanya
 * galat tanpa respons HTTP dari aliran yang sempat tersambung diberi penanda `putusSebelumSelesai` (lihat
 * `aliranPutusSebelumSelesai`) supaya pesannya tidak dibaca sebagai "tidak dapat terhubung".
 */
async function tanyaAsisten({ branchCode, question, conversationId, signal, onEvent }) {
  let adaEvent = false;
  const catatEvent = (ev) => { adaEvent = true; onEvent?.(ev); };
  try {
    return await api.askAssistantStream({ branchCode, question, conversationId, signal, onEvent: catatEvent });
  } catch (eStream) {
    if (aliranPutusSebelumSelesai(eStream, adaEvent)) eStream.putusSebelumSelesai = true;
    if (!eStream?.safeFallback || signal.aborted) throw eStream;
    return api.askAssistant(branchCode, question, conversationId, signal);
  }
}

const aksi = { tanyaAsisten };

export default function useKirimPertanyaan() {
  return aksi;
}
