import { useEffect, useState } from 'react';
import useEvaluasi from './useEvaluasi';
import { cabangAktif, kodeAwal } from '../../../utils/evaluasiHalaman';

// Daftar cabang yang bisa dievaluasi dan cabang terpilih (kode). paramCabang (dari URL) hanya dibaca sekali
// saat daftar dimuat; perubahan berikutnya datang dari pemilih lewat setKode.
export default function useCabangEvaluasi(paramCabang) {
  const { muatCabang } = useEvaluasi();
  const [cabang, setCabang] = useState([]);
  const [kode, setKode] = useState('');
  const [galatCabang, setGalatCabang] = useState(false);
  const [memuatCabang, setMemuatCabang] = useState(true);

  useEffect(() => {
    const kontrol = new AbortController();
    muatCabang(kontrol.signal)
      .then((hasil) => {
        const aktif = cabangAktif(hasil);
        setCabang(aktif);
        setKode((kini) => kodeAwal(kini, aktif, paramCabang));
        setGalatCabang(false);
      })
      .catch((error) => { if (error?.code !== 'ERR_CANCELED') setGalatCabang(true); })
      .finally(() => { if (!kontrol.signal.aborted) setMemuatCabang(false); });
    return () => kontrol.abort();
  // Parameter cabang hanya dibaca sekali saat memuat daftar; perubahan berikutnya dari pemilih.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { cabang, kode, setKode, galatCabang, memuatCabang };
}
