// Bentuk pesan di layar chat dan pembaruan murni atas daftar pesan (tanpa React, tanpa jaringan).
// Dipakai UserWorkspace (hook sesi riwayat/kirim); semua fungsi `tandai*` menerima daftar sebelumnya dan
// mengembalikan daftar baru, cocok sebagai isi `setMessages(prev => ...)`.
import { historyFailureMessage } from './historyFailure.js';
import { saranLanjutan } from './saranLanjutan.js';
import { pesanErrorChat, debugVerifierChat, kategoriErrorChat, failureChat } from './errorChat.js';

let messageSeq = 0;
export const nextMessageId = () => {
  messageSeq += 1;
  return `msg-${Date.now()}-${messageSeq}-${Math.random().toString(36).slice(2, 6)}`;
};

/** Satu baris riwayat server -> pesan layar. `allMsgs` dipakai mencari pertanyaan pengguna sebelumnya. */
export function pesanDariHistory(m, idx, allMsgs = []) {
  const id = m.id ? `h-${m.id}` : `h-${idx}-${m.created_at || ''}`;
  if (m.role === 'user') {
    return { id, role: 'user', text: m.content, createdAt: m.created_at };
  }
  let answer = null;
  try {
    const parsed = JSON.parse(m.content);
    const failure = historyFailureMessage(parsed, id, m.created_at);
    if (failure) return failure;
    if (parsed && (Array.isArray(parsed.rows) || parsed.source === 'clarification' || parsed.status === 'clarification_needed' || parsed.is_conversational_text || parsed.source === 'conversational')) {
      answer = parsed;
    }
  } catch {
    // konten non-JSON: tampilkan apa adanya
  }
  const prevUserMsg = allMsgs && idx > 0 ? allMsgs[idx - 1] : null;
  const questionText = answer?.question || prevUserMsg?.content || prevUserMsg?.text || '';

  if (answer) {
    return { id, role: 'assistant', status: 'done', answer, question: questionText, createdAt: m.created_at };
  }
  return { id, role: 'assistant', status: 'error', text: m.content, createdAt: m.created_at };
}

/** Isi `messages` dari balasan server (halaman pertama maupun halaman lama). */
export const pesanDariRiwayat = (data) => (data.messages || []).map((m, i, arr) => pesanDariHistory(m, i, arr));

/** Pesan halaman lama disisipkan di depan; id yang sudah tampil dibuang. */
export function gabungPesanLama(previous, data) {
  const seen = new Set(previous.map(m => m.id));
  return [...pesanDariRiwayat(data).filter(m => !seen.has(m.id)), ...previous];
}

/** Pasangan pesan baru saat pertanyaan dikirim: pertanyaan pengguna dan gelembung asisten "processing". */
export function pesanKirim(trimmed, assistantId) {
  return [
    { id: nextMessageId(), role: 'user', text: trimmed },
    { id: assistantId, role: 'assistant', status: 'processing', mode: 'vanna' },
  ];
}

export function tandaiTahap(prev, assistantId, teks) {
  return prev.map((m) => (m.id === assistantId ? { ...m, tahap: teks } : m));
}

export function tandaiSelesai(prev, assistantId, answer, question) {
  return prev.map((m) => (
    m.id === assistantId
      ? { ...m, status: 'done', answer, question, createdAt: new Date().toISOString() }
      : m
  ));
}

export function tandaiGagal(prev, assistantId, question, error) {
  return prev.map((m) => (
    m.id === assistantId
      ? { ...m, status: 'error', question, text: pesanErrorChat(error),
          errorKind: kategoriErrorChat(error),
          failure: failureChat(error),
          debugDetail: debugVerifierChat(error), usage: error?.response?.data?.usage }
      : m
  ));
}

/** Pesan yang masih memproses menjadi "stopped"; pertanyaan diambil dari pesan tepat sebelumnya. */
export function tandaiDihentikan(prev) {
  return prev.map((m, i) => (
    m.status === 'processing' ? { ...m, status: 'stopped', question: prev[i - 1]?.text } : m
  ));
}

/**
 * Saran hanya di bawah jawaban data terakhir yang lengkap; kosong saat memproses, tanpa cabang, atau bila
 * pesan terakhir pertanyaan/galat/klarifikasi/jawaban parsial/tanpa baris data.
 */
export function saranTerakhirDariPesan(messages, isProcessing, branchCode) {
  if (isProcessing || !branchCode) return [];
  const terakhir = messages[messages.length - 1];
  const a = terakhir?.answer;
  if (!terakhir || terakhir.role === 'user' || terakhir.status === 'error' || terakhir.status === 'processing') return [];
  if (!a || a.source === 'clarification' || a.status === 'clarification_needed' || a.is_partial) return [];
  const adaData = (a.rows?.length || 0) > 0 || (a.tabs || []).some((t) => (t.rows?.length || 0) > 0);
  return adaData ? saranLanjutan(terakhir.question) : [];
}
