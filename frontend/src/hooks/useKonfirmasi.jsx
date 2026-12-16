import { useCallback, useRef, useState } from 'react';

import ConfirmationDialog from '../components/Admin/common/ConfirmationDialog';

// Konfirmasi berbentuk Promise, supaya pemanggilnya membaca seperti
// `window.confirm` tanpa kehilangan modal:
//
//   const { tanya, dialog } = useKonfirmasi();
//   if (!(await tanya({ judul: 'Hapus kategori', pesan: '...' }))) return;
//   ...
//   return <>{dialog}</>;
//
// `window.confirm` memblokir seluruh halaman dan tidak bisa ditata; dialog ini
// bagian dari UI, bisa difokuskan, dan memakai bahasa yang sama dengan modal
// lain di panel.
export default function useKonfirmasi() {
  const [minta, setMinta] = useState(null);
  const jawab = useRef(null);

  const tanya = useCallback((opsi) => new Promise((resolve) => {
    // Pertanyaan baru saat yang lama masih terbuka membatalkan yang lama: Promise-nya selesai (false), tidak menggantung.
    jawab.current?.(false);
    jawab.current = resolve;
    setMinta({
      judul: 'Konfirmasi',
      pesan: '',
      teksYa: 'Lanjutkan',
      ragam: 'danger',
      ...opsi,
    });
  }), []);

  const tutup = useCallback((hasil) => {
    setMinta(null);
    const selesai = jawab.current;
    jawab.current = null;
    if (selesai) selesai(hasil);
  }, []);

  const dialog = (
    <ConfirmationDialog
      isOpen={Boolean(minta)}
      onClose={() => tutup(false)}
      onConfirm={() => tutup(true)}
      title={minta?.judul || 'Konfirmasi'}
      message={minta?.pesan || ''}
      confirmText={minta?.teksYa || 'Lanjutkan'}
      confirmVariant={minta?.ragam || 'danger'}
    />
  );

  return { tanya, dialog };
}
