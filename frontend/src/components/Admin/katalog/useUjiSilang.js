import { useEffect, useState } from 'react';

import { api } from '../../../services/api';
import { pesanGalatApi } from '../../../utils/katalogData';

// Uji silang satu dataset: daftar dataset sumber (untuk pemilih), angka pembanding dataset terpilih, dan aksi
// simpan/hapus. `simpan` mengganti `data` dengan hasil server; `hapus` memuat ulang. Keduanya melempar galat apa
// adanya supaya komponen menampilkannya. Galat pemuatan dipisah per sumbernya (`galatDaftar` dan `galat` untuk uji
// silang) beserta `segarkanDaftar` dan `segarkan`, supaya galat yang satu tidak menimpa atau menghapus yang lain.
// Galat uji silang milik dataset yang dimuat saat itu; berganti dataset tidak membawanya.
export default function useUjiSilang(sumberId, datasetId) {
  const [daftar, setDaftar] = useState(null);
  const [data, setData] = useState(null);
  const [galatDaftar, setGalatDaftar] = useState('');
  const [galatUji, setGalatUji] = useState(null);
  const [versiDaftar, setVersiDaftar] = useState(0);
  const [versi, setVersi] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogDataset(sumberId, ctrl.signal)
      .then((d) => { setDaftar(d.items || []); setGalatDaftar(''); })
      .catch((error) => { if (!ctrl.signal.aborted) setGalatDaftar(pesanGalatApi(error, 'Daftar dataset gagal dimuat.')); });
    return () => ctrl.abort();
  }, [sumberId, versiDaftar]);

  useEffect(() => {
    if (!datasetId) return undefined;
    const ctrl = new AbortController();
    api.getUjiSilang(datasetId, ctrl.signal)
      .then((d) => { setData(d); setGalatUji(null); })
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalatUji({ datasetId, pesan: pesanGalatApi(error, 'Uji silang gagal dimuat.') });
      });
    return () => ctrl.abort();
  }, [datasetId, versi]);

  const simpan = async (payload) => {
    setData(await api.simpanUjiSilang(datasetId, payload));
  };

  const hapus = async (tahun) => {
    await api.hapusUjiSilang(datasetId, tahun);
    setVersi((v) => v + 1);
  };

  return {
    daftar, data, setData,
    galatDaftar,
    galat: galatUji && galatUji.datasetId === datasetId ? galatUji.pesan : '',
    segarkanDaftar: () => setVersiDaftar((v) => v + 1),
    segarkan: () => setVersi((v) => v + 1),
    simpan, hapus,
  };
}
