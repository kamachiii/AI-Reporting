import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { pesanGalatApi } from '../../../utils/katalogData';

async function muatSumber(signal) {
  const data = await api.getKategoriSumber(signal);
  return Array.isArray(data?.items) ? data.items : [];
}

// Daftar sumber data untuk tab Katalog Data. `sumber` null selama belum termuat; `galat` berupa pesan siap tampil.
export default function useKatalogSumber() {
  const { data, error, reload } = useResource(muatSumber);
  const galat = error ? pesanGalatApi(error, 'Daftar sumber data gagal dimuat.') : '';
  return { sumber: data, galat, muatUlang: reload };
}
