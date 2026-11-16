import axios from 'axios';
import { DEFAULT_CHAT_BUDGET, withChatBudget } from '../utils/chatRequestBudget';
import { buildExportPayload } from '../utils/exportPayload';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

async function loadChatBudget(signal) {
  try {
    return (await apiClient.get('/chat/runtime-config',{timeout:5000,signal})).data;
  } catch(error) {
    // Compatibility with an older backend without this optional endpoint.
    if(error.response?.status===404)return DEFAULT_CHAT_BUDGET;
    throw error;
  }
}

// Interceptor untuk menyisipkan token JWT ke setiap request
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Interceptor response: sesi kadaluarsa / tidak valid -> auto logout.
// Pengecualian: 401 dari endpoint login sendiri (salah password) TIDAK memicu logout.
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const isLoginCall = error.config?.url?.includes('/auth/login');
    if (error.response?.status === 401 && !isLoginCall) {
      localStorage.removeItem('access_token');
      localStorage.removeItem('user_data');
      sessionStorage.setItem('session_expired', '1');
      window.location.reload();
    }
    return Promise.reject(error);
  }
);

export const api = {
  getMe: async (signal) => (await apiClient.get('/auth/me',{signal})).data,
  getDbEngines: async (signal) => (await apiClient.get('/admin/db-engines',{signal})).data,
  getChatUsage: async (branchCode, options={}) => (await apiClient.get('/chat/usage', { params:{ branch_code:branchCode, ...options } })).data,
  listQuestionTemplates: async (params={},signal) => (await apiClient.get('/chat/templates',{params,signal})).data,
  getAdminUsage: async (params={},signal) => (await apiClient.get('/admin/ai-metrics/usage',{params,signal})).data,
  getAdminDashboard: async (params={},signal) => (await apiClient.get('/admin/ai-metrics/dashboard',{params,signal})).data,
  createQuestionTemplate: async (data) => (await apiClient.post('/chat/templates',data)).data,
  updateQuestionTemplate: async (id,data) => (await apiClient.put(`/chat/templates/${id}`,data)).data,
  deleteQuestionTemplate: async (id) => (await apiClient.delete(`/chat/templates/${id}`)).data,
  createTemplateRun: async (id,payload) => (await apiClient.post(`/chat/templates/${id}/runs`,payload)).data,
  previewTemplate: async (id,payload) => (await apiClient.post(`/chat/templates/${id}/preview`,payload)).data,
  listTemplateRuns: async (branchCode) => (await apiClient.get('/chat/template-runs',{params:{branch_code:branchCode}})).data,
  getTemplateRun: async (id) => (await apiClient.get(`/chat/template-runs/${id}`)).data,
  executeTemplateItem: async (id,index) => withChatBudget(loadChatBudget,
    async ({timeoutMs,signal}) => (await apiClient.post(`/chat/template-runs/${id}/items/${index}`,null,{timeout:timeoutMs,signal})).data),
  // ==========================================
  // 1. AUTH
  // ==========================================
  login: async (username, password) => {
    const response = await apiClient.post('/auth/login', { username, password });
    return response.data;
  },

  // ==========================================
  // 2. ADMIN: COMPANY, BRANCH, & TENANT
  // ==========================================
  getCompanies: async (signal) => {
    const response = await apiClient.get('/admin/companies', { signal });
    return response.data;
  },
  createCompany: async (data) => {
    const response = await apiClient.post('/admin/companies', data);
    return response.data;
  },
  updateCompany: async (code, data) => {
    const response = await apiClient.put(`/admin/companies/${code}`, data);
    return response.data;
  },
  deleteCompany: async (code) => {
    const response = await apiClient.delete(`/admin/companies/${code}`);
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
    const response = await apiClient.put(`/admin/branches/${code}`, data);
    return response.data;
  },
  deleteBranch: async (code) => {
    const response = await apiClient.delete(`/admin/branches/${code}`);
    return response.data;
  },

  getTenants: async (signal) => {
    const response = await apiClient.get('/admin/tenants', { signal });
    return response.data;
  },
  // Registry Database (kredensial didaftarkan sekali, cabang tinggal pilih)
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
    // Status koneksi dipakai untuk tampilan: GET tanpa jejak audit.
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
    const response = await apiClient.put(`/admin/tenants/${branchCode}`, { branch_code: branchCode, db_connection_id: dbConnectionId });
    return response.data;
  },
  setTenantStatus: async (branchCode, isActive) => {
    const response = await apiClient.put(`/admin/tenants/${branchCode}/status`, { is_active: isActive });
    return response.data;
  },
  deleteTenant: async (branchCode) => {
    const response = await apiClient.delete(`/admin/tenants/${branchCode}`);
    return response.data;
  },
  setBranchStatus: async (code, isActive) => {
    const response = await apiClient.put(`/admin/branches/${code}/status`, { is_active: isActive });
    return response.data;
  },
  testTenantConnection: async (branch_code, data) => {
    const response = await apiClient.post(`/admin/tenants/${branch_code}/test-connection`, data || {});
    return response.data;
  },
  refreshTenantSchema: async (branch_code) => {
    const response = await apiClient.post(`/admin/tenants/${branch_code}/refresh-schema`);
    return response.data; // { message, tables, columns }
  },
  // Knowledge Base tenant (F2.0) — lapisan semantik untuk AI
  getTenantKnowledgeBase: async (branchCode, signal) => {
    const response = await apiClient.get(`/admin/tenants/${encodeURIComponent(branchCode)}/knowledge-base`, {signal});
    return response.data; // { branch_code, knowledge_base, updated_at, sumber }
  },
  saveTenantKnowledgeBase: async (branchCode, data) => {
    const response = await apiClient.put(`/admin/tenants/${encodeURIComponent(branchCode)}/knowledge-base`, data);
    return response.data; // { message, knowledge_base, perubahan }
  },
  validateTenantKnowledgeBase: async (branchCode, data) => {
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branchCode)}/knowledge-base/validate`, data);
    return response.data; // { ok, errors } — dry-run, tidak menyimpan
  },

  // ==========================================
  // 3. ADMIN: USERS
  // ==========================================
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

  // ==========================================
  // 4. ADMIN: AI CONFIGS & MODELS
  // ==========================================
  getAIConfigs: async (signal) => {
    const response = await apiClient.get('/admin/ai-configs', { signal });
    return response.data;
  },
  getAuditLogs: async (params = {}, signal) => {
    const response = await apiClient.get('/admin/audit-logs', { params, signal, paramsSerializer:{indexes:null} });
    return response.data;
  },
  getAuditLogOptions: async (signal) => (await apiClient.get('/admin/audit-logs/options',{signal})).data,
  getAuditLog: async (id,signal) => (await apiClient.get(`/admin/audit-logs/${encodeURIComponent(id)}`,{signal})).data,
  getErrorIncidentSummary: async (signal) => (await apiClient.get('/admin/errors/summary',{signal})).data,
  getErrorIncidents: async (params={},signal) => (await apiClient.get('/admin/errors',{params,signal})).data,
  updateErrorIncidentStatus: async (id,status) => (await apiClient.patch(`/admin/errors/${encodeURIComponent(id)}/status`,{status})).data,
  getAIMetricsOverview: async () => {
    const response = await apiClient.get('/admin/ai-metrics/overview');
    return response.data;
  },
  getAIMetricsTimeline: async (days = 7) => {
    const response = await apiClient.get('/admin/ai-metrics/timeline', { params: { days } });
    return response.data;
  },
  getAIMetricsBranchUsage: async () => {
    const response = await apiClient.get('/admin/ai-metrics/branch-usage');
    return response.data;
  },
  updateBranchQuota: async (branchCode, quotas) => {
    const payload = typeof quotas === 'object' && quotas !== null
      ? quotas
      : { daily_token_quota: quotas };
    const response = await apiClient.patch(`/admin/ai-metrics/branch-quota/${branchCode}`, payload);
    return response.data;
  },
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

  // ==========================================
  // 5. CHAT USER — Agent Vanna
  // ==========================================
  // Jawaban: {source, confidence, sql, params, columns, rows, row_count,
  //           truncated, duration_ms, memory_id}
  // memory_id hanya terisi untuk jawaban baru (SQL memory pending) —
  // dipakai tombol feedback "Jawaban benar/salah".
  askAssistant: async (branchCode, question, conversationId = null, signal = undefined) => {
    const payload = { branch_code: branchCode, question };
    if (conversationId) {
      payload.conversation_id = conversationId;
    }
    return withChatBudget(loadChatBudget,async (requestSignal,timeoutMs)=>
      (await apiClient.post('/chat/query',payload,{timeout:timeoutMs,signal:requestSignal})).data,{signal});
  },
  getConversations: async (branchCode, signal) => {
    const response = await apiClient.get('/chat/conversations', {
      params: { branch_code: branchCode }, signal,
    });
    return response.data;
  },
  // Streaming SSE: status progres + jawaban akhir. Event galat dilempar
  // sebagai error berbentuk axios ({response:{status, data:{detail}}})
  // agar pesanErrorChat di UserWorkspace bisa dipakai ulang.
  // Retry as REST only if the backend explicitly does not support SSE.
  askAssistantStream: async ({ branchCode, question, conversationId = null, onEvent, signal }) => {
    const token = localStorage.getItem('access_token');
    const payload = { branch_code: branchCode, question };
    if (conversationId) {
      payload.conversation_id = conversationId;
    }
    return withChatBudget(loadChatBudget,async (requestSignal)=>{
    const resp = await fetch(`${API_BASE_URL}/chat/query-stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
      signal: requestSignal,
    });
    if (!resp.ok || !resp.body) {
      // Server mengirim alasan yang bisa dibaca (mis. akun admin tidak punya
      // akses chat). Tampilkan alasan itu, bukan kode status mentah.
      let detail = `stream HTTP ${resp.status}`;
      try {
        const isi = await resp.json();
        if (typeof isi?.detail === 'string' && isi.detail.trim()) detail = isi.detail;
      } catch {
        // Bukan JSON: pakai pesan bawaan.
      }
      const error = { response: { status: resp.status, data: { detail } },
        safeFallback: [404,405,501].includes(resp.status) };
      throw error;
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    let final = null;
    try { for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const parts = buf.split('\n\n');
      buf = parts.pop();
      for (const p of parts) {
        const line = p.split('\n').find((l) => l.startsWith('data: '));
        if (!line) continue;
        const ev = JSON.parse(line.slice(6));
        if (ev.jenis === 'selesai') {
          final = ev.jawaban;
        } else if (ev.jenis === 'galat') {
            throw { response: { status: ev.status || 500, data: { detail: ev.detail, failure:ev.failure, conversation_id:ev.conversation_id, usage:ev.usage } } };
        } else if (onEvent) {
          onEvent(ev);
        }
      }
    } } finally { await reader.cancel().catch(()=>{}); }
    if (!final) throw new Error('stream berakhir tanpa jawaban akhir');
    return final;
    },{signal});
  },
   getConversationMessages: async (conversationId, beforeId = null) => {
      const response = await apiClient.get(`/chat/conversations/${conversationId}`, { params: beforeId ? {before_id:beforeId} : {} });
    return response.data;
  },
  deleteConversation: async (conversationId) => {
    const response = await apiClient.delete(`/chat/conversations/${conversationId}`);
    return response.data;
  },
  clearAllConversations: async (branchCode) => {
    const response = await apiClient.delete('/chat/conversations', {
      params: { branch_code: branchCode },
    });
    return response.data;
  },
  // Riwayat percakapan lama / default:
  fetchChatHistory: async (branchCode) => {
    const response = await apiClient.get('/chat/history',
      { params: { branch_code: branchCode } });
    return response.data;
  },
  // Feedback jawaban (SQL memory) dihapus — migrasi 032. Tidak ada lagi
  // memori pending yang bisa dikonfirmasi/ditolak dari UI chat.
  explainChat: async ({ branchCode, question, sql, rows }) => {
    const response = await apiClient.post('/chat/explain', {
      branch_code: branchCode,
      question,
      sql,
      rows,
    });
    return response.data;
  },
  trainVanna: async ({ branchCode, question, sql }) => {
    const response = await apiClient.post('/chat/train', {
      branch_code: branchCode,
      question,
      sql,
    });
    return response.data;
  },
  exportExcel: async ({ branchCode, question, tabName, tabId, rows, columns, sql, tabs, queryId, conversationId }) => {
    const payload = buildExportPayload({ branchCode, question, tabName, tabId, rows, columns, sql, tabs, queryId, conversationId });
    const response = await apiClient.post('/chat/export-excel', payload, {
      responseType: 'blob',
    });
    return response;
  },

  // ==========================================
  // 6. ADMIN: GLOBAL KNOWLEDGE BASE (F3/F3.1)
  // ==========================================
  getGlobalKBStats: async () => {
    const response = await apiClient.get('/admin/global-kb/stats');
    return response.data;
  },
  getGlobalKBItems: async ({ kind, q, limit = 25, offset = 0 } = {}) => {
    const params = { limit, offset };
    if (kind) params.kind = kind;
    if (q) params.q = q;
    const response = await apiClient.get('/admin/global-kb/items', { params });
    return response.data;
  },
  getGlobalKBItem: async (id) => {
    const response = await apiClient.get(`/admin/global-kb/items/${id}`);
    return response.data;
  },
  createGlobalKBItem: async (data) => {
    const response = await apiClient.post('/admin/global-kb/items', data);
    return response.data;
  },
  updateGlobalKBItem: async (id, data) => {
    const response = await apiClient.put(`/admin/global-kb/items/${id}`, data);
    return response.data;
  },
  deleteGlobalKBItem: async (id) => {
    const response = await apiClient.delete(`/admin/global-kb/items/${id}`);
    return response.data;
  },
  syncGlobalKB: async () => {
    const response = await apiClient.post('/admin/global-kb/sync');
    return response.data;
  },

  // ==========================================
  // 7. DASHBOARD USER (F5) — ringkasan Unit & Bengkel
  // ==========================================
  // Response: {branch_code, dari, sampai, cabang, kemampuan, metrik}
  // Tiap metrik: {ok, available, rows, alasan?, sql?}
  getDashboardCabang: async (branchCode) => {
    const response = await apiClient.get('/dashboard/cabang', {
      params: { branch_code: branchCode },
    });
    return response.data; // { cabang: [{kode, nama}] }
  },
  getDashboardUnit: async ({ branchCode, dari, sampai, cabang = [] }) => {
    const params = { branch_code: branchCode, dari, sampai };
    if (cabang.length > 0) params.cabang = cabang.join(',');
    const response = await apiClient.get('/dashboard/unit', {
      params, timeout: 60000,
    });
    return response.data;
  },
  getDashboardBengkel: async ({ branchCode, dari, sampai, cabang = [] }) => {
    const params = { branch_code: branchCode, dari, sampai };
    if (cabang.length > 0) params.cabang = cabang.join(',');
    const response = await apiClient.get('/dashboard/bengkel', {
      params, timeout: 60000,
    });
    return response.data;
  },

  // ------------------------------------------
  // 8b. ADMIN: IZIN ROLE (Fase C RBAC)
  // ------------------------------------------
  getRoles: async (signal) => {
    const response = await apiClient.get('/admin/roles', { signal });
    return response.data;
  },
  updateRole: async (role, payload) => {
    const response = await apiClient.put('/admin/roles/' + role, payload);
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

  // ------------------------------------------
  // (9. ADMIN: ANTREAN PROMOSI KB dihapus — migrasi 032)
  // ------------------------------------------

  // ------------------------------------------
  // (10. ADMIN: kategori akses, delegasi & panel perusahaan — migrasi 033)
  // ------------------------------------------
  getKategori: async (signal) => (await apiClient.get('/admin/kategori', { signal })).data,
  createKategori: async (payload) => (await apiClient.post('/admin/kategori', payload)).data,
  updateKategori: async (id, payload) => (await apiClient.put(`/admin/kategori/${id}`, payload)).data,
  deleteKategori: async (id) => (await apiClient.delete(`/admin/kategori/${id}`)).data,
  getKategoriSumber: async (signal) => (await apiClient.get('/admin/kategori/sumber', { signal })).data,
  getKategoriRingkasan: async (id, signal) => (await apiClient.get(`/admin/kategori/sumber/${id}/ringkasan`, { signal })).data,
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
  cabutPlatformAdmin: async (userId) => (await apiClient.delete(`/admin/platform-admins/${userId}`)).data,
  getCompanyAdmins: async (params, signal) => (await apiClient.get('/admin/company-admins', { params, signal })).data,
  angkatCompanyAdmin: async (userId, companyCode) => (await apiClient.post('/admin/company-admins', { user_id: userId, company_code: companyCode })).data,
  cabutCompanyAdmin: async (userId, companyCode) => (await apiClient.delete(`/admin/company-admins/${userId}/${encodeURIComponent(companyCode)}`)).data,
  getPerusahaanRingkasan: async (signal) => (await apiClient.get('/admin/perusahaan/ringkasan', { signal })).data,
  getKatalogKategori: async (signal) => (await apiClient.get('/admin/perusahaan/katalog-kategori', { signal })).data,
  getPerusahaanCabang: async (company, signal) => (await apiClient.get('/admin/perusahaan/cabang', { params: { company_code: company }, signal })).data,
  getPerusahaanPengguna: async (company, signal) => (await apiClient.get('/admin/perusahaan/pengguna', { params: { company_code: company }, signal })).data,
  getPerusahaanRoles: async (company, signal) => (await apiClient.get('/admin/perusahaan/roles', { params: { company_code: company }, signal })).data,
  buatRolePerusahaan: async (payload) => (await apiClient.post('/admin/perusahaan/roles', payload)).data,
  getRoleKategori: async (role, company, signal) => (await apiClient.get(`/admin/perusahaan/roles/${encodeURIComponent(role)}/kategori`, { params: { company_code: company }, signal })).data,
  setRoleKategori: async (role, payload) => (await apiClient.put(`/admin/perusahaan/roles/${encodeURIComponent(role)}/kategori`, payload)).data,
  // Dashboard & kelola pengguna di wilayah admin (perusahaan / cabang).
  getDashboardWilayah: async (params, signal) => (await apiClient.get('/admin/perusahaan/dashboard', { params, signal })).data,
  buatPenggunaWilayah: async (payload) => (await apiClient.post('/admin/perusahaan/pengguna', payload)).data,
  ubahPenggunaWilayah: async (id, payload) => (await apiClient.put(`/admin/perusahaan/pengguna/${id}`, payload)).data,
  setStatusPenggunaWilayah: async (id, payload) => (await apiClient.put(`/admin/perusahaan/pengguna/${id}/status`, payload)).data,
};
