import { apiClient, loadChatBudget } from './http';
import { withChatBudget } from '../../utils/chatRequestBudget';

// Templat pertanyaan dan run-nya.
export const apiTemplat = {
  listQuestionTemplates: async (params={},signal) => (await apiClient.get('/chat/templates',{params,signal})).data,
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
};
