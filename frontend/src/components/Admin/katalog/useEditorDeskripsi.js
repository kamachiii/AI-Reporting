import { useEffect, useState } from 'react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { pesanGalatApi } from '../../../utils/katalogData';

// Editor deskripsi satu tabel: objek (tabel + kolom) dari katalog, draf ketikan, dan simpan. Draf dikosongkan tiap
// kali objek berhasil dimuat. `simpan(berubah, kunciTabel)` menyimpan atau menghapus tiap kunci yang berubah satu
// per satu (kunci kosong = deskripsi tabel), melaporkan galat per kunci, lalu memuat ulang dan memanggil `onBerubah`.
export default function useEditorDeskripsi(sumberId, nama, onBerubah) {
  const [objek, setObjek] = useState(null);
  const [galat, setGalat] = useState('');
  const [draf, setDraf] = useState({});
  const [sibuk, setSibuk] = useState(false);
  const [muatUlang, setMuatUlang] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogTabel(sumberId, nama, ctrl.signal)
      .then((data) => {
        setObjek(data);
        setGalat('');
        setDraf({});
      })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Kolom tabel gagal dimuat.'));
      });
    return () => ctrl.abort();
  }, [sumberId, nama, muatUlang]);

  const simpan = async (berubah, kunciTabel) => {
    setSibuk(true);
    let gagal = 0;
    for (const kunci of berubah) {
      const teks = draf[kunci].trim();
      const sasaran = { tabel: objek.tabel, kolom: kunci === kunciTabel ? null : kunci };
      try {
        if (teks) await api.simpanKatalogDeskripsi(sumberId, { ...sasaran, deskripsi: teks });
        else await api.hapusKatalogDeskripsi(sumberId, sasaran);
      } catch (error) {
        gagal += 1;
        notify.error(`${kunci || objek.tabel}: ${pesanGalatApi(error, 'gagal disimpan.')}`);
      }
    }
    setSibuk(false);
    if (berubah.length - gagal > 0) notify.success(`${berubah.length - gagal} deskripsi disimpan.`);
    setMuatUlang((v) => v + 1);
    onBerubah();
  };

  return { objek, galat, draf, setDraf, sibuk, simpan, segarkan: () => setMuatUlang((v) => v + 1) };
}
