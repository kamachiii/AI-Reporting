import { apiClient } from './http';

// Admin: basis pengetahuan global dan glosarium.
export const apiKb = {
  getGlobalKBStats: async () => {
    const response = await apiClient.get('/admin/global-kb/stats');
    return response.data;
  },
  getGlosariumPerusahaan: async (companyCode, signal) => {
    const response = await apiClient.get('/admin/perusahaan/glosarium', {
      params: { company_code: companyCode }, signal,
    });
    return response.data;
  },
  saveGlosariumPerusahaan: async (companyCode, items) => {
    const response = await apiClient.put('/admin/perusahaan/glosarium', { items }, {
      params: { company_code: companyCode },
    });
    return response.data;
  },
  getGlobalKBItems: async ({ kind, q, limit = 25, offset = 0 } = /** @type {{ kind?: string, q?: string, limit?: number, offset?: number }} */ ({})) => {
    /** @type {Record<string, string | number>} */
    const params = { limit, offset };
    if (kind) params.kind = kind;
    if (q) params.q = q;
    const response = await apiClient.get('/admin/global-kb/items', { params });
    return response.data;
  },
  /** @param {import('../../types/api').Skema['GlobalKBItemCreate']} data */
  createGlobalKBItem: async (data) => {
    const response = await apiClient.post('/admin/global-kb/items', data);
    return response.data;
  },
  /** @param {import('../../types/api').Skema['GlobalKBItemUpdate']} data */
  updateGlobalKBItem: async (id, data) => {
    const response = await apiClient.put(`/admin/global-kb/items/${id}`, data);
    return response.data;
  },
  deleteGlobalKBItem: async (id) => {
    const response = await apiClient.delete(`/admin/global-kb/items/${id}`);
    return response.data;
  },
};
