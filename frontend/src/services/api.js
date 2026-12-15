import axios from 'axios';
import { DEFAULT_CHAT_BUDGET, withChatBudget } from '../utils/chatRequestBudget';
import { buildExportPayload } from '../utils/exportPayload';
import { buatParserSse } from '../utils/sseParser';
import { akhiriSesiKedaluwarsa } from '../utils/sesi';

// Sesi browser memakai cookie HttpOnly (review 4.5). Cookie SameSite=Lax hanya ikut bila host halaman dan host API
// satu situs, jadi bawaan dev mengikuti host halaman (localhost tetap localhost, 127.0.0.1 tetap 127.0.0.1).
const HOST_HALAMAN = globalThis.location?.hostname || '127.0.0.1';
const API_BASE_URL = import.meta.env.VITE_API_URL || `http://${HOST_HALAMAN}:8000`;

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Token CSRF hanya di memori: diterima dari /auth/login, dimuat ulang dari /auth/me setelah halaman dimuat ulang.
let tokenCsrf = null;
let muatCsrfBerjalan = null;
const METODE_AMAN = new Set(['get', 'head', 'options']);

export function aturTokenCsrf(nilai) { tokenCsrf = nilai || null; }

async function pastikanTokenCsrf() {
  if (tokenCsrf) return tokenCsrf;
  muatCsrfBerjalan ??= apiClient.get('/auth/me')
    .then((r) => { aturTokenCsrf(r.data?.csrf_token); return tokenCsrf; })
    .finally(() => { muatCsrfBerjalan = null; });
  return muatCsrfBerjalan;
}

async function loadChatBudget(signal) {
  try {
    return (await apiClient.get('/chat/runtime-config',{timeout:5000,signal})).data;
  } catch(error) {
    if(error.response?.status===404)return DEFAULT_CHAT_BUDGET;
    throw error;
  }
}

// Permintaan yang mengubah data membawa X-CSRF-Token; login dan logout tidak memerlukannya.
apiClient.interceptors.request.use(async (config) => {
  const metode = (config.method || 'get').toLowerCase();
  const tanpaCsrf = /\/auth\/(login|logout)$/.test(config.url || '');
  if (!METODE_AMAN.has(metode) && !tanpaCsrf) {
    const csrf = await pastikanTokenCsrf();
    if (csrf) config.headers['X-CSRF-Token'] = csrf;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const isLoginCall = error.config?.url?.includes('/auth/login');
    if (error.response?.status === 401 && !isLoginCall) akhiriSesiKedaluwarsa();
    return Promise.reject(error);
  }
);

export const api = {
  getMe: async (signal) => {
    const data = (await apiClient.get('/auth/me',{signal})).data;
    if (data?.csrf_token) aturTokenCsrf(data.csrf_token);
    return data;
  },
  // Hapus cookie sesi di server. Gagal jaringan tidak menahan logout lokal.
  logout: async () => {
    try { await apiClient.post('/auth/logout'); } catch { /* sesi lokal tetap dibersihkan */ }
    aturTokenCsrf(null);
  },
  getDbEngines: async (signal) => (await apiClient.get('/admin/db-engines',{signal})).data,
  getChatBranches: async (signal) => (await apiClient.get('/chat/branches',{signal})).data,
  getLayananAi: async (branchCode, signal) => (await apiClient.get('/chat/layanan-ai', { params:{ branch_code:branchCode }, signal })).data,
  getChatUsage: async (branchCode, options={}) => (await apiClient.get('/chat/usage', { params:{ branch_code:branchCode, ...options } })).data,
  listQuestionTemplates: async (params={},signal) => (await apiClient.get('/chat/templates',{params,signal})).data,
  getAdminDashboard: async (params={},signal) => (await apiClient.get('/admin/ai-metrics/dashboard',{params,signal})).data,
  createQuestionTemplate: async (data) => (await apiClient.post('/chat/templates',data)).data,
  updateQuestionTemplate: async (id,data) => (await apiClient.put(`/chat/templates/${id}`,data)).data,
  deleteQuestionTemplate: async (id) => (await apiClient.delete(`/chat/templates/${id}`)).data,
  createTemplateRun: async (id,payload) => (await apiClient.post(`/chat/templates/${id}/runs`,payload)).data,
  previewTemplate: async (id,payload) => (await apiClient.post(`/chat/templates/${id}/preview`,payload)).data,
  listTemplateRuns: async (branchCode) => (await apiClient.get('/chat/template-runs',{params:{branch_code:branchCode}})).data,
  getTemplateRun: async (id) => (await apiClient.get(`/chat/template-runs/${id}`)).data,
  // withChatBudget memanggil run(signal, timeoutMs): dulu argumen pertama didestrukturisasi sebagai objek
  // sehingga axios tidak menerima timeout maupun signal, dan permintaan tidak bisa dibatalkan.
  executeTemplateItem: async (id,index,signal) => withChatBudget(loadChatBudget,
    async (requestSignal,timeoutMs) => (await apiClient.post(`/chat/template-runs/${id}/items/${index}`,null,{timeout:timeoutMs,signal:requestSignal})).data,
    {signal}),
  // ==========================================
  // 1. AUTH
  // ==========================================
  login: async (username, password) => {
    const response = await apiClient.post('/auth/login', { username, password });
    aturTokenCsrf(response.data?.csrf_token);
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

  // ==========================================
  // 2b. ADMIN: EVALUASI (golden set)
  // ==========================================
  getEvalCases: async (branchCode, signal) => {
    const response = await apiClient.get(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases`, { signal });
    return response.data;
  },
  getEvalRuns: async (branchCode, limit = 20, signal) => {
    const response = await apiClient.get(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-runs`, { params: { limit }, signal });
    return response.data;
  },
  // Rincian satu run: ringkasan dan hasil tiap kasus (tanpa SQL yang dihasilkan AI).
  getEvalRun: async (branchCode, runId, signal) => {
    const response = await apiClient.get(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-runs/${runId}`, { signal });
    return response.data;
  },
  createEvalCase: async (branchCode, payload) => {
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases`, payload);
    return response.data;
  },
  // Hanya field yang dikirim yang berubah (semantik PUT di server). Dipakai juga untuk
  // menonaktifkan atau mengaktifkan kasus: { aktif: false }.
  updateEvalCase: async (branchCode, caseId, payload) => {
    const response = await apiClient.put(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases/${caseId}`, payload);
    return response.data;
  },
  // Menghapus kasus secara permanen. Pemanggil wajib meminta konfirmasi lebih dulu.
  deleteEvalCase: async (branchCode, caseId) => {
    const response = await apiClient.delete(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases/${caseId}`);
    return response.data;
  },
  // Menjalankan SQL acuan (setelah verifier) baca-saja dan mengembalikan paling banyak 20 baris
  // pertama, yaitu yang dibandingkan evaluasi. Tidak menyimpan apa pun.
  previewEvalSql: async (branchCode, sql) => {
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-cases/preview`, { sql_harapan: sql });
    return response.data;
  },
  // Satu permintaan menjalankan seluruh kasus aktif lewat AI sungguhan, jadi bisa memakan
  // beberapa menit. Batas waktunya sengaja jauh lebih panjang daripada permintaan biasa.
  runEval: async (branchCode, testerUserId, batas) => {
    const params = { tester_user_id: testerUserId };
    if (batas) params.batas = batas;
    // Server hanya memulai job (202) dan mengembalikan run_id; kemajuan dipantau lewat getEvalRun.
    const response = await apiClient.post(`/admin/tenants/${encodeURIComponent(branchCode)}/eval-run`, null, { params });
    return response.data;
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

  // ==========================================
  // 5. CHAT USER — Agent Vanna
  // ==========================================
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
  askAssistantStream: async ({ branchCode, question, conversationId = null, onEvent, signal }) => {
    const payload = { branch_code: branchCode, question };
    if (conversationId) {
      payload.conversation_id = conversationId;
    }
    return withChatBudget(loadChatBudget,async (requestSignal)=>{
    const csrf = await pastikanTokenCsrf();
    const resp = await fetch(`${API_BASE_URL}/chat/query-stream`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(csrf ? { 'X-CSRF-Token': csrf } : {}),
      },
      body: JSON.stringify(payload),
      signal: requestSignal,
    });
    // fetch tidak melewati interceptor axios: 401 di stream harus mengakhiri sesi dengan cara yang sama.
    if (resp.status === 401) akhiriSesiKedaluwarsa();
    if (!resp.ok || !resp.body) {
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
    const parser = buatParserSse();
    let final = null;
    const prosesEvent = (data) => {
      const ev = JSON.parse(data);
      if (ev.jenis === 'selesai') {
        final = ev.jawaban;
      } else if (ev.jenis === 'galat') {
        throw { response: { status: ev.status || 500, data: { detail: ev.detail, failure:ev.failure, conversation_id:ev.conversation_id, usage:ev.usage } } };
      } else if (onEvent) {
        onEvent(ev);
      }
    };
    try { for (;;) {
      const { done, value } = await reader.read();
      if (done) {
        parser.dorong(decoder.decode()).forEach(prosesEvent);
        parser.akhiri().forEach(prosesEvent);
        break;
      }
      parser.dorong(decoder.decode(value, { stream: true })).forEach(prosesEvent);
    } } finally { await reader.cancel().catch(()=>{}); }
    if (!final) throw new Error('stream berakhir tanpa jawaban akhir');
    return final;
    },{signal});
  },
   getConversationMessages: async (conversationId, beforeId = null) => {
      const response = await apiClient.get(`/chat/conversations/${encodeURIComponent(conversationId)}`, { params: beforeId ? {before_id:beforeId} : {} });
    return response.data;
  },
  deleteConversation: async (conversationId) => {
    const response = await apiClient.delete(`/chat/conversations/${encodeURIComponent(conversationId)}`);
    return response.data;
  },
  clearAllConversations: async (branchCode) => {
    const response = await apiClient.delete('/chat/conversations', {
      params: { branch_code: branchCode },
    });
    return response.data;
  },
  // Server mengambil pertanyaan, SQL, dan baris dari jawaban tersimpan milik pengguna (query_id).
  explainChat: async ({ branchCode, queryId, conversationId, tabId }) => {
    const response = await apiClient.post('/chat/explain', {
      branch_code: branchCode,
      query_id: queryId,
      conversation_id: conversationId ?? null,
      tab_id: tabId != null ? String(tabId) : null,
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
  getGlobalKBItems: async ({ kind, q, limit = 25, offset = 0 } = {}) => {
    const params = { limit, offset };
    if (kind) params.kind = kind;
    if (q) params.q = q;
    const response = await apiClient.get('/admin/global-kb/items', { params });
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
  // Dashboard & kelola pengguna di wilayah admin (perusahaan / cabang).
  buatPenggunaWilayah: async (payload) => (await apiClient.post('/admin/perusahaan/pengguna', payload)).data,
  ubahPenggunaWilayah: async (id, payload) => (await apiClient.put(`/admin/perusahaan/pengguna/${id}`, payload)).data,
  setStatusPenggunaWilayah: async (id, payload) => (await apiClient.put(`/admin/perusahaan/pengguna/${id}/status`, payload)).data,

  // ------------------------------------------
  // 11. ADMIN: katalog data — deskripsi objek, dataset, metrik (migrasi 043)
  // ------------------------------------------
  getKatalogDataset: async (sumberId, signal) => (await apiClient.get(`/admin/katalog/sumber/${sumberId}/dataset`, { signal })).data,
  periksaKatalogDataset: async (sumberId, payload) => (await apiClient.post(`/admin/katalog/sumber/${sumberId}/dataset/periksa`, payload)).data,
  buatKatalogDataset: async (sumberId, payload) => (await apiClient.post(`/admin/katalog/sumber/${sumberId}/dataset`, payload)).data,
  getKatalogDatasetDetail: async (id, signal) => (await apiClient.get(`/admin/katalog/dataset/${id}`, { signal })).data,
  ubahKatalogDataset: async (id, payload) => (await apiClient.put(`/admin/katalog/dataset/${id}`, payload)).data,
  hapusKatalogDataset: async (id) => (await apiClient.delete(`/admin/katalog/dataset/${id}`)).data,
  buatKatalogMetrik: async (datasetId, payload) => (await apiClient.post(`/admin/katalog/dataset/${datasetId}/metrik`, payload)).data,
  getKatalogMetrikDetail: async (id, signal) => (await apiClient.get(`/admin/katalog/metrik/${id}`, { signal })).data,
  ubahKatalogMetrik: async (id, payload) => (await apiClient.put(`/admin/katalog/metrik/${id}`, payload)).data,
  hapusKatalogMetrik: async (id) => (await apiClient.delete(`/admin/katalog/metrik/${id}`)).data,
  sahkanKatalogMetrik: async (id) => (await apiClient.post(`/admin/katalog/metrik/${id}/sahkan`)).data,
  cabutKatalogMetrik: async (id) => (await apiClient.post(`/admin/katalog/metrik/${id}/cabut`)).data,
  getKatalogRiwayat: async (entitas, id, signal) => (await apiClient.get(`/admin/katalog/${entitas}/${id}/riwayat`, { signal })).data,
  getKatalogTabel: async (sumberId, nama, signal) => (await apiClient.get(`/admin/katalog/sumber/${sumberId}/tabel`, { params: { nama }, signal })).data,
  getKatalogDeskripsi: async (sumberId, signal) => (await apiClient.get(`/admin/katalog/sumber/${sumberId}/deskripsi`, { signal })).data,
  simpanKatalogDeskripsi: async (sumberId, payload) => (await apiClient.put(`/admin/katalog/sumber/${sumberId}/deskripsi`, payload)).data,
  hapusKatalogDeskripsi: async (sumberId, payload) => (await apiClient.delete(`/admin/katalog/sumber/${sumberId}/deskripsi`, { data: payload })).data,
  salinKatalog: async (tujuanId, payload) => (await apiClient.post(`/admin/katalog/sumber/${tujuanId}/salin`, payload)).data,
  jalankanProfilData: async (sumberId, tabel) => (await apiClient.post(`/admin/katalog/sumber/${sumberId}/profil`, { tabel })).data,
  getUsulanDefinisi: async (sumberId, signal) => (await apiClient.get(`/admin/katalog/sumber/${sumberId}/usulan`, { signal })).data,
  hitungDampakUsulan: async (sumberId, payload) => (await apiClient.post(`/admin/katalog/sumber/${sumberId}/usulan/dampak`, payload)).data,
  konfirmasiUsulan: async (sumberId, payload) => (await apiClient.post(`/admin/katalog/sumber/${sumberId}/usulan/konfirmasi`, payload)).data,
  getUjiSilang: async (datasetId, signal) => (await apiClient.get(`/admin/katalog/dataset/${datasetId}/uji-silang`, { signal })).data,
  simpanUjiSilang: async (datasetId, payload) => (await apiClient.post(`/admin/katalog/dataset/${datasetId}/uji-silang`, payload)).data,
  hapusUjiSilang: async (datasetId, tahun) => (await apiClient.delete(`/admin/katalog/dataset/${datasetId}/uji-silang/${tahun}`)).data,
  getRelasiDataset: async (sumberId, signal) => (await apiClient.get(`/admin/katalog/sumber/${sumberId}/relasi`, { signal })).data,
  getUsulanRelasi: async (sumberId, signal) => (await apiClient.get(`/admin/katalog/sumber/${sumberId}/relasi/usulan`, { signal })).data,
  buktiRelasi: async (sumberId, payload) => (await apiClient.post(`/admin/katalog/sumber/${sumberId}/relasi/bukti`, payload)).data,
  simpanRelasi: async (sumberId, payload) => (await apiClient.post(`/admin/katalog/sumber/${sumberId}/relasi`, payload)).data,
  ubahStatusRelasi: async (id, status) => (await apiClient.post(`/admin/katalog/relasi/${id}/status`, { status })).data,
  hapusRelasi: async (id) => (await apiClient.delete(`/admin/katalog/relasi/${id}`)).data,
  getKesiapan: async (sumberId, signal) => (await apiClient.get(`/admin/katalog/sumber/${sumberId}/kesiapan`, { signal })).data,
  ubahKesiapanWajib: async (sumberId, branchCode, aktif) => (await apiClient.put(
    `/admin/katalog/sumber/${sumberId}/kesiapan/wajib`, { branch_code: branchCode, aktif },
  )).data,
  terimaSidikTipe: async (datasetId) => (await apiClient.post(`/admin/katalog/dataset/${datasetId}/sidik-tipe/terima`)).data,
};
