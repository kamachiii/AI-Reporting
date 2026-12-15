import { api } from '../../services/api';

// Pemanggilan backend untuk riwayat percakapan chat (daftar, pesan, hapus). Fungsi yang dikembalikan stabil, jadi
// aman dipakai di dependensi useCallback/useEffect. Nomor permintaan (createHistoryRequestGate), pembatalan, dan
// penerapan hasil ke state tetap dipegang UserWorkspace karena terjalin dengan state layarnya.
const aksi = {
  daftar: (branchCode, signal) => api.getConversations(branchCode, signal),
  pesan: (...args) => api.getConversationMessages(...args),
  hapus: (id) => api.deleteConversation(id),
  hapusSemua: (branchCode) => api.clearAllConversations(branchCode),
};

export default function useRiwayatPercakapan() {
  return aksi;
}
