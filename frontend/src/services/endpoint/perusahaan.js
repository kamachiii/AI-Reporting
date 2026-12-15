import { apiClient } from './http';

// Admin: perusahaan, cabang, tenant, dan koneksi database.
export const apiPerusahaan = {
  getDbEngines: async (signal) => (await apiClient.get('/admin/db-engines',{signal})).data,
  getCompanies: async (signal) => {
    const response = await apiClient.get('/admin/companies', { signal });
    return response.data;
  },
  createCompany: async (data) => {
    const response = await apiClient.post('/admin/companies', data);
    return response.data;
  },
  updateCompany: async (code, data) => {
    const response = await apiClient.put(`/admin/companies/${encodeURIComponent(code)}`, data);
    return response.data;
  },
  deleteCompany: async (code) => {
    const response = await apiClient.delete(`/admin/companies/${encodeURIComponent(code)}`);
    return response.data;
  },
  getBranches: async (signal) => {
    const response = await apiClient.get('/admin/branches', { signal });
    return response.data;
  },
  getBranchesWithTenants: async () => {
    const response = await apiClient.get('/admin/branches-with-tenants');
    return response.data;
  },
  createBranch: async (data) => {
    const response = await apiClient.post('/admin/branches', data);
    return response.data;
  },
  updateBranch: async (code, data) => {
    const response = await apiClient.put(`/admin/branches/${encodeURIComponent(code)}`, data);
    return response.data;
  },
  deleteBranch: async (code) => {
    const response = await apiClient.delete(`/admin/branches/${encodeURIComponent(code)}`);
    return response.data;
  },
  getTenants: async (signal) => {
    const response = await apiClient.get('/admin/tenants', { signal });
    return response.data;
  },
  getDbConnections: async (signal) => {
    const response = await apiClient.get('/admin/db-connections', { signal });
    return response.data;
  },
  createDbConnection: async (data) => {
    const response = await apiClient.post('/admin/db-connections', data);
    return response.data;
  },
  updateDbConnection: async (id, data) => {
    const response = await apiClient.put(`/admin/db-connections/${id}`, data);
    return response.data;
  },
  deleteDbConnection: async (id) => {
    const response = await apiClient.delete(`/admin/db-connections/${id}`);
    return response.data;
  },
  testDbConnection: async (id) => {
    const response = await apiClient.post(`/admin/db-connections/${id}/test-connection`);
    return response.data;
  },
  testAllDbConnections: async (signal) => { 
    const response = await apiClient.get('/admin/db-connections/status', { signal });
    return response.data; // { "<id>": {status, message} }
  },
  setDbConnectionStatus: async (id, isActive) => {
    const response = await apiClient.put(`/admin/db-connections/${id}/status`, { is_active: isActive });
    return response.data;
  },
  createTenant: async (data) => {
    const response = await apiClient.post('/admin/tenants', data);
    return response.data;
  },
  updateTenantDb: async (branchCode, dbConnectionId) => {
    const response = await apiClient.put(`/admin/tenants/${encodeURIComponent(branchCode)}`, { branch_code: branchCode, db_connection_id: dbConnectionId });
    return response.data;
  },
  setTenantStatus: async (branchCode, isActive) => {
    const response = await apiClient.put(`/admin/tenants/${encodeURIComponent(branchCode)}/status`, { is_active: isActive });
    return response.data;
  },
  setTenantZonaWaktu: async (branchCode, zona) => {
    const response = await apiClient.put(`/admin/tenants/${encodeURIComponent(branchCode)}/zona-waktu`, { zona_waktu_data: zona });
    return response.data;
  },
  deleteTenant: async (branchCode) => {
    const response = await apiClient.delete(`/admin/tenants/${encodeURIComponent(branchCode)}`);
    return response.data;
  },
  setBranchStatus: async (code, isActive) => {
    const response = await apiClient.put(`/admin/branches/${encodeURIComponent(code)}/status`, { is_active: isActive });
    return response.data;
  },
  testTenantConnection: async (branch_code, data) => {
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branch_code)}/test-connection`, data || {});
    return response.data;
  },
  refreshTenantSchema: async (branch_code) => {
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branch_code)}/refresh-schema`);
    return response.data; 
  },
  getTenantKnowledgeBase: async (branchCode, signal) => {
    const response = await apiClient.get(`/admin/tenants/${encodeURIComponent(branchCode)}/knowledge-base`, {signal});
    return response.data; 
  },
  saveTenantKnowledgeBase: async (branchCode, data) => {
    const response = await apiClient.put(`/admin/tenants/${encodeURIComponent(branchCode)}/knowledge-base`, data);
    return response.data; 
  },
  validateTenantKnowledgeBase: async (branchCode, data) => {
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branchCode)}/knowledge-base/validate`, data);
    return response.data;
  },
};
