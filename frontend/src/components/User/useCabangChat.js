import { useEffect, useState } from 'react';
import { api } from '../../services/api';

/**
 * Daftar cabang yang boleh dipakai chat, dimuat dari server sekali per pengguna. `cabangServer` tetap null bila
 * gagal (pemanggil memakai kode cabang dari login). `daftarSelesaiUntuk` berisi `userKey` setelah pemuatan selesai,
 * berhasil atau tidak, kecuali dibatalkan.
 */
export default function useCabangChat(userKey) {
  const [cabangServer, setCabangServer] = useState(null);
  const [daftarSelesaiUntuk, setDaftarSelesaiUntuk] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    api.getChatBranches(controller.signal)
      .then(data => { if (Array.isArray(data?.branches)) setCabangServer(data.branches); })
      .catch(() => { /* tetap memakai kode cabang dari login */ })
      .finally(() => { if (!controller.signal.aborted) setDaftarSelesaiUntuk(userKey); });
    return () => controller.abort();
  }, [userKey]);
  return { cabangServer, daftarSelesaiUntuk };
}
