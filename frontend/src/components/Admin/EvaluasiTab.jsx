import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import ResourceError from './common/ResourceError';
import useKonfirmasi from '../../hooks/useKonfirmasi';
import { pengujiRun } from '../../utils/evaluasi';
import { hitunganTab, tabDariParam, tabTujuan } from '../../utils/evaluasiHalaman';
import BilahEvaluasi from './evaluasi/BilahEvaluasi';
import DaftarKasus from './evaluasi/DaftarKasus';
import KpiRingkasan from './evaluasi/KpiRingkasan';
import ModalDetailRun from './evaluasi/ModalDetailRun';
import ModalJalankan from './evaluasi/ModalJalankan';
import ModalKasus from './evaluasi/ModalKasus';
import PanelRingkasan from './evaluasi/PanelRingkasan';
import StatusRunEvaluasi from './evaluasi/StatusRunEvaluasi';
import TabEvaluasi from './evaluasi/TabEvaluasi';
import TabelRun from './evaluasi/TabelRun';
import useCabangEvaluasi from './evaluasi/useCabangEvaluasi';
import useDataEvaluasi, { BATAS_AWAL, BATAS_MAKS } from './evaluasi/useDataEvaluasi';
import useKasusEvaluasi from './evaluasi/useKasusEvaluasi';
import useMasihHidup from './evaluasi/useMasihHidup';
import useRunEvaluasi from './evaluasi/useRunEvaluasi';
import { KerangkaEvaluasi, KerangkaPanelEvaluasi } from './common/KerangkaAdmin';

export default function EvaluasiTab({ onNavigationStateChange }) {
  const { tanya, dialog } = useKonfirmasi();
  const [params, setParams] = useSearchParams();
  const tab = tabDariParam(params.get('tab'));
  const ubahParam = (kunci, nilai) => {
    setParams((sebelum) => {
      const baru = new URLSearchParams(sebelum);
      baru.set(kunci, nilai);
      return baru;
    }, { replace: true });
  };

  const hidup = useMasihHidup();
  const { cabang, kode, setKode, galatCabang, memuatCabang } = useCabangEvaluasi(params.get('cabang'));
  const {
    milik, runs, kasus, galatData, memuat, ringkasan, ringkasKasus, jumlahAktif, daftarPenguji,
    batasRun, setBatasRun, segarkan,
  } = useDataEvaluasi(kode);
  const kelolaKasus = useKasusEvaluasi({ kode, segarkan, hidup, tanya, onNavigationStateChange });
  const run = useRunEvaluasi({ kode, runs, ringkasan, segarkan, hidup });
  const { modalKasusTahan, formKotor } = kelolaKasus;
  const { berjalan, dipantau, memulai, runDibuka, setRunDibuka, setModalJalankan } = run;

  const pilihCabang = (nilai) => {
    setKode(nilai); setBatasRun(BATAS_AWAL); kelolaKasus.bersihkanPesan(); run.resetRun();
    ubahParam('cabang', nilai);
  };

  // Tab aktif digulirkan ke dalam pandangan (daftar tab dapat digeser di layar sempit).
  useEffect(() => {
    document.getElementById(`tab-eval-${tab}`)?.scrollIntoView?.({ inline: 'nearest', block: 'nearest' });
  }, [tab]);

  const geserTab = (indeks, arah) => {
    const tujuan = tabTujuan(indeks, arah);
    ubahParam('tab', tujuan.id);
    document.getElementById(`tab-eval-${tujuan.id}`)?.focus();
  };

  if (memuatCabang) return <KerangkaEvaluasi />;
  if (galatCabang) {
    return <ResourceError title="Daftar cabang belum berhasil dimuat" onRetry={() => window.location.reload()} />;
  }
  if (!cabang.length) return <p className="text-sm text-muted">Belum ada cabang aktif dengan database tenant.</p>;

  const bisaJalan = !berjalan && !memuat && jumlahAktif > 0;
  const bisaMuatLagi = milik && milik.batasRun === batasRun && runs.length >= batasRun && batasRun < BATAS_MAKS;

  return (
    <div className="space-y-6">
      <BilahEvaluasi
        kode={kode} cabang={cabang} memulai={memulai} formKotor={formKotor} berjalan={berjalan} bisaJalan={bisaJalan}
        onPilihCabang={pilihCabang} onJalankan={() => setModalJalankan(true)}
      />

      <StatusRunEvaluasi berjalan={berjalan} dipantau={dipantau} kemajuanRun={run.kemajuanRun} detik={run.detik} galatRun={run.galatRun} />

      {galatData && <ResourceError title="Data evaluasi belum berhasil dimuat" description={galatData} onRetry={segarkan} />}

      <KpiRingkasan ringkasan={ringkasan} kasus={ringkasKasus} memuat={memuat} />

      <div>
        <TabEvaluasi tab={tab} hitungan={hitunganTab(runs, ringkasKasus)} onPilih={(id) => ubahParam('tab', id)} onGeser={geserTab} />

        <div id="panel-eval" role="tabpanel" aria-labelledby={`tab-eval-${tab}`} className="pt-5">
          {memuat && !galatData ? (
            <KerangkaPanelEvaluasi tab={tab} />
          ) : tab === 'ringkasan' ? (
            <PanelRingkasan
              runs={runs} ringkasan={ringkasan} detailTerpercaya={run.detailTerpercaya}
              memuatDetail={run.idTerpercaya !== null && run.detailTerpercaya === null}
              onBuka={setRunDibuka} onJalankan={() => setModalJalankan(true)} bisaJalan={bisaJalan}
            />
          ) : tab === 'riwayat' ? (
            <TabelRun
              runs={runs} bisaMuatLagi={Boolean(bisaMuatLagi)} memuatLagi={Boolean(milik) && milik.batasRun !== batasRun}
              onMuatLagi={() => setBatasRun((b) => Math.min(BATAS_MAKS, b + BATAS_AWAL))} onBuka={setRunDibuka}
            />
          ) : (
            <DaftarKasus
              kasus={kasus} hasilPerKasus={run.peta} waktuRunSah={ringkasan.terakhirDipercaya?.created_at}
              sibukId={kelolaKasus.sibukId} terkunci={berjalan} pesan={kelolaKasus.pesanKasus}
              onTambah={() => kelolaKasus.bukaModalKasus(null)}
              onUbah={(k) => kelolaKasus.bukaModalKasus(k)}
              onGantiStatus={kelolaKasus.gantiStatus} onHapus={kelolaKasus.hapusKasus}
            />
          )}
        </div>
      </div>

      <ModalJalankan
        open={run.modalJalankan} kode={kode} daftarPenguji={daftarPenguji} penggunaMuat={milik?.pengguna !== null}
        pengujiAnjuran={ringkasan.terakhir ? pengujiRun(ringkasan.terakhir) : undefined} jumlahAktif={jumlahAktif}
        onClose={() => setModalJalankan(false)} onJalankan={run.jalankan}
      />
      <ModalDetailRun open={runDibuka !== null} kode={kode} runId={runDibuka} kasus={milik ? kasus : null} onClose={() => setRunDibuka(null)} />
      <ModalKasus
        key={kelolaKasus.kunciKasus} open={kelolaKasus.modalKasus !== null} kode={kode} kasus={modalKasusTahan?.kasus ?? null}
        onMintaTutup={kelolaKasus.mintaTutupKasus} onKotorBerubah={kelolaKasus.setFormKotor}
        onTersimpan={kelolaKasus.setelahTersimpan}
      />
      {dialog}
    </div>
  );
}
