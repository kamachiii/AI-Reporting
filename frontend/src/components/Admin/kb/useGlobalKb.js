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

// Daftar item Global KB (sesuai filter jenis, kata kunci, halaman) beserta statistiknya. `muatUlang` memuat ulang
// dengan filter terkini; galatnya ditampilkan sebagai toast. Tulis (buat/ubah/hapus) dikembalikan sebagai fungsi
// yang melempar galat aslinya, supaya pemanggil yang memutuskan pesan dan kapan dialog ditutup.
export default function useGlobalKb({ kindFilter, search, page }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState({ total: 0, text: 0, example: 0 });
  const [loading, setLoading] = useState(true);
  const [statsLoading, setStatsLoading] = useState(false);

  const muatUlang = useCallback(async () => {
    setLoading(true);
    setStatsLoading(true);
    try {
      const [s, itemsData] = await Promise.all([
        api.getGlobalKBStats(),
        api.getGlobalKBItems(paramItems({ kindFilter, search, page })),
      ]);
      setStats(s);
      setItems(itemsData.items || []);
      setTotal(itemsData.total || 0);
    } catch (e) {
      notify.error(e.response?.data?.detail || 'Gagal memuat item Global KB');
    } finally {
      setLoading(false);
      setStatsLoading(false);
    }
  }, [page, kindFilter, search]);

  useEffect(() => {
    let cancelled = false;
    api.getGlobalKBStats().then((s) => {
      if (!cancelled) setStats(s);
    }).catch(() => {});

    api.getGlobalKBItems(paramItems({ kindFilter, search, page })).then((itemsData) => {
      if (!cancelled) {
        setItems(itemsData.items || []);
        setTotal(itemsData.total || 0);
        setLoading(false);
      }
    }).catch((e) => {
      if (!cancelled) {
        notify.error(e.response?.data?.detail || 'Gagal memuat item Global KB');
        setLoading(false);
      }
    });

    return () => { cancelled = true; };
  }, [page, kindFilter, search]);

  return { items, total, stats, loading, statsLoading, muatUlang, buatItem, ubahItem, hapusItem };
}
