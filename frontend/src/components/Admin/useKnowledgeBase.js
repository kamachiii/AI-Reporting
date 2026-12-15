import { api } from '../../services/api';

// Pemanggilan backend halaman Pengetahuan. Objeknya tetap (modul), jadi aman dipakai sebagai dependensi effect.
const AKSI = {
  muatTenants: () => api.getTenants(),
};

export default function useKnowledgeBase() {
  return AKSI;
}
