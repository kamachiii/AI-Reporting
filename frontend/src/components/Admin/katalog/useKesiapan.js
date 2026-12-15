import { useCallback, useState } from 'react';

import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { notify } from '../../../utils/notification';
import { pesanGalatApi } from '../../../utils/katalogData';

// Kesiapan per domain satu sumber, plus dua aksi tulis: terima sidik tipe kolom dataset dan saklar kesiapan wajib
// per tenant. `sibuk` memuat id dataset atau kode cabang yang sedang diproses (null = tidak ada).
export default function useKesiapan(sumberId) {
  const muat = useCallback((signal) => api.getKesiapan(sumberId, signal), [sumberId]);
  const { data, error, reload } = useResource(muat);
  const [sibuk, setSibuk] = useState(null);

  const terima = async (ds) => {
    setSibuk(ds.id);
    try {
      await api.terimaSidikTipe(ds.id);
      notify.success(`Tipe kolom ${ds.kode} diterima sebagai acuan baru.`);
      reload();
    } catch (galat) {
      notify.error(pesanGalatApi(galat, 'Tipe kolom gagal diterima.'));
    } finally { setSibuk(null); }
  };

  const wajib = async (t, aktif) => {
    setSibuk(t.branch_code);
    try {
      await api.ubahKesiapanWajib(sumberId, t.branch_code, aktif);
      notify.success(`Kesiapan wajib ${aktif ? 'diaktifkan' : 'dimatikan'} untuk ${t.branch_code}.`);
      reload();
    } catch (galat) {
      notify.error(pesanGalatApi(galat, 'Saklar kesiapan gagal diubah.'));
    } finally { setSibuk(null); }
  };

  return {
    data, galat: error ? pesanGalatApi(error, 'Kesiapan gagal dimuat.') : '',
    segarkan: reload, sibuk, terima, wajib,
  };
}
