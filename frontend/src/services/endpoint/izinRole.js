import { apiClient } from './http';

// Admin: role dan izin role.
export const apiIzinRole = {
  getRoles: async (signal) => {
    const response = await apiClient.get('/admin/roles', { signal });
    return response.data;
  },
  updateRole: async (role, payload) => {
    const response = await apiClient.put('/admin/roles/' + role, payload);
    return response.data;
  },
  getRoleCakupan: async (role, signal) => {
    const response = await apiClient.get(`/admin/roles/${encodeURIComponent(role)}/cakupan`, { signal });
    return response.data;
  },
  updateRoleCakupan: async (role, payload) => {
    const response = await apiClient.put(`/admin/roles/${encodeURIComponent(role)}/cakupan`, payload);
    return response.data;
  },
  createRole: async (payload) => {
    const response = await apiClient.post('/admin/roles', payload);
    return response.data;
  },
  getRoleSources: async (signal) => {
    const response = await apiClient.get('/admin/roles/sources', { signal });
    return response.data;
  },
  getRoleSourceMappings: async (role, signal) => {
    const response = await apiClient.get(`/admin/roles/${encodeURIComponent(role)}/sources`, { signal });
    return response.data;
  },
  getRoleSource: async (role, sourceId, signal) => {
    const response = await apiClient.get(`/admin/roles/${encodeURIComponent(role)}/sources/${sourceId}`, { signal });
    return response.data;
  },
  updateRoleSource: async (role, sourceId, payload) => {
    const response = await apiClient.put(`/admin/roles/${encodeURIComponent(role)}/sources/${sourceId}`, payload);
    return response.data;
  },
};
