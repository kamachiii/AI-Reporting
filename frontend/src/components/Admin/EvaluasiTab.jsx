import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Database, Loader2, Play } from 'lucide-react';
import ResourceError from './common/ResourceError';
import PemilihData from './common/PemilihData';
import useKonfirmasi from '../../hooks/useKonfirmasi';
import {
  hasilPerKasus, kasusAktif, labelDurasi, pengujiRun, pengujiTersedia, pesanGalatEval, pesanKonfirmasiHapus,
  pesanAkhirRun, ringkasanKasus, ringkasanRuns, runBerjalan, teksKemajuan,
} from '../../utils/evaluasi';
import DaftarKasus from './evaluasi/DaftarKasus';
import KpiRingkasan from './evaluasi/KpiRingkasan';
import ModalDetailRun from './evaluasi/ModalDetailRun';
import ModalJalankan from './evaluasi/ModalJalankan';
import ModalKasus from './evaluasi/ModalKasus';
import PanelRingkasan from './evaluasi/PanelRingkasan';
import TabelRun from './evaluasi/TabelRun';
import { FOKUS, TOMBOL_UTAMA } from './evaluasi/umum';
import useEvaluasi from './evaluasi/useEvaluasi';
import useTerakhir from '../../hooks/useTerakhir';
import { kelasPemilihHalaman } from '../ui/gaya';
import Kartu from '../ui/Kartu';
import { namaEngine } from '../../utils/teksAdmin';
import { KerangkaEvaluasi, KerangkaPanelEvaluasi } from './common/KerangkaAdmin';

const BATAS_AWAL = 20;
const BATAS_MAKS = 50;
const TAB = [
  { id: 'ringkasan', label: 'Ringkasan' },
  { id: 'riwayat', label: 'Riwayat run' },
  { id: 'kasus', label: 'Pertanyaan uji' },
];
const KOSONG = [];

const JEDA_PANTAU_MS = 3000;

export default function EvaluasiTab({ onNavigationStateChange }) {
  const { tanya, dialog } = useKonfirmasi();
  const { muatCabang, muatData, muatRun, jalankanRun, ubahKasus, hapusKasus: hapusKasusUji } = useEvaluasi();
  const [params, setParams] = useSearchParams();
  const tab = TAB.some((t) => t.id === params.get('tab')) ? params.get('tab') : 'ringkasan';
  const ubahParam = useCallback((kunci, nilai) => {
    setParams((sebelum) => {
      const baru = new URLSearchParams(sebelum);
      baru.set(kunci, nilai);
      return baru;
    }, { replace: true });
  }, [setParams]);

  const [cabang, setCabang] = useState([]);
  const [kode, setKode] = useState('');
  const [galatCabang, setGalatCabang] = useState(false);
  const [memuatCabang, setMemuatCabang] = useState(true);

  // Data disimpan bersama kode cabang pemiliknya. Bila kode berganti, data lama otomatis
  // dianggap belum ada (tanpa reset state di dalam effect).
  const [data, setData] = useState(null);
  const [batasRun, setBatasRun] = useState(BATAS_AWAL);
  const [muatUlang, setMuatUlang] = useState(0);
  const [detailRun, setDetailRun] = useState(null); // { kode, id, detail } run sah terakhir

  const [modalJalankan, setModalJalankan] = useState(false);
  // Run dijalankan server sebagai job latar (review 3.7). Halaman hanya memulai lalu memantau:
  // pantau = { kode, id, mulai, bukaSaatSelesai }, kemajuan = baris run terakhir dari server.
  const [memulai, setMemulai] = useState(false);
  const [pantau, setPantau] = useState(null);
  const [kemajuan, setKemajuan] = useState(null);
  const [sekarang, setSekarang] = useState(0);
  const [galatRun, setGalatRun] = useState('');
  const [runDibuka, setRunDibuka] = useState(null);

  const [modalKasus, setModalKasus] = useState(null); // null | { kasus: obj|null }
  const [kunciKasus, setKunciKasus] = useState(0); // form dipasang ulang tiap dibuka
  // Modal selalu terpasang agar animasi keluarnya jalan; isinya ditahan selama memudar.
  const modalKasusTahan = useTerakhir(modalKasus);
  const [formKotor, setFormKotor] = useState(false);
  const [pesanKasus, setPesanKasus] = useState(null); // { teks, galat }
  const [sibukId, setSibukId] = useState(null);
  const hidup = useRef(true);
  // Run yang sudah terlihat berakhir; daftar run yang belum dimuat ulang tidak memicu pantau ulang.
  const [berakhir, setBerakhir] = useState(() => new Set());

  useEffect(() => {
    hidup.current = true;
    return () => { hidup.current = false; };
  }, []);


  const paramCabang = params.get('cabang');
  useEffect(() => {
    const kontrol = new AbortController();
    muatCabang(kontrol.signal)
      .then((hasil) => {
        const aktif = (Array.isArray(hasil) ? hasil : []).filter((t) => t.is_active !== false && t.branch_active !== false);
        setCabang(aktif);
        setKode((kini) => kini || (aktif.some((t) => t.branch_code === paramCabang) ? paramCabang : aktif[0]?.branch_code || ''));
        setGalatCabang(false);
      })
      .catch((error) => { if (error?.code !== 'ERR_CANCELED') setGalatCabang(true); })
      .finally(() => { if (!kontrol.signal.aborted) setMemuatCabang(false); });
    return () => kontrol.abort();
  // Parameter cabang hanya dibaca sekali saat memuat daftar; perubahan berikutnya dari pemilih.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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

  // Run yang masih berjalan (dimulai dari tab lain atau sebelum halaman dimuat ulang) ikut dipantau.
  const runAktif = runs.find((r) => runBerjalan(r) && !berakhir.has(r.id)) || null;
  const mulaiAktif = runAktif ? Date.parse(runAktif.created_at) : NaN;
  let dipantau = null;
  if (pantau && pantau.kode === kode) dipantau = pantau;
  else if (runAktif) dipantau = { kode, id: runAktif.id, mulai: Number.isFinite(mulaiAktif) ? mulaiAktif : sekarang, bukaSaatSelesai: false };
  const berjalan = memulai || dipantau !== null;
  const kemajuanRun = kemajuan && dipantau && kemajuan.id === dipantau.id ? kemajuan : runAktif;


  // Run tetap berjalan di server walau halaman ditinggal, dan pemantauan dilanjutkan saat kembali,
  // jadi hanya form kasus yang terisi yang menahan navigasi (supaya isiannya tidak hilang).
  useEffect(() => {
    onNavigationStateChange?.(formKotor ? { busy: false, dirty: true } : null);
    return () => onNavigationStateChange?.(null);
  }, [formKotor, onNavigationStateChange]);

  useEffect(() => {
    if (!berjalan) return undefined;
    const timer = setInterval(() => setSekarang(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [berjalan]);
  const detik = dipantau ? Math.max(0, Math.floor((sekarang - dipantau.mulai) / 1000)) : 0;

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
        setMuatUlang((n) => n + 1);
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
  }, [idPantau, kodePantau, bukaPantau, muatRun]);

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

  const tutupSemuaModal = useCallback(() => { setModalKasus(null); setFormKotor(false); }, []);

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
      if (hidup.current) { setMemulai(false); setMuatUlang((n) => n + 1); }
    }
  };

  // Nonaktifkan atau aktifkan kasus: hanya mengirim { aktif }. Kasus nonaktif tidak ikut run
  // berikutnya tetapi tetap tersimpan dan bisa diaktifkan lagi.
  const gantiStatus = async (k) => {
    setSibukId(k.id); setPesanKasus(null);
    try {
      await ubahKasus(kode, k.id, { aktif: !k.aktif });
      if (!hidup.current) return;
      setPesanKasus({
        teks: k.aktif
          ? `Kasus #${k.id} dinonaktifkan. Run berikutnya tidak memuatnya.`
          : `Kasus #${k.id} diaktifkan. Run berikutnya ikut memuatnya.`,
        galat: false,
      });
      setMuatUlang((n) => n + 1);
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
      setMuatUlang((n) => n + 1);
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

  const pilihCabang = (nilai) => {
    setKode(nilai); setBatasRun(BATAS_AWAL); setPesanKasus(null); setGalatRun('');
    setPantau(null); setKemajuan(null);
    ubahParam('cabang', nilai);
  };

  // Tab aktif digulirkan ke dalam pandangan (daftar tab dapat digeser di layar sempit).
  useEffect(() => {
    document.getElementById(`tab-eval-${tab}`)?.scrollIntoView?.({ inline: 'nearest', block: 'nearest' });
  }, [tab]);

  const geserTab = (indeks, arah) => {
    const tujuan = TAB[(indeks + arah + TAB.length) % TAB.length];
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
  const hitungan = { ringkasan: null, riwayat: runs.length, kasus: `${ringkasKasus.aktif}/${ringkasKasus.total}` };

  return (
    <div className="space-y-6">
      <Kartu as="header" variasi="bilah" className="justify-between">
        <div className="w-full sm:w-auto">
          <PemilihData
            label="Cabang"
            judul="Pilih cabang evaluasi"
            nilai={kode}
            cadangan="Pilih cabang"
            disabled={memulai || formKotor}
            title={formKotor ? 'Simpan atau batalkan form pertanyaan uji sebelum ganti cabang.' : undefined}
            ikon={Database}
            pilihan={cabang.map((c) => ({ value: c.branch_code, label: c.branch_code, hint: c.db_name_label, keterangan: c.db_engine ? namaEngine(c.db_engine) : undefined }))}
            onPilih={(nilai) => pilihCabang(nilai)}
            cariPlaceholder="Cari kode atau nama cabang"
            kelasTombol={kelasPemilihHalaman}
          />
        </div>
        <button type="button" onClick={() => setModalJalankan(true)} disabled={!bisaJalan} className={`${TOMBOL_UTAMA} shrink-0`}>
          {berjalan ? <Loader2 size={15} className="animate-spin" aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}
          {berjalan ? 'Berjalan…' : 'Jalankan evaluasi'}
        </button>
      </Kartu>

      <div aria-live="polite">
        {berjalan && (
          <p role="status" className="flex items-center gap-3 rounded-lg border border-hairline bg-surface px-4 py-3 text-sm text-body">
            <Loader2 size={16} className="animate-spin text-primary" aria-hidden="true" />
            <span>
              {dipantau ? (
                <>
                  Evaluasi berjalan: <span className="font-mono tabular-nums">{teksKemajuan(kemajuanRun)}</span>,{' '}
                  <span className="font-mono tabular-nums">{labelDurasi(detik)}</span>. Run tetap berjalan di server
                  bila halaman ini ditutup; kasus yang selesai langsung tersimpan.
                </>
              ) : 'Memulai evaluasi…'}
            </span>
          </p>
        )}
        {galatRun && (
          <p role="alert" className="max-w-3xl rounded-md border border-error/20 bg-error/5 px-4 py-3 text-sm text-ink text-pretty">{galatRun}</p>
        )}
      </div>

      {galatData && <ResourceError title="Data evaluasi belum berhasil dimuat" description={galatData} onRetry={() => setMuatUlang((n) => n + 1)} />}

      <KpiRingkasan ringkasan={ringkasan} kasus={ringkasKasus} memuat={memuat} />

      <div>
        <div role="tablist" aria-label="Bagian evaluasi" className="flex gap-1 overflow-x-auto border-b border-hairline">
          {TAB.map((t, indeks) => {
            const aktif = t.id === tab;
            return (
              <button
                key={t.id} id={`tab-eval-${t.id}`} type="button" role="tab" tabIndex={aktif ? 0 : -1}
                aria-selected={aktif} aria-controls="panel-eval" onClick={() => ubahParam('tab', t.id)}
                onKeyDown={(e) => {
                  if (e.key === 'ArrowRight') { e.preventDefault(); geserTab(indeks, 1); }
                  else if (e.key === 'ArrowLeft') { e.preventDefault(); geserTab(indeks, -1); }
                }}
                className={`min-h-11 shrink-0 border-b-2 px-4 text-sm font-medium transition-colors ${FOKUS} ${aktif ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}
              >
                {t.label}
                {hitungan[t.id] !== null && (
                  <span className="ml-2 font-mono text-xs tabular-nums text-muted">{hitungan[t.id]}</span>
                )}
              </button>
            );
          })}
        </div>

        <div id="panel-eval" role="tabpanel" aria-labelledby={`tab-eval-${tab}`} className="pt-5">
          {memuat && !galatData ? (
            <KerangkaPanelEvaluasi tab={tab} />
          ) : tab === 'ringkasan' ? (
            <PanelRingkasan
              runs={runs} ringkasan={ringkasan} detailTerpercaya={detailTerpercaya}
              memuatDetail={idTerpercaya !== null && detailTerpercaya === null}
              onBuka={setRunDibuka} onJalankan={() => setModalJalankan(true)} bisaJalan={bisaJalan}
            />
          ) : tab === 'riwayat' ? (
            <TabelRun
              runs={runs} bisaMuatLagi={Boolean(bisaMuatLagi)} memuatLagi={Boolean(milik) && milik.batasRun !== batasRun}
              onMuatLagi={() => setBatasRun((b) => Math.min(BATAS_MAKS, b + BATAS_AWAL))} onBuka={setRunDibuka}
            />
          ) : (
            <DaftarKasus
              kasus={kasus} hasilPerKasus={peta} waktuRunSah={ringkasan.terakhirDipercaya?.created_at}
              sibukId={sibukId} terkunci={berjalan} pesan={pesanKasus}
              onTambah={() => { setPesanKasus(null); setKunciKasus((n) => n + 1); setModalKasus({ kasus: null }); }}
              onUbah={(k) => { setPesanKasus(null); setKunciKasus((n) => n + 1); setModalKasus({ kasus: k }); }}
              onGantiStatus={gantiStatus} onHapus={hapusKasus}
            />
          )}
        </div>
      </div>

      <ModalJalankan
        open={modalJalankan} kode={kode} daftarPenguji={daftarPenguji} penggunaMuat={milik?.pengguna !== null}
        pengujiAnjuran={ringkasan.terakhir ? pengujiRun(ringkasan.terakhir) : undefined} jumlahAktif={jumlahAktif}
        onClose={() => setModalJalankan(false)} onJalankan={jalankan}
      />
      <ModalDetailRun open={runDibuka !== null} kode={kode} runId={runDibuka} kasus={milik ? kasus : null} onClose={() => setRunDibuka(null)} />
      <ModalKasus
        key={kunciKasus} open={modalKasus !== null} kode={kode} kasus={modalKasusTahan?.kasus ?? null}
        onMintaTutup={mintaTutupKasus} onKotorBerubah={setFormKotor}
        onTersimpan={(k, aksi) => {
          setMuatUlang((n) => n + 1);
          if (aksi === 'diperbarui') {
            tutupSemuaModal();
            setPesanKasus({ teks: `Kasus #${k.id} diperbarui.`, galat: false });
          }
        }}
      />
      {dialog}
    </div>
  );
}
