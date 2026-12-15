import { useMemo, useState } from 'react';
import { paginate } from '../utils/pagination';
import { cocokCari, ubahUrutan, urutkan } from '../utils/tabel';

/**
 * Saring, urutkan, dan bagi halaman untuk satu tabel admin.
 *
 * - `nilaiCari(item)` mengembalikan daftar teks yang dicari; harus stabil (useCallback/di luar komponen).
 * - `saring(item)` (opsional) saringan tambahan seperti status; ganti `kunciSaring` bila saringannya berubah
 *   agar halaman kembali ke 1.
 * - `akses` memetakan kunci kolom turunan ke pengambil nilainya (lihat `urutkan`).
 * Halaman selalu dijepit ke rentang yang ada, jadi daftar yang menyusut tidak meninggalkan halaman kosong.
 */
export default function useDaftarTabel({
  items, cari = '', nilaiCari, saring, kunciSaring = '',
  urutanAwal, akses, ukuranHalaman,
}) {
  const [urutan, setUrutan] = useState(urutanAwal);
  const [halaman, setHalaman] = useState(1);

  const kunciReset = `${cari}\u0000${kunciSaring}`;
  const [kunciSebelumnya, setKunciSebelumnya] = useState(kunciReset);
  if (kunciSebelumnya !== kunciReset) {
    setKunciSebelumnya(kunciReset);
    setHalaman(1);
  }

  const disaring = useMemo(() => {
    if (!cari && !saring) return items;
    return items.filter((item) => (!saring || saring(item)) && (!nilaiCari || cocokCari(cari, nilaiCari(item))));
  }, [items, cari, nilaiCari, saring]);

  const terurut = useMemo(() => urutkan(disaring, urutan, akses), [disaring, urutan, akses]);
  const hasil = useMemo(() => paginate(terurut, halaman, ukuranHalaman), [terurut, halaman, ukuranHalaman]);

  return {
    urutan,
    ubahUrutan: (kunci) => setUrutan((sekarang) => ubahUrutan(sekarang, kunci)),
    disaring,
    terurut,
    hasil,
    halaman: hasil.page,
    setHalaman,
    paginasi: { page: hasil.page, totalPages: hasil.totalPages, onChange: setHalaman, totalItems: hasil.totalItems, pageSize: ukuranHalaman },
  };
}
