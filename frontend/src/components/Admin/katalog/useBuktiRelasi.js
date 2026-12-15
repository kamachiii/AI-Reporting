import { api } from '../../../services/api';

// Hitung bukti lalu simpan satu pilihan relasi. Melempar galat apa adanya; status sibuk dan galat dipegang komponen.
export default function useBuktiRelasi(sumberId) {
  return {
    hitungBukti: (pilihan) => api.buktiRelasi(sumberId, pilihan),
    simpanRelasi: (pilihan) => api.simpanRelasi(sumberId, pilihan),
  };
}
