import { useCallback } from 'react';
import { api } from '../../../services/api';

// Pemanggilan backend KB satu cabang. Fungsi berubah hanya bila `branchCode` berubah; galat dilempar apa adanya
// supaya editor menampilkannya sendiri.
export default function useTenantKb(branchCode) {
  const muat = useCallback((signal) => api.getTenantKnowledgeBase(branchCode, signal), [branchCode]);
  const validasi = useCallback((kb) => api.validateTenantKnowledgeBase(branchCode, kb), [branchCode]);
  const simpan = useCallback((kb) => api.saveTenantKnowledgeBase(branchCode, kb), [branchCode]);
  return { muat, validasi, simpan };
}
