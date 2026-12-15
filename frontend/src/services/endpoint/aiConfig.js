import { apiClient } from './http';

// Admin: konfigurasi dan model AI, kuota, dashboard, dan log audit.
export const apiAiConfig = {
  getAdminDashboard: async (params={},signal) => (await apiClient.get('/admin/ai-metrics/dashboard',{params,signal})).data,
  getAIConfigs: async (signal) => {
    const response = await apiClient.get('/admin/ai-configs', { signal });
    return response.data;
  },
  getAuditLogs: async (params = {}, signal) => {
    const response = await apiClient.get('/admin/audit-logs', { params, signal, paramsSerializer:{indexes:null} });
    return response.data;
  },
  getAuditLogsLlm: async (params = {}, signal) => (await apiClient.get('/admin/audit-logs/llm', { params, signal, paramsSerializer:{indexes:null} })).data,
  getAuditLogsSql: async (params = {}, signal) => (await apiClient.get('/admin/audit-logs/sql', { params, signal, paramsSerializer:{indexes:null} })).data,
  getAuditLogsAdmin: async (params = {}, signal) => (await apiClient.get('/admin/audit-logs/admin', { params, signal, paramsSerializer:{indexes:null} })).data,
  // bagian 'cabang' melewati daftar provider dan kategori (pemindaian JSON seluruh log) untuk tab yang tidak memakainya.
  getAuditLogOptions: async (signal,bagian='semua') => (await apiClient.get('/admin/audit-logs/options',{signal,params:bagian==='semua' ? undefined : {bagian}})).data,
  getAuditLog: async (id,signal) => (await apiClient.get(`/admin/audit-logs/${encodeURIComponent(id)}`,{signal})).data,
  getErrorIncidentSummary: async (signal) => (await apiClient.get('/admin/errors/summary',{signal})).data,
  getErrorIncidents: async (params={},signal) => (await apiClient.get('/admin/errors',{params,signal})).data,
  updateErrorIncidentStatus: async (id,status) => (await apiClient.patch(`/admin/errors/${encodeURIComponent(id)}/status`,{status})).data,
  getAIQuotas: async (signal) => (await apiClient.get('/admin/ai-quotas', { signal })).data,
  updateAIQuota: async (branchCode, settings) => (await apiClient.patch(`/admin/ai-quotas/${encodeURIComponent(branchCode)}`, settings)).data,
  resetAIQuota: async (branchCode) => (await apiClient.post(`/admin/ai-quotas/${encodeURIComponent(branchCode)}/reset`)).data,
  createAIConfig: async (data) => {
    const response = await apiClient.post('/admin/ai-configs', data);
    return response.data;
  },
  updateAIConfig: async (id, data) => {
    const response = await apiClient.put(`/admin/ai-configs/${id}`, data);
    return response.data;
  },
  deleteAIConfig: async (id) => {
    const response = await apiClient.delete(`/admin/ai-configs/${id}`);
    return response.data;
  },
  testAIConfig: async (id) => {
    const response = await apiClient.post(`/admin/ai-configs/${id}/test`);
    return response.data;
  },
  testAllAIConfigs: async (signal) => {
    const response = await apiClient.post('/admin/ai-configs/test-all', null, { signal });
    return response.data; // { "<id>": {status, message} }
  },
  fetchProviderModels: async (provider, api_key, api_type, base_url, config_id) => {
    const response = await apiClient.post('/admin/ai-providers/models', { 
      provider, api_key, api_type, base_url, config_id 
    });
    return response.data;
  },
  testAIConfigDraft: async (api_type, base_url, api_key, config_id) => {
    const response = await apiClient.post('/admin/ai-configs/test-draft', {
      api_type, base_url, api_key, config_id
    });
    return response.data;
  },
};
