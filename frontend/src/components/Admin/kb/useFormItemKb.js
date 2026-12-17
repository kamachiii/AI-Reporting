import { useState } from 'react';
import { notify } from '../../../utils/notification';
import useTerakhir from '../../../hooks/useTerakhir';
import { nilaiFormKosong, nilaiFormDariItem, galatFormKb, payloadItemKb } from '../../../utils/globalKb';
import { pesanGalat } from '../../../utils/pesanGalat';

// State dan aksi form tambah/ubah item Global KB serta dialog hapusnya. Tulis ke backend dilakukan fungsi
// `buatItem`/`ubahItem`/`hapusItem` dari useGlobalKb (melempar galat aslinya); `muatUlang` memuat ulang daftar
// sesudah tulis berhasil. Hook ini yang memutuskan toast sukses/galat dan kapan form atau dialog ditutup.
export default function useFormItemKb({ buatItem, ubahItem, hapusItem, muatUlang }) {
  const [showItemForm, setShowItemForm] = useState(false);
  const [editingItem, setEditingItem] = useState(null);
  const [formSaving, setFormSaving] = useState(false);
  const [formValues, setFormValues] = useState(nilaiFormKosong);

  const [deletingId, setDeletingId] = useState(null);
  // Judul dialog hapus menahan id terakhir selama panel memudar.
  const idHapus = useTerakhir(deletingId);

  const ubahIsian = (nama, nilai) => setFormValues((v) => ({ ...v, [nama]: nilai }));

  const bukaTambah = () => {
    setEditingItem(null);
    setFormValues(nilaiFormKosong());
    setShowItemForm(true);
  };

  const bukaUbah = (item) => {
    setEditingItem(item);
    setFormValues(nilaiFormDariItem(item));
    setShowItemForm(true);
  };

  // Hanya menyembunyikan form: editingItem dibiarkan supaya judul tidak berkedip saat panel memudar.
  const tutupForm = () => setShowItemForm(false);

  const simpan = async (e) => {
    e.preventDefault();
    const galat = galatFormKb(formValues);
    if (galat) {
      notify.error(galat);
      return;
    }

    setFormSaving(true);
    try {
      const payload = payloadItemKb(formValues);

      if (editingItem) {
        await ubahItem(editingItem.id, payload);
        notify.success(`Item #${editingItem.id} berhasil diperbarui`);
      } else {
        await buatItem(payload);
        notify.success('Item Global KB baru berhasil dibuat');
      }

      setShowItemForm(false);
      setEditingItem(null);
      await muatUlang();
    } catch (err) {
      notify.error(pesanGalat(err, 'Gagal menyimpan item Global KB'));
    } finally {
      setFormSaving(false);
    }
  };

  const mintaHapus = (id) => setDeletingId(id);
  const batalHapus = () => setDeletingId(null);

  const hapus = async (id) => {
    try {
      await hapusItem(id);
      notify.success(`Item #${id} berhasil dihapus`);
      setDeletingId(null);
      await muatUlang();
    } catch (e) {
      notify.error(pesanGalat(e, 'Gagal menghapus item'));
    }
  };

  return {
    showItemForm, editingItem, formSaving, formValues, ubahIsian, bukaTambah, bukaUbah, tutupForm, simpan,
    deletingId, idHapus, mintaHapus, batalHapus, hapus,
  };
}
