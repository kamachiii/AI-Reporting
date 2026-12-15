import { api } from '../../services/api';

// Pemanggilan backend untuk template pertanyaan (riwayat eksekusi, simpan, hapus, pratinjau, jalankan). Fungsi yang
// dikembalikan stabil, jadi aman dipakai di dependensi efek. Penjaga balapan, pembatalan, dan pesan galat tetap
// dipegang QuestionTemplates karena terjalin dengan state modalnya.
const aksi = {
  daftarRiwayat: (branchCode) => api.listTemplateRuns(branchCode),
  ambilRun: (id) => api.getTemplateRun(id),
  simpan: (id, payload) => (id ? api.updateQuestionTemplate(id, payload) : api.createQuestionTemplate(payload)),
  hapus: (id) => api.deleteQuestionTemplate(id),
  pratinjau: (id, badan) => api.previewTemplate(id, badan),
  buatRun: (id, badan) => api.createTemplateRun(id, badan),
  jalankanItem: (runId, index, signal) => api.executeTemplateItem(runId, index, signal),
};

export default function useTemplatePertanyaan() {
  return aksi;
}
