import { useEffect, useState } from 'react';
import { api } from '../../../services/api';
import { dashboardDataScopeKey, dashboardParams } from '../../../utils/adminDashboard';

// Memuat data dashboard admin untuk satu cakupan. `data` kosong selama cakupan data berubah (supaya angka lama
// tidak tampil untuk cakupan baru); `dataTerakhir` tetap berisi hasil terakhir untuk opsi filter.
export default function useDataDashboard(scope) {
  const [version, setVersion] = useState(0);
  const [state, setState] = useState({ key: null, scopeKey: null, data: null, error: '' });
  const key = JSON.stringify([scope, version]);
  const scopeKey = dashboardDataScopeKey(scope);
  useEffect(() => {
    let active = true;
    const abort = new AbortController();
    const params = dashboardParams(scope);
    params.set('offset', String(scope.offset));
    api.getAdminDashboard(params, abort.signal).then((data) => {
      if (!data?.activity || !data?.usage?.summary || !Array.isArray(data.timeline)) throw new Error('Invalid dashboard');
      if (active) setState({ key, scopeKey, data, error: '' });
    }).catch(() => { if (active) setState({ key, scopeKey, data: null, error: 'Dashboard belum berhasil dimuat' }); });
    return () => { active = false; abort.abort(); };
  }, [scope, key, scopeKey]);
  const loading = state.key !== key;
  return {
    loading,
    data: loading && state.scopeKey !== scopeKey ? null : state.data,
    dataTerakhir: state.data,
    error: state.error,
    muatUlang: () => setVersion((value) => value + 1),
  };
}
