import { useCallback } from 'react';

import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { pesanGalatApi } from '../../../utils/katalogData';

// Riwayat versi satu entitas katalog (dataset atau metrik). `items` null selama belum termuat.
export default function useRiwayatVersi(entitas, id) {
  const muat = useCallback(async (signal) => {
    const data = await api.getKatalogRiwayat(entitas, id, signal);
    return data.items || [];
  }, [entitas, id]);
  const { data, error } = useResource(muat);
  return { items: data, galat: error ? pesanGalatApi(error, 'Riwayat gagal dimuat.') : '' };
}
