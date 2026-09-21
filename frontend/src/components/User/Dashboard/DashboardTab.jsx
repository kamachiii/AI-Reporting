import { useCallback, useEffect, useState } from 'react';
import { api } from '../../../services/api';
import FilterBar from './FilterBar';
import UnitSections from './UnitSections';
import BengkelSections from './BengkelSections';
import { useOpsiCabang } from './useDashboard';
import {
  awalTahunBerjalan, awalTahunBerikutnya, pesanErrorDashboard,
} from './formatka';

export default function DashboardTab({ branchCode }) {
  const [divisi, setDivisi] = useState('semua');
  const [dari, setDari] = useState(awalTahunBerjalan);
  const [sampai, setSampai] = useState(awalTahunBerikutnya);
  const [cabangDipilih, setCabangDipilih] = useState([]);
  const opsiCabang = useOpsiCabang(branchCode);

  const [dataUnit, setDataUnit] = useState(null);
  const [dataBengkel, setDataBengkel] = useState(null);
  const [sibukUnit, setSibukUnit] = useState(false);
  const [sibukBengkel, setSibukBengkel] = useState(false);
  const [galatUnit, setGalatUnit] = useState(null);
  const [galatBengkel, setGalatBengkel] = useState(null);

  const muatUnit = useCallback(async (d, s, c) => {
    if (!branchCode) return;
    setSibukUnit(true);
    setGalatUnit(null);
    try {
      setDataUnit(await api.getDashboardUnit({ branchCode, dari: d, sampai: s, cabang: c }));
    } catch (error) {
      setGalatUnit(pesanErrorDashboard(error));
    } finally {
      setSibukUnit(false);
    }
  }, [branchCode]);

  const muatBengkel = useCallback(async (d, s, c) => {
    if (!branchCode) return;
    setSibukBengkel(true);
    setGalatBengkel(null);
    try {
      setDataBengkel(await api.getDashboardBengkel({ branchCode, dari: d, sampai: s, cabang: c }));
    } catch (error) {
      setGalatBengkel(pesanErrorDashboard(error));
    } finally {
      setSibukBengkel(false);
    }
  }, [branchCode]);

  const muat = useCallback((div = divisi, d = dari, s = sampai, c = cabangDipilih) => {
    if (!branchCode || !d || !s || d >= s) return;
    const tugas = [];
    if (div === 'semua' || div === 'unit') tugas.push(muatUnit(d, s, c));
    if (div === 'semua' || div === 'bengkel') tugas.push(muatBengkel(d, s, c));
    return Promise.all(tugas);
  }, [branchCode, divisi, dari, sampai, cabangDipilih, muatUnit, muatBengkel]);

  useEffect(() => {
    if (!branchCode) return undefined;
    let batal = false;
    Promise.resolve()
      .then(() => {
        if (batal) return null;
        setSibukUnit(true);
        setSibukBengkel(true);
        return Promise.all([
          api.getDashboardUnit({
            branchCode, dari: awalTahunBerjalan(), sampai: awalTahunBerikutnya(), cabang: [],
          }),
          api.getDashboardBengkel({
            branchCode, dari: awalTahunBerjalan(), sampai: awalTahunBerikutnya(), cabang: [],
          }),
        ]);
      })
      .then((hasil) => {
        if (!batal && hasil) {
          setDataUnit(hasil[0]);
          setDataBengkel(hasil[1]);
          setSibukUnit(false);
          setSibukBengkel(false);
        }
      })
      .catch((error) => {
        if (!batal) {
          const pesan = pesanErrorDashboard(error);
          setGalatUnit(pesan);
          setGalatBengkel(pesan);
          setSibukUnit(false);
          setSibukBengkel(false);
        }
      });
    return () => {
      batal = true;
    };
  }, [branchCode]);

  const gantiDivisi = (v) => {
    setDivisi(v);
    if (v === 'unit' && !dataUnit) {
      muatUnit(dari, sampai, cabangDipilih);
    } else if (v === 'bengkel' && !dataBengkel) {
      muatBengkel(dari, sampai, cabangDipilih);
    } else if (v === 'semua') {
      if (!dataUnit) muatUnit(dari, sampai, cabangDipilih);
      if (!dataBengkel) muatBengkel(dari, sampai, cabangDipilih);
    }
  };

  const tampilUnit = divisi === 'semua' || divisi === 'unit';
  const tampilBengkel = divisi === 'semua' || divisi === 'bengkel';
  const sibuk = sibukUnit || sibukBengkel;

  return (
    <div className="space-y-4">
      <FilterBar
        divisi={divisi}
        onDivisi={gantiDivisi}
        dari={dari}
        sampai={sampai}
        onDari={setDari}
        onSampai={setSampai}
        opsiCabang={opsiCabang}
        cabangDipilih={cabangDipilih}
        onCabang={setCabangDipilih}
        onTerapkan={() => muat()}
        memuat={sibuk}
      />

      {(galatUnit && tampilUnit) || (galatBengkel && tampilBengkel) ? (
        <div className="bg-rose-50/80 border border-rose-200 rounded-lg px-4 py-3 text-xs text-rose-900 font-sans">
          {[galatUnit && tampilUnit ? `Unit: ${galatUnit}` : null,
            galatBengkel && tampilBengkel ? `Bengkel: ${galatBengkel}` : null]
            .filter(Boolean).join(' ')}
        </div>
      ) : null}

      {tampilUnit && (
        <section aria-label="Dashboard Unit">
          {divisi === 'semua' && (
            <h2 className="font-serif text-lg text-ink font-medium tracking-tight mb-3 flex items-center gap-2">
              <span className="w-6 h-[2px] bg-primary rounded-full" />
              Penjualan Unit
            </h2>
          )}
          <UnitSections data={dataUnit} memuat={sibukUnit} ulangi={() => muatUnit(dari, sampai, cabangDipilih)} />
        </section>
      )}

      {tampilBengkel && (
        <section aria-label="Dashboard Bengkel">
          {divisi === 'semua' && (
            <h2 className="font-serif text-lg text-ink font-medium tracking-tight mb-3 flex items-center gap-2">
              <span className="w-6 h-[2px] bg-accent-teal rounded-full" />
              Bengkel & Servis
            </h2>
          )}
          <BengkelSections data={dataBengkel} memuat={sibukBengkel} ulangi={() => muatBengkel(dari, sampai, cabangDipilih)} />
        </section>
      )}
    </div>
  );
}
