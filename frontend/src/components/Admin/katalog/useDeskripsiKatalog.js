import { useCallback, useEffect, useState } from 'react';

import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { pesanGalatApi } from '../../../utils/katalogData';

async function bacaItems(promise) {
  const data = await promise;
  return data.items || [];
}

// Panel Deskripsi objek: daftar objek yang sudah dideskripsikan (`terisi`, null selama belum termuat) dan hasil
// pencarian tabel di katalog skema untuk kata kunci yang sudah di-debounce (minimal 2 huruf).
export default function useDeskripsiKatalog(sumberId, cariDebounce) {
  const muat = useCallback((signal) => bacaItems(api.getKatalogDeskripsi(sumberId, signal)), [sumberId]);
  const { data: terisi, error, reload } = useResource(muat);
  const [hasilCari, setHasilCari] = useState(null);

  useEffect(() => {
    if (cariDebounce.length < 2) return undefined;
    const ctrl = new AbortController();
    api.getKategoriKatalog(sumberId, { cari: cariDebounce, limit: 30 }, ctrl.signal)
      .then((data) => setHasilCari({ kunci: cariDebounce, items: data.items || [] }))
      .catch(() => { if (!ctrl.signal.aborted) setHasilCari({ kunci: cariDebounce, items: [], galat: true }); });
    return () => ctrl.abort();
  }, [sumberId, cariDebounce]);

  return {
    terisi, galat: error ? pesanGalatApi(error, 'Daftar deskripsi gagal dimuat.') : '', segarkan: reload, hasilCari,
  };
}
