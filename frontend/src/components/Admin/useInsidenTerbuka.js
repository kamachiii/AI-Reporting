import { useEffect, useState } from 'react';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';

// Menanyakan ringkasan insiden galat tiap 15 detik selama tab terlihat. Mengembalikan jumlah insiden terbuka
// (null bila belum diketahui) dan memberi tahu bila ada aktivitas insiden baru.
export default function useInsidenTerbuka() {
  const [jumlahTerbuka, setJumlahTerbuka] = useState(null);
  useEffect(() => {
    let disposed = false;
    let timer;
    let previousActivity = null;
    let controller;
    const poll = async () => {
      if (document.visibilityState === 'visible') {
        controller = new AbortController();
        try {
          const summary = await api.getErrorIncidentSummary(controller.signal);
          if (!disposed) {
            setJumlahTerbuka(Number.isFinite(summary?.open_count) ? summary.open_count : null);
            const latest = summary?.latest_activity;
            const marker = latest ? `${latest.id}:${latest.occurrence_count}:${latest.last_seen_at}` : '';
            if (previousActivity !== null && marker && marker !== previousActivity) {
              notify.info('Ada kegagalan baru tercatat. Periksa tab Error & Alert.');
            }
            previousActivity = marker;
          }
        } catch {
          // The tab itself exposes a readable retry state if the error API is unavailable.
        }
      }
      if (!disposed) timer = window.setTimeout(poll, 15000);
    };
    poll();
    return () => {
      disposed = true;
      window.clearTimeout(timer);
      controller?.abort();
    };
  }, []);
  return jumlahTerbuka;
}
