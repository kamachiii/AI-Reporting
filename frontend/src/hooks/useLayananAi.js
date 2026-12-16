import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';
import { layananAiBermasalah, layananAiPulih } from '../utils/layananAi';

const JEDA_CEK_MS = 60000;

// Status layanan AI untuk satu cabang. Gagal memuat status tidak pernah menjadi peringatan.
// `kode` menandai cabang pemilik status, supaya status cabang lama tidak terbawa saat cabang diganti.
// Tanda dari `tandaiBermasalah` (kegagalan penyedia nyata pada permintaan pengguna) hanya dihapus oleh pemeriksaan
// yang dimulai SESUDAH penandaan dan menyatakan `bermasalah: false`: balasan pemeriksaan yang lebih lama, atau
// balasan tanpa pernyataan itu, tidak menghapusnya. Balasan yang menyatakan masalah selalu menyalakan peringatan.
export function useLayananAi(branchCode) {
  const [status, setStatus] = useState({ kode: null, bermasalah: false });
  const urutan = useRef(0); // nomor pemeriksaan terakhir dimulai; penandaan juga mengambil satu nomor
  const nomorTanda = useRef(0);

  const periksa = useCallback((signal) => {
    if (!branchCode) return Promise.resolve();
    const nomor = ++urutan.current;
    return api.getLayananAi(branchCode, signal)
      .then((data) => {
        if (signal?.aborted) return;
        if (layananAiBermasalah(data)) setStatus({ kode: branchCode, bermasalah: true });
        else if (layananAiPulih(data) && nomor > nomorTanda.current) setStatus({ kode: branchCode, bermasalah: false });
      })
      .catch(() => {});
  }, [branchCode]);

  useEffect(() => {
    const controller = new AbortController();
    periksa(controller.signal);
    const timer = window.setInterval(() => { if (!document.hidden) periksa(controller.signal); }, JEDA_CEK_MS);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [periksa]);

  const tandaiBermasalah = useCallback(() => {
    nomorTanda.current = ++urutan.current;
    setStatus({ kode: branchCode, bermasalah: true });
  }, [branchCode]);

  return { bermasalah: status.kode === branchCode && status.bermasalah, periksa, tandaiBermasalah };
}
