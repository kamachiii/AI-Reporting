import { api } from '../../services/api';

// Pemanggilan backend Pusat Error. Objeknya tetap (modul), jadi aman dipakai sebagai dependensi effect.
const AKSI = {
  muatInsiden: (params, signal) => api.getErrorIncidents(params, signal),
  ubahStatus: (id, status) => api.updateErrorIncidentStatus(id, status),
};

export default function useErrorCenter() {
  return AKSI;
}
