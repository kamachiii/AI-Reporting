import { api } from '../../services/api';

// Aksi atas satu jawaban asisten (penjelasan naratif dan unduh Excel). Fungsi yang dikembalikan stabil;
// status sibuk dan pesan galat tetap dipegang komponen pemakainya.
const jelaskan = (payload) => api.explainChat(payload);
const eksporExcel = (payload) => api.exportExcel(payload);

export default function useAksiJawaban() {
  return { jelaskan, eksporExcel };
}
