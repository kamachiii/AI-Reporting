import { api } from '../../../services/api';

// Pemanggilan backend fitur Evaluasi (run, pertanyaan uji, pratinjau SQL acuan). Objeknya tetap (modul),
// jadi aman dipakai sebagai dependensi effect.
const AKSI = {
  muatCabang: (signal) => api.getTenants(signal),
  // Daftar pengguna hanya pelengkap (pilihan penguji): galatnya ditelan menjadi null.
  muatData: (kode, batasRun, signal) => Promise.all([
    api.getEvalRuns(kode, batasRun, signal),
    api.getEvalCases(kode, signal),
    api.getUsers(signal).catch(() => null),
  ]),
  muatRun: (kode, runId, signal) => api.getEvalRun(kode, runId, signal),
  jalankanRun: (kode, testerId, batas) => api.runEval(kode, testerId, batas),
  ubahKasus: (kode, id, payload) => api.updateEvalCase(kode, id, payload),
  buatKasus: (kode, payload) => api.createEvalCase(kode, payload),
  hapusKasus: (kode, id) => api.deleteEvalCase(kode, id),
  pratinjauSql: (kode, sql) => api.previewEvalSql(kode, sql),
};

export default function useEvaluasi() {
  return AKSI;
}
