import { apiClient } from './http';

// Admin: kategori akses, delegasi, dan panel perusahaan.
export const apiKategori = {
  getKategori: async (signal) => (await apiClient.get('/admin/kategori', { signal })).data,
  createKategori: async (payload) => (await apiClient.post('/admin/kategori', payload)).data,
  updateKategori: async (id, payload) => (await apiClient.put(`/admin/kategori/${id}`, payload)).data,
  deleteKategori: async (id) => (await apiClient.delete(`/admin/kategori/${id}`)).data,
  getKategoriSumber: async (signal) => (await apiClient.get('/admin/kategori/sumber', { signal })).data,
  getKategoriKatalog: async (id, params, signal) => (await apiClient.get(`/admin/kategori/sumber/${id}/katalog`, { params, signal })).data,
  getKategoriObjek: async (id, params, signal) => (await apiClient.get(`/admin/kategori/sumber/${id}/objek`, { params, signal })).data,
  petakanObjek: async (id, payload) => (await apiClient.post(`/admin/kategori/sumber/${id}/pemetaan`, payload)).data,
  lepasPemetaan: async (id, payload) => (await apiClient.delete(`/admin/kategori/sumber/${id}/pemetaan`, { data: payload })).data,
  getPratinjauAktivasi: async (id, branchCode, signal) => (await apiClient.get(
    `/admin/kategori/sumber/${id}/pratinjau-aktivasi`,
    { params: branchCode ? { branch_code: branchCode } : undefined, signal },
  )).data,
  setModeSumber: async (id, mode) => (await apiClient.put(`/admin/kategori/sumber/${id}/mode`, { mode })).data,
  getPlatformAdmins: async (signal) => (await apiClient.get('/admin/platform-admins', { signal })).data,
  angkatPlatformAdmin: async (userId) => (await apiClient.post('/admin/platform-admins', { user_id: userId })).data,
  cabutPlatformAdmin: async (userId) => (await apiClient.delete(`/admin/platform-admins/${encodeURIComponent(userId)}`)).data,
  getCompanyAdmins: async (params, signal) => (await apiClient.get('/admin/company-admins', { params, signal })).data,
  angkatCompanyAdmin: async (userId, companyCode) => (await apiClient.post('/admin/company-admins', { user_id: userId, company_code: companyCode })).data,
  cabutCompanyAdmin: async (userId, companyCode) => (await apiClient.delete(`/admin/company-admins/${encodeURIComponent(userId)}/${encodeURIComponent(companyCode)}`)).data,
  getPerusahaanRingkasan: async (signal) => (await apiClient.get('/admin/perusahaan/ringkasan', { signal })).data,
  getKatalogKategori: async (signal) => (await apiClient.get('/admin/perusahaan/katalog-kategori', { signal })).data,
  getPerusahaanCabang: async (company, signal) => (await apiClient.get('/admin/perusahaan/cabang', { params: { company_code: company }, signal })).data,
  getPerusahaanPengguna: async (company, signal) => (await apiClient.get('/admin/perusahaan/pengguna', { params: { company_code: company }, signal })).data,
  getPerusahaanRoles: async (company, signal) => (await apiClient.get('/admin/perusahaan/roles', { params: { company_code: company }, signal })).data,
  buatRolePerusahaan: async (payload) => (await apiClient.post('/admin/perusahaan/roles', payload)).data,
  getRoleKategori: async (role, company, signal) => (await apiClient.get(`/admin/perusahaan/roles/${encodeURIComponent(role)}/kategori`, { params: { company_code: company }, signal })).data,
  setRoleKategori: async (role, payload) => (await apiClient.put(`/admin/perusahaan/roles/${encodeURIComponent(role)}/kategori`, payload)).data,
};
