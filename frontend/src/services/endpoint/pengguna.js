import { apiClient } from './http';

// Admin: pengguna.
export const apiPengguna = {
  getUsers: async (signal) => {
    const response = await apiClient.get('/admin/users', { signal });
    return response.data;
  },
  createUser: async (data) => {
    const response = await apiClient.post('/admin/users', data);
    return response.data;
  },
  updateUser: async (id, data) => {
    const response = await apiClient.put(`/admin/users/${id}`, data);
    return response.data;
  },
  setUserStatus: async (id, is_active) => {
    const response = await apiClient.put(`/admin/users/${id}/status`, { is_active });
    return response.data;
  },
  deleteUser: async (id) => {
    const response = await apiClient.delete(`/admin/users/${id}`);
    return response.data;
  },
  // Dashboard & kelola pengguna di wilayah admin (perusahaan / cabang).
  buatPenggunaWilayah: async (payload) => (await apiClient.post('/admin/perusahaan/pengguna', payload)).data,
  ubahPenggunaWilayah: async (id, payload) => (await apiClient.put(`/admin/perusahaan/pengguna/${id}`, payload)).data,
  setStatusPenggunaWilayah: async (id, payload) => (await apiClient.put(`/admin/perusahaan/pengguna/${id}/status`, payload)).data,
};
