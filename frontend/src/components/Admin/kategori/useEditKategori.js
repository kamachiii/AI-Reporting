import { useEffect, useMemo, useState } from 'react';

import { notify } from '../../../utils/notification';
import { pesanGalat } from '../../../utils/pesanGalat';
import { ratakanPohon, saringPohon } from '../../../utils/kategoriIzin';
import { badanKategoriBaru } from '../../../utils/kategoriAkses';

// Pohon kategori di tab Kategori Akses: pencarian pohon, tambah, ubah nama, dan hapus kategori.
// Dipindah apa adanya dari KategoriTab. `layanan` = permintaan dari useKategori; `muatKategori`/`muatSumber`
// menyegarkan data sesudah menulis; `setSibuk` memegang status sibuk tab.
export default function useEditKategori({ pohon, layanan, muatKategori, muatSumber, setSibuk, tanya }) {
  const { buatKategori, ubahKategori, hapusKategoriDiServer } = layanan;
  const [cariPohon, setCariPohon] = useState('');
  const [baru, setBaru] = useState({ nama: '', kode: '', parent: '' });
  const [tambahTerbuka, setTambahTerbuka] = useState(false);
  const [ubah, setUbah] = useState(null);

  const datar = useMemo(() => ratakanPohon(pohon), [pohon]);
  const pohonTampil = useMemo(() => saringPohon(pohon, cariPohon), [pohon, cariPohon]);

  const tambahKategori = async (event) => {
    event.preventDefault();
    if (!baru.nama.trim()) return;
    setSibuk(true);
    try {
      await buatKategori(badanKategoriBaru(baru));
      setBaru({ nama: '', kode: '', parent: '' });
      setTambahTerbuka(false);
      await muatKategori();
      notify.success('Kategori ditambahkan.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal ditambahkan.'));
    } finally {
      setSibuk(false);
    }
  };

  const simpanUbah = async () => {
    if (!ubah?.nama?.trim()) return;
    setSibuk(true);
    try {
      await ubahKategori(ubah.id, { nama: ubah.nama.trim() });
      setUbah(null);
      await muatKategori();
      notify.success('Nama kategori diperbarui.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal diubah.'));
    } finally {
      setSibuk(false);
    }
  };

  const hapusKategori = async (node) => {
    const ya = await tanya({
      judul: 'Hapus kategori',
      pesan: `"${node.nama}" hanya bisa dihapus bila tidak punya sub-kategori,`
        + ' pemetaan objek, atau pemberian role. Tindakan ini permanen.',
      teksYa: 'Hapus kategori',
    });
    if (!ya) return;
    setSibuk(true);
    try {
      await hapusKategoriDiServer(node.id);
      await Promise.all([muatKategori(), muatSumber()]);
      notify.success('Kategori dihapus.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal dihapus.'));
    } finally {
      setSibuk(false);
    }
  };

  const tambahSub = (node) => {
    setBaru({ nama: '', kode: '', parent: String(node.id) });
    setTambahTerbuka(true);
  };

  const bukaTambah = () => {
    setBaru({ nama: '', kode: '', parent: '' });
    setTambahTerbuka(true);
  };

  const tutupTambah = () => {
    setTambahTerbuka(false);
    setBaru({ nama: '', kode: '', parent: '' });
  };

  useEffect(() => {
    if (!ubah) return undefined;
    const onKey = (event) => { if (event.key === 'Escape') setUbah(null); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [ubah]);

  return {
    cariPohon, setCariPohon, datar, pohonTampil, baru, setBaru, tambahTerbuka, ubah, setUbah,
    tambahKategori, simpanUbah, hapusKategori, tambahSub, bukaTambah, tutupTambah,
  };
}
