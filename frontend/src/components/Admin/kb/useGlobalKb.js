import { useCallback, useEffect, useState } from 'react';
import { notify } from '../../../utils/notification';
import { api } from '../../../services/api';

export const PAGE_SIZE = 15;

const paramItems = ({ kindFilter, search, page }) => ({
  kind: kindFilter || undefined,
  q: search || undefined,
  limit: PAGE_SIZE,
  offset: (page - 1) * PAGE_SIZE,
});

const buatItem = (payload) => api.createGlobalKBItem(payload);
const ubahItem = (id, payload) => api.updateGlobalKBItem(id, payload);
const hapusItem = (id) => api.deleteGlobalKBItem(id);

const pesanGalat = (e, cadangan) => e.response?.data?.detail || cadangan;

// Daftar item Global KB (sesuai filter jenis, kata kunci, halaman) beserta statistiknya. `muatUlang` memuat ulang
// dengan filter terkini; galat daftar ditampilkan sebagai toast. Statistik dimuat terpisah dari daftar: galatnya
// ada di `galatStats` (teks, kosong bila baik) dan tidak menahan daftar. Tulis (buat/ubah/hapus) dikembalikan sebagai
// fungsi yang melempar galat aslinya, supaya pemanggil yang memutuskan pesan dan kapan dialog ditutup.
export default function useGlobalKb({ kindFilter, search, page }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState({ total: 0, text: 0, example: 0 });
  const [galatStats, setGalatStats] = useState('');
  const [loading, setLoading] = useState(true);
  const [statsLoading, setStatsLoading] = useState(false);

  // Tidak pernah menolak: galat statistik menjadi pesan di `galatStats`.
  const muatStats = useCallback((dibatalkan = () => false) => api.getGlobalKBStats().then((s) => {
    if (dibatalkan()) return;
    setStats(s);
    setGalatStats('');
  }).catch((e) => {
    if (!dibatalkan()) setGalatStats(pesanGalat(e, 'Statistik Global KB gagal dimuat'));
  }), []);

  const muatUlang = useCallback(async () => {
    setLoading(true);
    setStatsLoading(true);
    muatStats().then(() => setStatsLoading(false));
    try {
      const itemsData = await api.getGlobalKBItems(paramItems({ kindFilter, search, page }));
      setItems(itemsData.items || []);
      setTotal(itemsData.total || 0);
    } catch (e) {
      notify.error(pesanGalat(e, 'Gagal memuat item Global KB'));
    } finally {
      setLoading(false);
    }
  }, [page, kindFilter, search, muatStats]);

  useEffect(() => {
    let cancelled = false;
    muatStats(() => cancelled);

    api.getGlobalKBItems(paramItems({ kindFilter, search, page })).then((itemsData) => {
      if (!cancelled) {
        setItems(itemsData.items || []);
        setTotal(itemsData.total || 0);
        setLoading(false);
      }
    }).catch((e) => {
      if (!cancelled) {
        notify.error(pesanGalat(e, 'Gagal memuat item Global KB'));
        setLoading(false);
      }
    });

    return () => { cancelled = true; };
  }, [page, kindFilter, search, muatStats]);

  return { items, total, stats, galatStats, loading, statsLoading, muatUlang, buatItem, ubahItem, hapusItem };
}
