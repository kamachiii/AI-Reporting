import { apiClient, API_BASE_URL, pastikanTokenCsrf, loadChatBudget } from './http';
import { withChatBudget } from '../../utils/chatRequestBudget';
import { buildExportPayload } from '../../utils/exportPayload';
import { buatParserSse } from '../../utils/sseParser';
import { akhiriSesiKedaluwarsa } from '../../utils/sesi';

// Chat pengguna (Agent Vanna): tanya, aliran SSE, percakapan, ekspor.
export const apiChat = {
  getChatBranches: async (signal) => (await apiClient.get('/chat/branches',{signal})).data,
  getLayananAi: async (branchCode, signal) => (await apiClient.get('/chat/layanan-ai', { params:{ branch_code:branchCode }, signal })).data,
  getChatUsage: async (branchCode, options={}) => (await apiClient.get('/chat/usage', { params:{ branch_code:branchCode, ...options } })).data,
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
};
