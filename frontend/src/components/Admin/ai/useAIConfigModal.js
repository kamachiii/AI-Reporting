import { api } from '../../../services/api';

// Pemanggilan backend untuk modal konfigurasi AI. Objeknya tetap (modul), jadi aman dipakai sebagai dependensi effect.
const AKSI = {
  // Opsi TargetPicker sesuai scope; null bila scope itu tidak memakai pilihan target.
  muatOpsiTarget: (scope) => {
    if (scope === 'tenant') {
      return api.getBranchesWithTenants().then((rows) => (rows || [])
        .filter((r) => r.is_active && r.company_active && r.tenant_active && r.db_connection_active && r.db_host)
        .map((r) => ({ value: r.code, label: `${r.code}: ${r.name}`, sub: `${r.db_name_label || ''}` })));
    }
    if (scope === 'user') {
      return api.getUsers().then((rows) => (rows || [])
        .filter((u) => u.role === 'user')
        .map((u) => ({ value: u.username, label: u.username, sub: u.email || '' })));
    }
    return null;
  },
  ujiDraft: (apiType, baseUrl, apiKey, idEdit) => api.testAIConfigDraft(apiType, baseUrl, apiKey, idEdit),
  ambilModel: (provider, apiKey, apiType, baseUrl, idEdit) => api.fetchProviderModels(provider, apiKey, apiType, baseUrl, idEdit),
};

export default function useAIConfigModal() {
  return AKSI;
}
