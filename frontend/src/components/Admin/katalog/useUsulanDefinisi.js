import { useEffect, useState } from 'react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { pesanGalatApi } from '../../../utils/katalogData';

// Usulan definisi per domain satu sumber. `versi` naik tiap muat ulang (dipakai komponen sebagai kunci editor
// supaya editor dimulai ulang). `jalankanProfil` memprofil tabel kandidat per 10 tabel lalu memuat ulang.
export default function useUsulanDefinisi(sumberId) {
  const [items, setItems] = useState(null);
  const [galat, setGalat] = useState('');
  const [versi, setVersi] = useState(0);
  const [profil, setProfil] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getUsulanDefinisi(sumberId, ctrl.signal)
      .then((data) => { setItems(data.items || []); setGalat(''); })
      .catch((error) => { if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Usulan gagal dimuat.')); });
    return () => ctrl.abort();
  }, [sumberId, versi]);

  const perluProfil = [...new Set((items || []).flatMap((u) => u.perlu_profil || []))];

  const jalankanProfil = async () => {
    setProfil(true);
    try {
      for (let i = 0; i < perluProfil.length; i += 10) {
        await api.jalankanProfilData(sumberId, perluProfil.slice(i, i + 10));
      }
      notify.success(`${perluProfil.length} tabel diprofil.`);
      setVersi((v) => v + 1);
    } catch (error) {
      notify.error(pesanGalatApi(error, 'Profil data gagal dijalankan.'));
    } finally { setProfil(false); }
  };

  return { items, galat, versi, segarkan: () => setVersi((v) => v + 1), perluProfil, profil, jalankanProfil };
}
