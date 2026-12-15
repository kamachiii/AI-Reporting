import { useEffect, useState } from 'react';
import { api } from '../../services/api';

/**
 * Laporan pemakaian AI satu cabang untuk periode dan halaman tertentu. Hasil hanya berlaku untuk kunci permintaan
 * yang menghasilkannya, jadi data periode lama tidak tampil sebagai data periode baru. `version` dinaikkan untuk
 * memuat ulang. `error` hanya bermakna saat `loading` false.
 */
export default function usePemakaianAi({ open, branchCode, period, offset, version }) {
  const [state, setState] = useState({ key: null, data: null, error: '' });
  const requestKey = `${branchCode}:${period}:${offset}:${version}`;
  useEffect(() => {
    if (!open) return;
    let active = true;
    api.getChatUsage(branchCode, { period, offset, limit: 30 }).then(data => {
      if (!data?.today || !data?.summary || !data?.history || !Array.isArray(data.daily)) throw new Error('Laporan pemakaian belum lengkap.');
      if (active) setState({ key: requestKey, data, error: '' });
    }).catch(() => { if (active) setState({ key: requestKey, data: null, error: 'Pemakaian belum berhasil dimuat' }); });
    return () => { active = false; };
  }, [open, branchCode, period, offset, requestKey]);
  const loading = state.key !== requestKey;
  return { loading, data: loading ? null : state.data, error: state.error };
}
