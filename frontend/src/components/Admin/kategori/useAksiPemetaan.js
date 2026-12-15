import { useState } from 'react';

import { notify } from '../../../utils/notification';
import { pesanGalat } from '../../../utils/pesanGalat';
import { formatAngka } from '../../../utils/kategoriIzin';
import {
  badanPetakan, kelompokkanUrungkan, kunciObjek, paramKatalog,
} from '../../../utils/kategoriAkses';

// Aksi tulis pada pemetaan objek: petakan yang dicentang, pilih semua hasil saringan, lepas, dan urungkan.
// Dipindah apa adanya dari KategoriTab. Parameter `daftar` = hasil useDaftarObjek; `layanan` = permintaan dari
// useKategori; `muatSumber` dan `setVersi` menyegarkan data sesudah menulis; `setSibuk` memegang status sibuk tab.
export default function useAksiPemetaan({ daftar, layanan, muatSumber, setVersi, setSibuk, tanya }) {
  const { sumberId, dipilih, setDipilih, undoLepas, setUndoLepas, hanyaBelum, tipe, cariDebounce } = daftar;
  const { ambilKatalog, petakanObjek, lepasPemetaan } = layanan;
  const [memilihSemua, setMemilihSemua] = useState(false);
  const [tujuan, setTujuan] = useState('');

  const petakan = async () => {
    if (!tujuan) return notify.error('Pilih kategori tujuan dulu.');
    const objek = [...dipilih.values()];
    if (!objek.length) return notify.error('Belum ada objek yang dipilih.');
    setSibuk(true);
    try {
      const hasil = await petakanObjek(sumberId, badanPetakan(tujuan, objek));
      notify.success(`${hasil?.masuk ?? objek.length} objek dipetakan.`);
      setDipilih(new Map());
      setVersi((v) => v + 1);
      await muatSumber();
    } catch (error) {
      notify.error(pesanGalat(error, 'Pemetaan gagal disimpan.'));
    } finally {
      setSibuk(false);
    }
  };

  const pilihSemuaFilter = async () => {
    setMemilihSemua(true);
    try {
      const params = paramKatalog({ limit: 1000, offset: 0, hanyaBelum, cari: cariDebounce, tipe });
      const next = new Map(dipilih);
      let halaman = await ambilKatalog(sumberId, params);
      let dimuat = 0;
      for (;;) {
        for (const item of halaman.items || []) next.set(kunciObjek(item), item);
        dimuat += (halaman.items || []).length;
        if (dimuat >= (halaman.total || 0) || !(halaman.items || []).length) break;
        halaman = await ambilKatalog(sumberId, { ...params, offset: dimuat });
      }
      setDipilih(next);
      notify.success(`${formatAngka(next.size)} objek dipilih.`);
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal memilih semua hasil filter.'));
    } finally {
      setMemilihSemua(false);
    }
  };

  const lepas = async (objek) => {
    if (!objek.length) return;
    const ya = await tanya({
      judul: 'Lepas pemetaan',
      pesan: `${objek.length} objek akan dilepas dari kategori ini.`
        + ' Role yang mengandalkan kategori ini bisa kehilangan akses.'
        + ' Pemetaan bisa dikembalikan lewat tombol Urungkan sesudahnya.',
      teksYa: 'Lepas pemetaan',
    });
    if (!ya) return;
    setSibuk(true);
    try {
      const hasil = await lepasPemetaan(sumberId, { objek });
      notify.success(`${hasil?.dilepas ?? 0} pemetaan dilepas.`);
      setUndoLepas(objek);
      setDipilih(new Map());
      setVersi((v) => v + 1);
      await muatSumber();
    } catch (error) {
      notify.error(pesanGalat(error, 'Pemetaan gagal dilepas.'));
    } finally {
      setSibuk(false);
    }
  };

  const urungkanLepas = async () => {
    if (!undoLepas?.length) return;
    setSibuk(true);
    try {
      for (const [kategoriId, objek] of kelompokkanUrungkan(undoLepas)) {
        await petakanObjek(sumberId, { kategori_id: Number(kategoriId), objek, ganti: false });
      }
      notify.success('Pemetaan dikembalikan.');
      setUndoLepas(null);
      setVersi((v) => v + 1);
      await muatSumber();
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal mengembalikan pemetaan.'));
    } finally {
      setSibuk(false);
    }
  };

  return { memilihSemua, tujuan, setTujuan, petakan, pilihSemuaFilter, lepas, urungkanLepas };
}
