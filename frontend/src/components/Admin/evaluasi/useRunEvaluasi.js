import { useEffect, useMemo, useState } from 'react';
import useEvaluasi from './useEvaluasi';
import { hasilPerKasus, pesanAkhirRun, pesanGalatEval, runBerjalan } from '../../../utils/evaluasi';
import { detikBerjalan, tentukanPantau } from '../../../utils/evaluasiHalaman';

const JEDA_PANTAU_MS = 3000;

// Menjalankan run dan memantaunya. Run dijalankan server sebagai job latar (review 3.7). Halaman hanya
// memulai lalu memantau: pantau = { kode, id, mulai, bukaSaatSelesai }, kemajuan = baris run terakhir dari server.
// Props: kode, runs, ringkasan (dari useDataEvaluasi), segarkan, hidup (ref dari useMasihHidup).
export default function useRunEvaluasi({ kode, runs, ringkasan, segarkan, hidup }) {
  const { muatRun, jalankanRun } = useEvaluasi();
  const [modalJalankan, setModalJalankan] = useState(false);
  const [memulai, setMemulai] = useState(false);
  const [pantau, setPantau] = useState(null);
  const [kemajuan, setKemajuan] = useState(null);
  const [sekarang, setSekarang] = useState(0);
  const [galatRun, setGalatRun] = useState('');
  const [runDibuka, setRunDibuka] = useState(null);
  // Run yang sudah terlihat berakhir; daftar run yang belum dimuat ulang tidak memicu pantau ulang.
  const [berakhir, setBerakhir] = useState(() => new Set());
  const [detailRun, setDetailRun] = useState(null); // { kode, id, detail } run sah terakhir

  // Run yang masih berjalan (dimulai dari tab lain atau sebelum halaman dimuat ulang) ikut dipantau.
  const runAktif = runs.find((r) => runBerjalan(r) && !berakhir.has(r.id)) || null;
  const dipantau = tentukanPantau({ pantau, kode, runAktif, sekarang });
  const berjalan = memulai || dipantau !== null;
  const kemajuanRun = kemajuan && dipantau && kemajuan.id === dipantau.id ? kemajuan : runAktif;

  useEffect(() => {
    if (!berjalan) return undefined;
    const timer = setInterval(() => setSekarang(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [berjalan]);
  const detik = detikBerjalan(dipantau, sekarang);

  // Pantau run berjalan sampai statusnya berubah. Galat jaringan sesaat tidak menghentikan pemantauan.
  const idPantau = dipantau?.id ?? null;
  const kodePantau = dipantau?.kode ?? null;
  const bukaPantau = Boolean(dipantau?.bukaSaatSelesai);
  useEffect(() => {
    if (idPantau === null) return undefined;
    const kodeRun = kodePantau;
    const id = idPantau;
    const kontrol = new AbortController();
    let timer = null;
    const periksa = async () => {
      try {
        const run = await muatRun(kodeRun, id, kontrol.signal);
        if (kontrol.signal.aborted) return;
        setKemajuan(run);
        if (runBerjalan(run)) {
          timer = setTimeout(periksa, JEDA_PANTAU_MS);
          return;
        }
        setBerakhir((lama) => new Set(lama).add(id));
        setPantau(null); setKemajuan(null);
        setGalatRun(pesanAkhirRun(run));
        if (bukaPantau) setRunDibuka(run.id);
        segarkan();
      } catch (error) {
        if (kontrol.signal.aborted || error?.code === 'ERR_CANCELED') return;
        if (error?.response?.status === 404) {
          setBerakhir((lama) => new Set(lama).add(id));
          setPantau(null); setKemajuan(null);
          return;
        }
        timer = setTimeout(periksa, JEDA_PANTAU_MS * 2);
      }
    };
    periksa();
    return () => { kontrol.abort(); clearTimeout(timer); };
  }, [idPantau, kodePantau, bukaPantau, muatRun, segarkan]);

  // Rincian run sah terakhir: bahan Ringkasan (kasus gagal) dan kolom hasil di daftar kasus.
  const idTerpercaya = ringkasan.terakhirDipercaya?.id ?? null;
  useEffect(() => {
    if (!kode || idTerpercaya === null) return undefined;
    const kontrol = new AbortController();
    muatRun(kode, idTerpercaya, kontrol.signal)
      .then((d) => setDetailRun({ kode, id: idTerpercaya, detail: d.detail }))
      .catch(() => {});
    return () => kontrol.abort();
  }, [kode, idTerpercaya, muatRun]);
  const detailTerpercaya = detailRun && detailRun.kode === kode && detailRun.id === idTerpercaya ? detailRun.detail : null;
  const peta = useMemo(() => (detailTerpercaya ? hasilPerKasus(detailTerpercaya) : null), [detailTerpercaya]);

  const jalankan = async ({ testerId, batas }) => {
    const kodeRun = kode;
    setModalJalankan(false); setMemulai(true); setGalatRun('');
    try {
      const hasil = await jalankanRun(kodeRun, testerId, batas);
      if (hidup.current) setPantau({ kode: kodeRun, id: hasil.run_id, mulai: Date.now(), bukaSaatSelesai: true });
    } catch (error) {
      if (!hidup.current) return;
      setGalatRun(pesanGalatEval(error));
      // 409: run lain di cabang ini masih berjalan; pantau run itu.
      const idLain = error?.response?.status === 409 ? error.response.data?.detail?.run_id : null;
      if (idLain) setPantau({ kode: kodeRun, id: idLain, mulai: Date.now(), bukaSaatSelesai: false });
    } finally {
      if (hidup.current) { setMemulai(false); segarkan(); }
    }
  };

  // Ganti cabang: pantauan dan pesan run cabang lama dibuang.
  const resetRun = () => { setGalatRun(''); setPantau(null); setKemajuan(null); };

  return {
    modalJalankan, setModalJalankan, memulai, dipantau, berjalan, kemajuanRun, detik, galatRun,
    runDibuka, setRunDibuka, idTerpercaya, detailTerpercaya, peta, jalankan, resetRun,
  };
}
