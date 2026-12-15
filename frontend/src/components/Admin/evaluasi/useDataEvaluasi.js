import { useCallback, useEffect, useMemo, useState } from 'react';
import useEvaluasi from './useEvaluasi';
import { kasusAktif, pengujiTersedia, pesanGalatEval, ringkasanKasus, ringkasanRuns } from '../../../utils/evaluasi';

export const BATAS_AWAL = 20;
export const BATAS_MAKS = 50;
const KOSONG = [];

// Run dan pertanyaan uji satu cabang beserta ringkasannya. `segarkan()` memuat ulang. Data disimpan bersama
// kode cabang pemiliknya: bila kode berganti, data lama otomatis dianggap belum ada (tanpa reset state di
// dalam effect). `milik` = data untuk kode ini atau null.
export default function useDataEvaluasi(kode) {
  const { muatData } = useEvaluasi();
  const [data, setData] = useState(null);
  const [batasRun, setBatasRun] = useState(BATAS_AWAL);
  const [muatUlang, setMuatUlang] = useState(0);
  const segarkan = useCallback(() => setMuatUlang((n) => n + 1), []);

  useEffect(() => {
    if (!kode) return undefined;
    const kontrol = new AbortController();
    muatData(kode, batasRun, kontrol.signal).then(([daftarRun, daftarKasus, daftarPengguna]) => {
      setData({
        kode, batasRun,
        runs: Array.isArray(daftarRun) ? daftarRun : [],
        kasus: Array.isArray(daftarKasus) ? daftarKasus : [],
        pengguna: Array.isArray(daftarPengguna) ? daftarPengguna : null,
        galat: '',
      });
    }).catch((error) => {
      if (error?.code !== 'ERR_CANCELED') {
        setData({ kode, batasRun, runs: null, kasus: null, pengguna: null,
          galat: pesanGalatEval(error, 'Data evaluasi belum berhasil dimuat.') });
      }
    });
    return () => kontrol.abort();
  }, [kode, batasRun, muatUlang, muatData]);

  const milik = data && data.kode === kode ? data : null;
  const runs = milik?.runs || KOSONG;
  const kasus = milik?.kasus || KOSONG;
  const galatData = milik?.galat || '';
  const memuat = !milik;
  const ringkasan = useMemo(() => ringkasanRuns(runs), [runs]);
  const ringkasKasus = useMemo(() => ringkasanKasus(kasus), [kasus]);
  const jumlahAktif = kasusAktif(kasus);
  const daftarPenguji = useMemo(() => pengujiTersedia(milik?.pengguna, kode), [milik, kode]);

  return {
    milik, runs, kasus, galatData, memuat, ringkasan, ringkasKasus, jumlahAktif, daftarPenguji,
    batasRun, setBatasRun, segarkan,
  };
}
