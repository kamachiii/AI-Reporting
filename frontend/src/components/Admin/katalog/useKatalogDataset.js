import { useCallback, useEffect, useState } from 'react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { pesanGalatApi } from '../../../utils/katalogData';

// Dataset satu sumber untuk panel Dataset & metrik: daftar, pilihan, detail dataset terpilih, dan aksi tulis
// (hapus dataset; sahkan, cabut, hapus metrik). Tiap aksi menampilkan toast sukses/galat sendiri, memuat ulang bila
// berhasil, dan mengembalikan hasilnya (null bila gagal). `segarkan` memuat ulang daftar dan detail.
export default function useKatalogDataset(sumberId) {
  const [daftar, setDaftar] = useState(null);
  const [galatDaftar, setGalatDaftar] = useState('');
  const [pilihId, setPilihId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [galatDetailRaw, setGalatDetail] = useState(null); // { id, pesan }
  const [versi, setVersi] = useState(0);
  const [sibuk, setSibuk] = useState(false);

  const segarkan = useCallback(() => setVersi((v) => v + 1), []);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogDataset(sumberId, ctrl.signal)
      .then((data) => {
        const items = data.items || [];
        setDaftar(items);
        setGalatDaftar('');
        // Panel kanan tidak dibiarkan kosong: tanpa pilihan yang masih ada, pilih dataset pertama.
        setPilihId((lama) => (items.some((d) => d.id === lama) ? lama : (items[0]?.id ?? null)));
      })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalatDaftar(pesanGalatApi(error, 'Daftar dataset gagal dimuat.'));
      });
    return () => ctrl.abort();
  }, [sumberId, versi]);

  useEffect(() => {
    if (!pilihId) return undefined;
    const ctrl = new AbortController();
    api.getKatalogDatasetDetail(pilihId, ctrl.signal)
      .then((data) => { setDetail(data); setGalatDetail(null); })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalatDetail({ id: pilihId, pesan: pesanGalatApi(error, 'Detail dataset gagal dimuat.') });
      });
    return () => ctrl.abort();
  }, [pilihId, versi]);

  const jalankan = async (aksi, pesanSukses, bawaanGalat) => {
    setSibuk(true);
    try {
      const hasil = await aksi();
      if (pesanSukses) notify.success(typeof pesanSukses === 'function' ? pesanSukses(hasil) : pesanSukses);
      segarkan();
      return hasil;
    } catch (error) {
      notify.error(pesanGalatApi(error, bawaanGalat));
      return null;
    } finally {
      setSibuk(false);
    }
  };

  const hapusDataset = async (dataset) => {
    const hasil = await jalankan(() => api.hapusKatalogDataset(dataset.id), `Dataset ${dataset.kode} dihapus.`,
      'Dataset gagal dihapus.');
    if (hasil) { setPilihId(null); setDetail(null); }
    return hasil;
  };

  const sahkanMetrik = (m) => jalankan(() => api.sahkanKatalogMetrik(m.id), `Metrik ${m.kode} disahkan.`,
    'Metrik gagal disahkan.');
  const cabutMetrik = (m) => jalankan(() => api.cabutKatalogMetrik(m.id), `Pengesahan ${m.kode} dicabut.`,
    'Pengesahan gagal dicabut.');
  const hapusMetrik = (m) => jalankan(() => api.hapusKatalogMetrik(m.id), `Metrik ${m.kode} dihapus.`,
    'Metrik gagal dihapus.');

  const detailAktif = detail && detail.id === pilihId ? detail : null;
  const galatDetail = galatDetailRaw?.id === pilihId ? galatDetailRaw.pesan : '';

  return {
    daftar, galatDaftar, pilihId, setPilihId, detailAktif, galatDetail, sibuk, segarkan,
    hapusDataset, sahkanMetrik, cabutMetrik, hapusMetrik,
  };
}
