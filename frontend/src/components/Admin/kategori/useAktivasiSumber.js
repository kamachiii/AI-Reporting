import { useState } from 'react';

import { notify } from '../../../utils/notification';
import { pesanGalat } from '../../../utils/pesanGalat';
import { csvPratinjau } from '../../../utils/kategoriAkses';

// Pratinjau dan aktivasi aturan kategori untuk satu sumber: buka pratinjau dampak, ganti cabang pratinjau,
// ubah mode (kategori/lama), unduh CSV, dan kembali ke izin lama. Dipindah apa adanya dari KategoriTab.
// `layanan` = permintaan dari useKategori; `muatSumber` dan `setVersi` menyegarkan data; `setSibuk` memegang status sibuk.
export default function useAktivasiSumber({ layanan, muatSumber, setVersi, setSibuk, tanya }) {
  const { ambilPratinjauAktivasi, setModeSumber } = layanan;
  const [pratinjau, setPratinjau] = useState(null);
  const [cabangPratinjau, setCabangPratinjau] = useState('');
  const [sumberAktivasi, setSumberAktivasi] = useState(null);
  const [setujuAktivasi, setSetujuAktivasi] = useState(false);
  const [bukaSemuaPratinjau, setBukaSemuaPratinjau] = useState(false);

  const mintaAktivasi = async (item, cabang = '') => {
    setSibuk(true);
    setSumberAktivasi(item);
    setBukaSemuaPratinjau(false);
    try {
      setSetujuAktivasi(false);
      setCabangPratinjau(cabang);
      setPratinjau(await ambilPratinjauAktivasi(item.id, cabang));
    } catch (error) {
      notify.error(pesanGalat(error, 'Pratinjau aktivasi gagal dimuat.'));
      setSumberAktivasi(null);
    } finally {
      setSibuk(false);
    }
  };

  const gantiCabangPratinjau = async (kode) => {
    if (!sumberAktivasi) return;
    setSibuk(true);
    try {
      setCabangPratinjau(kode);
      setPratinjau(await ambilPratinjauAktivasi(sumberAktivasi.id, kode));
    } catch (error) {
      notify.error(pesanGalat(error, 'Pratinjau cabang gagal dimuat.'));
    } finally {
      setSibuk(false);
    }
  };

  const ubahMode = async (item, mode) => {
    setSibuk(true);
    try {
      await setModeSumber(item.id, mode);
      notify.success(mode === 'kategori' ? 'Sumber kini memakai izin kategori.' : 'Sumber kembali memakai izin lama.');
      setPratinjau(null);
      setSumberAktivasi(null);
      await muatSumber();
      setVersi((v) => v + 1);
    } catch (error) {
      notify.error(pesanGalat(error, 'Mode sumber gagal diubah.'));
    } finally {
      setSibuk(false);
    }
  };

  const unduhPratinjau = () => {
    const blob = new Blob([csvPratinjau(pratinjau, cabangPratinjau)], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const tautan = document.createElement('a');
    tautan.href = url;
    tautan.download = `dampak-aktivasi-${sumberAktivasi?.name || 'sumber'}.csv`;
    tautan.click();
    URL.revokeObjectURL(url);
  };

  const tutupPratinjau = () => {
    setPratinjau(null);
    setSumberAktivasi(null);
    setSetujuAktivasi(false);
    setCabangPratinjau('');
  };

  const kembalikanKeLama = async (item) => {
    const ya = await tanya({
      judul: 'Kembalikan ke izin lama',
      pesan: `Sumber "${item.name}" berhenti memakai izin kategori dan kembali memakai izin role lama.`
        + ' Objek yang belum dipetakan tidak lagi ditutup. Mode bisa diaktifkan lagi kapan saja.',
      teksYa: 'Kembalikan ke lama',
    });
    if (ya) await ubahMode(item, 'lama');
  };

  return {
    pratinjau, setPratinjau, cabangPratinjau, setCabangPratinjau, sumberAktivasi, setSumberAktivasi,
    setujuAktivasi, setSetujuAktivasi, bukaSemuaPratinjau, setBukaSemuaPratinjau,
    mintaAktivasi, gantiCabangPratinjau, ubahMode, unduhPratinjau, tutupPratinjau, kembalikanKeLama,
  };
}
