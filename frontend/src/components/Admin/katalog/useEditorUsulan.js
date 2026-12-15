import { api } from '../../../services/api';

// Hitung dampak dan simpan satu usulan dataset. Melempar galat apa adanya; sibuk dan galat dipegang komponen.
export default function useEditorUsulan(sumberId) {
  return {
    hitungDampak: (payload) => api.hitungDampakUsulan(sumberId, payload),
    simpanUsulan: (payload) => api.konfirmasiUsulan(sumberId, payload),
  };
}
