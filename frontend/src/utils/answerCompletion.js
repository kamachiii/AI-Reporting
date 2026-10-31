export const INCOMPLETE_ANSWER_NOTICE = 'Data berhasil diambil, tetapi AI gagal menyelesaikan jawaban. Hasil query terakhir dari permintaan ini ditampilkan; jawaban belum selesai.';

/** Old responses have no marker and retain their existing presentation. */
export function incompleteCurrentAnswer(value) {
  const marker = value?.answer_completion;
  return marker?.origin === 'current_request' && marker.data_available === true
    && marker.answer_complete === false && marker.narrative_complete === false
    && marker.cleanup_completed === true && marker.reason === 'provider_failure_after_sql';
}
