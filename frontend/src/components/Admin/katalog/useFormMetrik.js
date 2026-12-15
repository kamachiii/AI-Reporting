import { api } from '../../../services/api';

// Pemanggilan backend untuk formulir metrik; melempar galat apa adanya (galat ditampilkan di dalam formulir).
export default function useFormMetrik(dataset, awal) {
  return {
    simpan: (payload) => (awal
      ? api.ubahKatalogMetrik(awal.id, payload)
      : api.buatKatalogMetrik(dataset.id, payload)),
  };
}
