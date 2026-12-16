import { api } from '../../services/api';

// Aksi atas satu jawaban asisten (unduh Excel). Fungsi yang dikembalikan stabil;
// status sibuk dan pesan galat tetap dipegang komponen pemakainya.
const eksporExcel = (payload) => api.exportExcel(payload);

export default function useAksiJawaban() {
  return { eksporExcel };
}
