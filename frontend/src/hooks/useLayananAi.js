import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';
import { layananAiBermasalah } from '../utils/layananAi';

const JEDA_CEK_MS = 60000;

// Status layanan AI untuk satu cabang. Gagal memuat status tidak pernah menjadi peringatan.
// `kode` menandai cabang pemilik status, supaya status cabang lama tidak terbawa saat cabang diganti.
export function useLayananAi(branchCode) {
  const [status, setStatus] = useState({ kode: null, bermasalah: false });

  const periksa = useCallback((signal) => {
    if (!branchCode) return Promise.resolve();
    return api.getLayananAi(branchCode, signal)
      .then((data) => { if (!signal?.aborted) setStatus({ kode: branchCode, bermasalah: layananAiBermasalah(data) }); })
      .catch(() => {});
  }, [branchCode]);

  useEffect(() => {
    const controller = new AbortController();
    periksa(controller.signal);
    const timer = window.setInterval(() => { if (!document.hidden) periksa(controller.signal); }, JEDA_CEK_MS);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [periksa]);

  const tandaiBermasalah = useCallback(() => setStatus({ kode: branchCode, bermasalah: true }), [branchCode]);

  return { bermasalah: status.kode === branchCode && status.bermasalah, periksa, tandaiBermasalah };
}
