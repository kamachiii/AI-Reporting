import { useCallback, useEffect, useState } from 'react';
import useEvaluasi from './useEvaluasi';
import useTerakhir from '../../../hooks/useTerakhir';
import { pesanGalatEval, pesanKonfirmasiHapus } from '../../../utils/evaluasi';
import { pesanGantiStatus } from '../../../utils/evaluasiHalaman';

// Pertanyaan uji: modal tambah/ubah (beserta penahan navigasi saat form kotor), ganti status, dan hapus.
// Props: kode, segarkan (muat ulang data), hidup (ref dari useMasihHidup), tanya (dialog konfirmasi),
// onNavigationStateChange (dari induk).
export default function useKasusEvaluasi({ kode, segarkan, hidup, tanya, onNavigationStateChange }) {
  const { ubahKasus, hapusKasus: hapusKasusUji } = useEvaluasi();
  const [modalKasus, setModalKasus] = useState(null); // null | { kasus: obj|null }
  const [kunciKasus, setKunciKasus] = useState(0); // form dipasang ulang tiap dibuka
  // Modal selalu terpasang agar animasi keluarnya jalan; isinya ditahan selama memudar.
  const modalKasusTahan = useTerakhir(modalKasus);
  const [formKotor, setFormKotor] = useState(false);
  const [pesanKasus, setPesanKasus] = useState(null); // { teks, galat }
  const [sibukId, setSibukId] = useState(null);

  // Run tetap berjalan di server walau halaman ditinggal, dan pemantauan dilanjutkan saat kembali,
  // jadi hanya form kasus yang terisi yang menahan navigasi (supaya isiannya tidak hilang).
  useEffect(() => {
    onNavigationStateChange?.(formKotor ? { busy: false, dirty: true } : null);
    return () => onNavigationStateChange?.(null);
  }, [formKotor, onNavigationStateChange]);

  const tutupSemuaModal = useCallback(() => { setModalKasus(null); setFormKotor(false); }, []);

  // Nonaktifkan atau aktifkan kasus: hanya mengirim { aktif }. Kasus nonaktif tidak ikut run
  // berikutnya tetapi tetap tersimpan dan bisa diaktifkan lagi.
  const gantiStatus = async (k) => {
    setSibukId(k.id); setPesanKasus(null);
    try {
      await ubahKasus(kode, k.id, { aktif: !k.aktif });
      if (!hidup.current) return;
      setPesanKasus({ teks: pesanGantiStatus(k), galat: false });
      segarkan();
    } catch (error) {
      if (hidup.current) setPesanKasus({ teks: pesanGalatEval(error, 'Status kasus belum berhasil diubah.'), galat: true });
    } finally {
      if (hidup.current) setSibukId(null);
    }
  };

  // Hapus permanen, selalu setelah konfirmasi.
  const hapusKasus = async (k) => {
    const setuju = await tanya({
      judul: 'Hapus pertanyaan uji?', pesan: pesanKonfirmasiHapus(k, kode), teksYa: 'Hapus', ragam: 'danger',
    });
    if (!setuju) return;
    setSibukId(k.id); setPesanKasus(null);
    try {
      await hapusKasusUji(kode, k.id);
      if (!hidup.current) return;
      setPesanKasus({ teks: `Kasus #${k.id} dihapus.`, galat: false });
      segarkan();
    } catch (error) {
      if (hidup.current) setPesanKasus({ teks: pesanGalatEval(error, 'Kasus belum berhasil dihapus.'), galat: true });
    } finally {
      if (hidup.current) setSibukId(null);
    }
  };

  const mintaTutupKasus = async () => {
    if (formKotor) {
      const buang = await tanya({
        judul: 'Buang isian?', pesan: 'Isian pada form ini belum disimpan dan akan hilang.',
        teksYa: 'Buang', ragam: 'danger',
      });
      if (!buang) return;
    }
    tutupSemuaModal();
  };

  const bukaModalKasus = (kasus) => { setPesanKasus(null); setKunciKasus((n) => n + 1); setModalKasus({ kasus }); };

  const setelahTersimpan = (k, aksi) => {
    segarkan();
    if (aksi === 'diperbarui') {
      tutupSemuaModal();
      setPesanKasus({ teks: `Kasus #${k.id} diperbarui.`, galat: false });
    }
  };

  const bersihkanPesan = () => setPesanKasus(null);

  return {
    modalKasus, modalKasusTahan, kunciKasus, formKotor, setFormKotor, pesanKasus, sibukId,
    gantiStatus, hapusKasus, mintaTutupKasus, bukaModalKasus, setelahTersimpan, bersihkanPesan,
  };
}
