import { apiClient } from './http';

// Admin: evaluasi (golden set) dan run-nya.
export const apiEvaluasi = {
  getEvalCases: async (branchCode, signal) => {
    const response = await apiClient.get(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases`, { signal });
    return response.data;
  },
  getEvalRuns: async (branchCode, limit = 20, signal) => {
    const response = await apiClient.get(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-runs`, { params: { limit }, signal });
    return response.data;
  },
  // Rincian satu run: ringkasan dan hasil tiap kasus (tanpa SQL yang dihasilkan AI).
  getEvalRun: async (branchCode, runId, signal) => {
    const response = await apiClient.get(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-runs/${runId}`, { signal });
    return response.data;
  },
  createEvalCase: async (branchCode, payload) => {
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases`, payload);
    return response.data;
  },
  // Hanya field yang dikirim yang berubah (semantik PUT di server). Dipakai juga untuk
  // menonaktifkan atau mengaktifkan kasus: { aktif: false }.
  updateEvalCase: async (branchCode, caseId, payload) => {
    const response = await apiClient.put(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases/${caseId}`, payload);
    return response.data;
  },
  // Menghapus kasus secara permanen. Pemanggil wajib meminta konfirmasi lebih dulu.
  deleteEvalCase: async (branchCode, caseId) => {
    const response = await apiClient.delete(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases/${caseId}`);
    return response.data;
  },
  // Menjalankan SQL acuan (setelah verifier) baca-saja dan mengembalikan paling banyak 20 baris
  // pertama, yaitu yang dibandingkan evaluasi. Tidak menyimpan apa pun.
  previewEvalSql: async (branchCode, sql) => {
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases/preview`, { sql_harapan: sql });
    return response.data;
  },
  // Satu permintaan menjalankan seluruh kasus aktif lewat AI sungguhan, jadi bisa memakan
  // beberapa menit. Batas waktunya sengaja jauh lebih panjang daripada permintaan biasa.
  runEval: async (branchCode, testerUserId, batas) => {
    const params = { tester_user_id: testerUserId };
    if (batas) params.batas = batas;
    // Server hanya memulai job (202) dan mengembalikan run_id; kemajuan dipantau lewat getEvalRun.
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-run`, null, { params });
    return response.data;
  },
};
