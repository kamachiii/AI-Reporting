import { useCallback } from 'react';
import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { requireList } from '../../../utils/resourceStore';

async function muatRegistry(signal) {
  const [connections, tenants, branches] = await Promise.all([
    api.getDbConnections(signal), api.getTenants(signal), api.getBranches(signal),
  ]);
  return { connections: requireList(connections), tenants: requireList(tenants), branches: requireList(branches) };
}

// Aksi tulis dan uji pada registry database serta pemetaan cabang-database.
const AKSI = {
  ujiDb: (id) => api.testDbConnection(id),
  buatDb: (payload) => api.createDbConnection(payload),
  ubahDb: (id, payload) => api.updateDbConnection(id, payload),
  ubahStatusDb: (id, aktif) => api.setDbConnectionStatus(id, aktif),
  hapusDb: (id) => api.deleteDbConnection(id),
  segarkanSkema: (kodeCabang) => api.refreshTenantSchema(kodeCabang),
  ubahDbTenant: (kodeCabang, idKoneksi) => api.updateTenantDb(kodeCabang, idKoneksi),
  buatTenant: (payload) => api.createTenant(payload),
  ubahStatusTenant: (kodeCabang, aktif) => api.setTenantStatus(kodeCabang, aktif),
  ubahZonaWaktu: (kodeCabang, zona) => api.setTenantZonaWaktu(kodeCabang, zona),
  hapusTenant: (kodeCabang) => api.deleteTenant(kodeCabang),
};

// Data halaman "Database & Tenant": registry (koneksi, tenant, cabang) dan status koneksi nyata tiap database
// (`health`, dimuat ulang saat daftar koneksi berubah dari kosong ke berisi atau sebaliknya).
export default function useRegistryTenant() {
  const registry = useResource(muatRegistry);
  const adaKoneksi = (registry.data?.connections?.length || 0) > 0;
  const muatStatus = useCallback(async (signal) => (adaKoneksi ? api.testAllDbConnections(signal) : {}), [adaKoneksi]);
  const health = useResource(muatStatus);
  return { ...registry, health, ...AKSI };
}
