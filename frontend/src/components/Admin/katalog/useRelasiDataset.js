import { useCallback } from 'react';

import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { pesanGalatApi } from '../../../utils/katalogData';

// Relasi tersimpan dan usulan relasi satu sumber (dimuat bersamaan), plus aksi ubah status dan hapus yang
// melempar galat apa adanya. `daftar` dan `usulan` null selama belum termuat.
export default function useRelasiDataset(sumberId) {
  const muat = useCallback(async (signal) => {
    const [d, u] = await Promise.all([api.getRelasiDataset(sumberId, signal), api.getUsulanRelasi(sumberId, signal)]);
    return { daftar: d.items || [], usulan: u };
  }, [sumberId]);
  const { data, error, reload } = useResource(muat);
  return {
    daftar: data?.daftar ?? null,
    usulan: data?.usulan ?? null,
    galat: error ? pesanGalatApi(error, 'Relasi gagal dimuat.') : '',
    segarkan: reload,
    ubahStatus: (id, baru) => api.ubahStatusRelasi(id, baru),
    hapus: (id) => api.hapusRelasi(id),
  };
}
