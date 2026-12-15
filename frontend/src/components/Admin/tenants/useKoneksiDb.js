import { useCallback } from 'react';
import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { requireList } from '../../../utils/resourceStore';

// Daftar koneksi database yang bisa dipilih untuk satu cabang: yang aktif, ditambah koneksi yang sedang dipakai.
export default function useKoneksiDb(idSaatIni) {
  const muatKoneksi = useCallback(
    async (signal) => requireList(await api.getDbConnections(signal)).filter((koneksi) => koneksi.is_active || koneksi.id === idSaatIni),
    [idSaatIni],
  );
  const resource = useResource(muatKoneksi);
  return { ...resource, buatDb: (payload) => api.createDbConnection(payload) };
}
