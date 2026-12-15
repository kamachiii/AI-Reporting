import { useEffect, useState } from 'react';

import { api } from '../../../services/api';
import { pesanGalatApi } from '../../../utils/katalogData';

// Uji silang satu dataset: daftar dataset sumber (untuk pemilih), angka pembanding dataset terpilih, dan aksi
// simpan/hapus. `simpan` mengganti `data` dengan hasil server; `hapus` memuat ulang. Keduanya melempar galat apa
// adanya supaya komponen menampilkannya. `galat` dipakai bersama oleh pemuatan daftar dan pemuatan uji silang.
export default function useUjiSilang(sumberId, datasetId) {
  const [daftar, setDaftar] = useState(null);
  const [data, setData] = useState(null);
  const [galat, setGalat] = useState('');
  const [versi, setVersi] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogDataset(sumberId, ctrl.signal)
      .then((d) => setDaftar(d.items || []))
      .catch((error) => { if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Daftar dataset gagal dimuat.')); });
    return () => ctrl.abort();
  }, [sumberId]);

  useEffect(() => {
    if (!datasetId) return undefined;
    const ctrl = new AbortController();
    api.getUjiSilang(datasetId, ctrl.signal)
      .then((d) => { setData(d); setGalat(''); })
      .catch((error) => { if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Uji silang gagal dimuat.')); });
    return () => ctrl.abort();
  }, [datasetId, versi]);

  const simpan = async (payload) => {
    setData(await api.simpanUjiSilang(datasetId, payload));
  };

  const hapus = async (tahun) => {
    await api.hapusUjiSilang(datasetId, tahun);
    setVersi((v) => v + 1);
  };

  return { daftar, data, setData, galat, segarkan: () => setVersi((v) => v + 1), simpan, hapus };
}
