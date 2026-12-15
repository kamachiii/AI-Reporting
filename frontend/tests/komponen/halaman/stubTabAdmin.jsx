// Pengganti isi tab untuk tes AdminLayout. Yang diuji di sana adalah rangka halaman (menu, rute, akses, penjaga
// perubahan belum disimpan), bukan isi tiap tab; isi tab punya tes sendiri. Bukan berkas tes (tanpa `.spec`).
import { useEffect, useState } from 'react';

// Tab yang menerima `onNavigationStateChange` (Knowledge Base, Evaluasi, Role Perusahaan) dapat dibuat "kotor" atau
// "sibuk" lewat tombol, persis seperti tab aslinya melapor ke penjaga navigasi, dan membersihkan laporannya saat unmount.
function IsiTab({ label, jenis, onNavigationStateChange }) {
  const [kotor, setKotor] = useState(false);
  const [sibuk, setSibuk] = useState(false);
  useEffect(() => {
    if (!onNavigationStateChange) return undefined;
    onNavigationStateChange(kotor || sibuk ? { dirty: kotor, busy: sibuk } : null);
    return () => onNavigationStateChange(null);
  }, [kotor, sibuk, onNavigationStateChange]);
  return (
    <section aria-label={`Isi ${label}`}>
      <p>{`Isi tab ${label}`}</p>
      {jenis !== undefined && <p>{`Jenis log: ${jenis || 'aktivitas'}`}</p>}
      {onNavigationStateChange && (
        <>
          <button type="button" onClick={() => setKotor(true)}>Ubah isian</button>
          <button type="button" onClick={() => setSibuk((v) => !v)}>Ganti sibuk</button>
          <p>{kotor ? 'Ada perubahan' : 'Bersih'}</p>
        </>
      )}
    </section>
  );
}

export function stubTab(label) {
  return { default: (props) => <IsiTab label={label} {...props} /> };
}
