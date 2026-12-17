import { useCallback, useState } from 'react';
import { notify } from '../utils/notification';
import { pesanGalat } from '../utils/pesanGalat';

// Pembantu aksi tulis (simpan, hapus, ubah status): memegang status `sedang`, menampilkan toast sukses/galat, dan
// mengembalikan { ok, data } atau { ok: false, galat } supaya komponen tidak mengulang try/catch/finally yang sama.
// `sukses` dan `gagal` boleh string atau fungsi (hasil / galat) => string. Pesan galat bawaan memakai `detail` dari
// backend bila ada. Tanpa `sukses`/`gagal`, toast itu tidak ditampilkan (komponen yang menanganinya sendiri).
export default function useAksi() {
  const [sedang, setSedang] = useState(false);
  const jalankan = useCallback(async (aksi, { sukses, gagal } = {}) => {
    setSedang(true);
    try {
      const data = await aksi();
      if (sukses) notify.success(typeof sukses === 'function' ? sukses(data) : sukses);
      return { ok: true, data };
    } catch (galat) {
      const pesan = typeof gagal === 'function' ? gagal(galat) : pesanGalat(galat, gagal);
      if (pesan) notify.error(pesan);
      return { ok: false, galat };
    } finally {
      setSedang(false);
    }
  }, []);
  return { sedang, jalankan };
}
