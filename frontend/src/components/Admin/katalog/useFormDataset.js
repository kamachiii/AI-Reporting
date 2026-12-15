import { api } from '../../../services/api';

// Pemanggilan backend untuk formulir dataset. Komponen memegang status sibuk dan galat formulir sendiri
// (dialog tetap terbuka saat gagal), jadi kedua fungsi ini melempar galat apa adanya.
export default function useFormDataset(sumberId, awal) {
  return {
    // Memvalidasi definisi tanpa menyimpan; hasilnya berisi `kolom` dan `sql`.
    periksa: (payload) => api.periksaKatalogDataset(sumberId, payload),
    simpan: (payload) => (awal
      ? api.ubahKatalogDataset(awal.id, payload)
      : api.buatKatalogDataset(sumberId, payload)),
  };
}
