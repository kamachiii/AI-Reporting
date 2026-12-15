import { api } from '../../../services/api';

// Pemanggilan backend kuota dan riwayat pemakaian AI. Objeknya tetap (modul), jadi aman dipakai sebagai
// dependensi effect.
const AKSI = {
  // Mengembalikan daftar cabang beserta kuotanya; menolak bila responsnya tidak sesuai kontrak.
  muatKuota: async (signal) => {
    const response = await api.getAIQuotas(signal);
    if (!response || !Array.isArray(response.tenants)) {
      throw new Error('Respons daftar kuota tidak sesuai kontrak: daftar cabang tidak tersedia.');
    }
    return response.tenants;
  },
  simpanKuota: (kodeCabang, payload) => api.updateAIQuota(kodeCabang, payload),
  resetKuota: (kodeCabang) => api.resetAIQuota(kodeCabang),
  // Riwayat pemakaian memakai endpoint dashboard (mendukung periode dan banyak cabang).
  muatRiwayat: (params, signal) => api.getAdminDashboard(params, signal),
};

export default function useKuotaAI() {
  return AKSI;
}
