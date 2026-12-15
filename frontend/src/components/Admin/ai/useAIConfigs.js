import { useCallback } from 'react';
import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { requireList } from '../../../utils/resourceStore';

const EMPTY = [];

async function muatKonfigurasi(signal) {
  return requireList(await api.getAIConfigs(signal));
}

const AKSI = {
  ujiKonfigurasi: (id) => api.testAIConfig(id),
  buatKonfigurasi: (payload) => api.createAIConfig(payload),
  ubahKonfigurasi: (id, payload) => api.updateAIConfig(id, payload),
  hapusKonfigurasi: (id) => api.deleteAIConfig(id),
};

// Daftar konfigurasi AI (`data` null sampai dimuat, `configs` selalu berupa daftar) dan status koneksi
// tiap konfigurasi (`health`, diuji massal setiap daftar berubah), beserta aksi tulisnya.
export default function useAIConfigs() {
  const resource = useResource(muatKonfigurasi);
  const configs = resource.data || EMPTY;
  const muatStatus = useCallback(async (signal) => (configs.length ? api.testAllAIConfigs(signal) : {}), [configs]);
  const health = useResource(muatStatus);
  return { ...resource, configs, health, ...AKSI };
}
