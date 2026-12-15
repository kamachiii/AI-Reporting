import { api } from '../../../services/api';

// Salin katalog dari sumber lain ke sumber tujuan; `terapkan` false = pratinjau saja. Melempar galat apa adanya.
export default function useSalinKatalog(tujuanId) {
  return {
    salin: (asalId, terapkan) => api.salinKatalog(tujuanId, { sumber_id: Number(asalId), terapkan }),
  };
}
