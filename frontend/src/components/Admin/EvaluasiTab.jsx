import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Loader2, Play } from 'lucide-react';
import { api } from '../../services/api';
import ResourceError from './common/ResourceError';
import useKonfirmasi from '../../hooks/useKonfirmasi';
import FormKasusUji from './FormKasusUji';
import {
  kasusAktif, kegagalanRun, kelasNada, labelDurasi, labelJenisKasus, pengujiTersedia,
  pesanGalatEval, pesanKonfirmasiHapus, ringkasRun,
} from '../../utils/evaluasi';

const FORMAT_WAKTU = new Intl.DateTimeFormat('id-ID', {
  day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
});

function waktuTeks(iso) {
  const tanggal = iso ? new Date(iso) : null;
  return tanggal && Number.isFinite(tanggal.getTime()) ? FORMAT_WAKTU.format(tanggal) : '-';
}

function LabelKesehatan({ kesehatan }) {
  return (
    <span
      title={kesehatan.arti}
      className={`inline-block rounded-md border px-2 py-0.5 text-xs font-medium ${kelasNada(kesehatan.nada)}`}
    >
      {kesehatan.label}
    </span>
  );
}

// Angka lulus tetap ditampilkan, tetapi diredam bila run tidak boleh dibaca sebagai akurasi,
// supaya tidak ada yang membandingkan 24% dari run yang tercemar dengan 80% dari run bersih.
function SelAkurasi({ ringkas }) {
  const redam = ringkas.dipercaya === false;
  return (
    <span className={redam ? 'text-muted line-through decoration-muted/60' : 'text-ink'}>
      <span className="font-mono tabular-nums">{ringkas.teksLulus}</span>
      {ringkas.persen !== null && (
        <span className="ml-2 font-mono tabular-nums text-xs text-muted">{ringkas.persen}%</span>
      )}
    </span>
  );
}

export default function EvaluasiTab({ onNavigationStateChange }) {
  const { tanya, dialog } = useKonfirmasi();
  const [cabang, setCabang] = useState([]);
  const [kode, setKode] = useState('');
  const [galatCabang, setGalatCabang] = useState(false);
  const [memuatCabang, setMemuatCabang] = useState(true);

  // Data disimpan bersama kode cabang pemiliknya. Bila kode berganti, data lama otomatis
  // dianggap belum ada (tanpa reset state di dalam effect).
  const [data, setData] = useState(null);
  const [muatUlang, setMuatUlang] = useState(0);

  const [pengujiPilihan, setPengujiPilihan] = useState('');
  const [batas, setBatas] = useState('');
  const [berjalan, setBerjalan] = useState(false);
  const [mulaiEm, setMulaiEm] = useState(0);
  const [sekarang, setSekarang] = useState(0);
  const [hasil, setHasil] = useState(null);
  const [galatRun, setGalatRun] = useState('');
  const [formTerbuka, setFormTerbuka] = useState(false);
  const [formKotor, setFormKotor] = useState(false);
  const [kasusDiubah, setKasusDiubah] = useState(null);
  const [pesanKasus, setPesanKasus] = useState(null); // { teks, galat }
  const [sibukId, setSibukId] = useState(null);
  const [sibukAksi, setSibukAksi] = useState(null); // 'status' | 'hapus'
  const wadahForm = useRef(null);
  const hidup = useRef(true);

  useEffect(() => {
    hidup.current = true;
    return () => { hidup.current = false; };
  }, []);

  // Evaluasi yang sedang berjalan menahan navigasi: pindah halaman tidak menghentikannya di
  // server, tetapi hasilnya tidak akan terlihat dan mudah terjadi run ganda. Form yang sudah
  // terisi juga menahan navigasi (dirty) supaya isiannya tidak hilang tanpa sadar.
  useEffect(() => {
    onNavigationStateChange?.(berjalan || formKotor ? { busy: berjalan, dirty: formKotor } : null);
    return () => onNavigationStateChange?.(null);
  }, [berjalan, formKotor, onNavigationStateChange]);

  useEffect(() => {
    if (!berjalan) return undefined;
    const timer = setInterval(() => setSekarang(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [berjalan]);
  const detik = berjalan ? Math.max(0, Math.floor((sekarang - mulaiEm) / 1000)) : 0;

  useEffect(() => {
    const kontrol = new AbortController();
    api.getTenants(kontrol.signal)
      .then((data) => {
        const aktif = (Array.isArray(data) ? data : []).filter((t) => t.is_active !== false && t.branch_active !== false);
        setCabang(aktif);
        setKode((sekarang) => sekarang || aktif[0]?.branch_code || '');
        setGalatCabang(false);
      })
      .catch((error) => { if (error?.code !== 'ERR_CANCELED') setGalatCabang(true); })
      .finally(() => { if (!kontrol.signal.aborted) setMemuatCabang(false); });
    return () => kontrol.abort();
  }, []);

  useEffect(() => {
    if (!kode) return undefined;
    const kontrol = new AbortController();
    Promise.all([
      api.getEvalRuns(kode, 20, kontrol.signal),
      api.getEvalCases(kode, kontrol.signal),
      api.getUsers(kontrol.signal).catch(() => null),
    ]).then(([daftarRun, daftarKasus, daftarPengguna]) => {
      setData({
        kode,
        runs: Array.isArray(daftarRun) ? daftarRun : [],
        kasus: Array.isArray(daftarKasus) ? daftarKasus : [],
        pengguna: Array.isArray(daftarPengguna) ? daftarPengguna : null,
        galat: '',
      });
    }).catch((error) => {
      if (error?.code !== 'ERR_CANCELED') {
        setData({ kode, runs: null, kasus: null, pengguna: null,
          galat: pesanGalatEval(error, 'Data evaluasi belum berhasil dimuat.') });
      }
    });
    return () => kontrol.abort();
  }, [kode, muatUlang]);

  const milikKode = data && data.kode === kode ? data : null;
  const runs = milikKode ? milikKode.runs : null;
  const kasus = milikKode ? milikKode.kasus : null;
  const pengguna = milikKode ? milikKode.pengguna : null;
  const galatData = milikKode ? milikKode.galat : '';

  const daftarPenguji = useMemo(() => pengujiTersedia(pengguna, kode), [pengguna, kode]);
  const penguji = daftarPenguji.some((p) => String(p.id) === pengujiPilihan)
    ? pengujiPilihan : String(daftarPenguji[0]?.id || '');

  const jumlahAktif = kasusAktif(kasus);
  const batasAngka = batas === '' ? null : Number(batas);
  const batasValid = batasAngka === null || (Number.isInteger(batasAngka) && batasAngka >= 1);
  const bisaJalan = Boolean(kode && penguji && jumlahAktif > 0 && batasValid && !berjalan);

  const jalankan = useCallback(async () => {
    const jumlah = batasAngka ? Math.min(batasAngka, jumlahAktif) : jumlahAktif;
    const setuju = await tanya({
      judul: 'Jalankan evaluasi?',
      pesan: `${jumlah} pertanyaan akan dijawab oleh AI sungguhan untuk cabang ${kode}. Ini memakai kuota AI dan dapat memakan beberapa menit. Jangan tutup halaman ini sebelum selesai.`,
      teksYa: 'Jalankan',
      ragam: 'warning',
    });
    if (!setuju) return;
    setMulaiEm(Date.now()); setSekarang(Date.now());
    setBerjalan(true); setHasil(null); setGalatRun('');
    try {
      const data = await api.runEval(kode, Number(penguji), batasAngka || undefined);
      if (hidup.current) setHasil(data);
    } catch (error) {
      if (hidup.current) setGalatRun(pesanGalatEval(error));
    } finally {
      if (hidup.current) { setBerjalan(false); setMuatUlang((n) => n + 1); }
    }
  }, [batasAngka, jumlahAktif, kode, penguji, tanya]);

  // Form ubah dibuka dari baris kasus: gulir ke form supaya tidak terlewat di daftar panjang.
  useEffect(() => {
    if (kasusDiubah) wadahForm.current?.scrollIntoView?.({ block: 'nearest' });
  }, [kasusDiubah]);

  const tutupForm = useCallback(() => {
    setFormTerbuka(false); setKasusDiubah(null); setFormKotor(false);
  }, []);
  const bukaTambah = () => { setKasusDiubah(null); setPesanKasus(null); setFormTerbuka(true); };
  const bukaUbah = (k) => { setKasusDiubah(k); setPesanKasus(null); setFormTerbuka(true); };

  // Nonaktifkan atau aktifkan kasus: hanya mengirim { aktif }. Kasus nonaktif tidak ikut run
  // berikutnya tetapi tetap tersimpan dan bisa diaktifkan lagi.
  const gantiStatus = async (k) => {
    setSibukId(k.id); setSibukAksi('status'); setPesanKasus(null);
    try {
      await api.updateEvalCase(kode, k.id, { aktif: !k.aktif });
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

  // Hapus permanen, selalu setelah konfirmasi. Bila kasus itu sedang terbuka di form ubah
  // (tanpa isian belum disimpan), form ikut ditutup supaya tidak mengubah kasus yang sudah tiada.
  const hapusKasus = async (k) => {
    const setuju = await tanya({
      judul: 'Hapus pertanyaan uji?',
      pesan: pesanKonfirmasiHapus(k, kode),
      teksYa: 'Hapus',
      ragam: 'danger',
    });
    if (!setuju) return;
    setSibukId(k.id); setSibukAksi('hapus'); setPesanKasus(null);
    try {
      await api.deleteEvalCase(kode, k.id);
      if (!hidup.current) return;
      if (kasusDiubah?.id === k.id) tutupForm();
      setPesanKasus({ teks: `Kasus #${k.id} dihapus.`, galat: false });
      setMuatUlang((n) => n + 1);
    } catch (error) {
      if (hidup.current) setPesanKasus({ teks: pesanGalatEval(error, 'Kasus belum berhasil dihapus.'), galat: true });
    } finally {
      if (hidup.current) setSibukId(null);
    }
  };

  const gagalRun = useMemo(() => kegagalanRun(hasil?.detail), [hasil]);
  const ringkasHasil = hasil ? ringkasRun({ total: hasil.total, lulus: hasil.lulus, kesehatan: hasil.kesehatan }) : null;

  if (memuatCabang) return <p role="status" className="text-sm text-muted">Memuat daftar cabang…</p>;
  if (galatCabang) {
    return <ResourceError title="Daftar cabang belum berhasil dimuat" onRetry={() => window.location.reload()} />;
  }
  if (!cabang.length) return <p className="text-sm text-muted">Belum ada cabang aktif dengan database tenant.</p>;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end gap-4">
        <label className="text-xs text-muted">
          <span className="mb-1 block">Cabang</span>
          <select
            value={kode}
            disabled={berjalan || formKotor}
            title={formKotor ? 'Simpan atau kosongkan form tambah pertanyaan sebelum ganti cabang.' : undefined}
            onChange={(e) => { setKode(e.target.value); setHasil(null); setGalatRun(''); setPesanKasus(null); tutupForm(); }}
            className="min-h-10 min-w-48 rounded-md border border-hairline bg-white px-3 py-2 text-sm text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60"
          >
            {cabang.map((c) => <option key={c.branch_code} value={c.branch_code}>{c.branch_code}</option>)}
          </select>
        </label>
        {kasus && <p className="pb-2 text-xs text-muted">{jumlahAktif} dari {kasus.length} pertanyaan uji aktif</p>}
      </div>

      {galatData && <ResourceError title="Data evaluasi belum berhasil dimuat" description={galatData} onRetry={() => setMuatUlang((n) => n + 1)} />}

      <section aria-labelledby="judul-jalankan" className="space-y-3">
        <h3 id="judul-jalankan" className="font-serif text-lg text-ink">Jalankan evaluasi</h3>
        <p className="max-w-2xl text-sm text-muted">
          Setiap pertanyaan uji dijawab AI sungguhan, lalu hasilnya dibandingkan dengan SQL acuan. Memakai kuota AI cabang ini.
        </p>
        <div className="flex flex-wrap items-end gap-4">
          <label className="text-xs text-muted">
            <span className="mb-1 block">Penguji</span>
            <select
              value={penguji}
              disabled={berjalan || !daftarPenguji.length}
              onChange={(e) => setPengujiPilihan(e.target.value)}
              className="min-h-10 min-w-48 rounded-md border border-hairline bg-white px-3 py-2 text-sm text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60"
            >
              {!daftarPenguji.length && <option value="">Tidak ada pengguna yang cocok</option>}
              {daftarPenguji.map((p) => <option key={p.id} value={p.id}>{p.username}</option>)}
            </select>
          </label>
          <label className="text-xs text-muted">
            <span className="mb-1 block">Batas kasus (opsional)</span>
            <input
              type="number" min="1" inputMode="numeric" value={batas} disabled={berjalan}
              onChange={(e) => setBatas(e.target.value)}
              placeholder={jumlahAktif ? `Semua (${jumlahAktif})` : 'Semua'}
              aria-invalid={!batasValid}
              className="min-h-10 w-36 rounded-md border border-hairline bg-white px-3 py-2 text-sm text-ink tabular-nums focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60"
            />
          </label>
          <button
            type="button" onClick={jalankan} disabled={!bisaJalan}
            className="inline-flex min-h-10 items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-white focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {berjalan ? <Loader2 size={15} className="animate-spin" aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}
            {berjalan ? 'Berjalan…' : 'Jalankan evaluasi'}
          </button>
        </div>
        {pengguna === null && kasus !== null && (
          <p className="text-xs text-muted">Daftar pengguna belum dapat dimuat, jadi penguji belum bisa dipilih.</p>
        )}
        {!batasValid && <p role="alert" className="text-xs text-error">Batas kasus harus bilangan bulat 1 atau lebih.</p>}
        {berjalan && (
          <p role="status" className="text-sm text-body">
            Evaluasi berjalan selama <span className="font-mono tabular-nums">{labelDurasi(detik)}</span>. Jangan tutup halaman ini.
          </p>
        )}
        {galatRun && <p role="alert" className="max-w-2xl rounded-md border border-error/20 bg-error/5 px-4 py-3 text-sm text-ink">{galatRun}</p>}

        {ringkasHasil && (
          <div className="max-w-3xl space-y-3 rounded-lg border border-hairline bg-white p-4">
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-sm text-muted">Run #{hasil.run_id}</span>
              <SelAkurasi ringkas={ringkasHasil} />
              <LabelKesehatan kesehatan={ringkasHasil.kesehatan} />
            </div>
            <p className="text-xs text-muted">{ringkasHasil.kesehatan.arti}</p>
            {gagalRun.length > 0 && (
              <div>
                <p className="mb-1 text-xs font-medium text-ink">Kasus yang tidak lulus ({gagalRun.length})</p>
                <ul className="max-h-72 space-y-2 overflow-y-auto text-sm">
                  {gagalRun.map((g, i) => (
                    <li key={`${g.id}-${i}`} className="border-l-2 border-hairline pl-3">
                      <p className="text-ink">{g.pertanyaan}</p>
                      <p className="text-xs text-muted">{g.status}{g.alasan ? ` · ${g.alasan}` : ''}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </section>

      <section aria-labelledby="judul-riwayat" className="space-y-3">
        <h3 id="judul-riwayat" className="font-serif text-lg text-ink">Riwayat run</h3>
        {runs === null && !galatData ? (
          <p role="status" className="text-sm text-muted">Memuat riwayat…</p>
        ) : runs && runs.length === 0 ? (
          <p className="text-sm text-muted">Belum ada run evaluasi untuk cabang ini.</p>
        ) : runs && (
          <div className="relative overflow-x-auto rounded-lg border border-hairline">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-hairline bg-canvas text-xs text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Run</th>
                  <th scope="col" className="px-3 py-2 font-medium">Waktu</th>
                  <th scope="col" className="px-3 py-2 font-medium">Lulus</th>
                  <th scope="col" className="px-3 py-2 font-medium">Kesehatan</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Ditolak verifier</th>
                  <th scope="col" className="px-3 py-2 font-medium">Dijalankan oleh</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {runs.map((run) => {
                  const ringkas = ringkasRun(run);
                  return (
                    <tr key={run.id}>
                      <td className="px-3 py-2 font-mono tabular-nums text-muted">#{run.id}</td>
                      <td className="px-3 py-2 whitespace-nowrap text-body">{waktuTeks(run.created_at)}</td>
                      <td className="px-3 py-2 whitespace-nowrap"><SelAkurasi ringkas={ringkas} /></td>
                      <td className="px-3 py-2"><LabelKesehatan kesehatan={ringkas.kesehatan} /></td>
                      <td className="px-3 py-2 text-right font-mono tabular-nums text-body">{run.pelanggaran_verifier}</td>
                      <td className="px-3 py-2 text-body">{run.dijalankan_oleh || '-'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="max-w-3xl text-xs text-muted">
          Run berstatus Diragukan atau Tidak sah dicoret karena angkanya tercemar gangguan penyedia AI, bukan jawaban salah. Run tanpa status dibuat sebelum penilaian ini ada.
        </p>
      </section>

      <section aria-labelledby="judul-kasus" className="space-y-3">
        <div className="flex flex-wrap items-center gap-4">
          <h3 id="judul-kasus" className="font-serif text-lg text-ink">Pertanyaan uji</h3>
          <button
            type="button" aria-expanded={formTerbuka && !kasusDiubah} aria-controls="form-kasus"
            disabled={formTerbuka && formKotor}
            title={formTerbuka && formKotor ? 'Simpan atau batalkan form lebih dulu.' : undefined}
            onClick={() => (formTerbuka && !kasusDiubah ? tutupForm() : bukaTambah())}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-md border border-hairline bg-white px-3 py-1.5 text-sm font-medium text-ink hover:bg-canvas focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {formTerbuka && !kasusDiubah ? 'Tutup form' : 'Tambah pertanyaan'}
          </button>
        </div>
        {pesanKasus && (
          <p role={pesanKasus.galat ? 'alert' : 'status'} className={`max-w-3xl text-sm ${pesanKasus.galat ? 'rounded-md border border-error/20 bg-error/5 px-3 py-2 text-ink' : 'text-emerald-800'}`}>
            {pesanKasus.teks}
          </p>
        )}
        {formTerbuka && (
          <div id="form-kasus" ref={wadahForm}>
            <FormKasusUji
              key={`${kode}:${kasusDiubah?.id ?? 'baru'}`} kode={kode} kasus={kasusDiubah} nonaktif={berjalan}
              onKotorBerubah={setFormKotor}
              onBatal={tutupForm}
              onTersimpan={(kasusTersimpan, aksi) => {
                setMuatUlang((n) => n + 1);
                if (aksi === 'diperbarui') {
                  tutupForm();
                  setPesanKasus({ teks: `Kasus #${kasusTersimpan.id} diperbarui.`, galat: false });
                }
              }}
            />
          </div>
        )}
        {kasus === null && !galatData ? (
          <p role="status" className="text-sm text-muted">Memuat pertanyaan uji…</p>
        ) : kasus && kasus.length === 0 ? (
          <p className="text-sm text-muted">Belum ada pertanyaan uji untuk cabang ini.</p>
        ) : kasus && (
          <div className="max-h-96 overflow-y-auto rounded-lg border border-hairline">
            <ul className="divide-y divide-hairline text-sm">
              {kasus.map((k) => (
                <li key={k.id} className="flex items-start justify-between gap-4 px-3 py-2">
                  <span className={k.aktif ? 'text-ink' : 'text-muted'}>
                    {k.pertanyaan}
                    {Array.isArray(k.giliran_awal) && k.giliran_awal.length > 0 && (
                      <span className="mt-0.5 block text-xs text-muted">Didahului: {k.giliran_awal.join(' › ')}</span>
                    )}
                  </span>
                  <span className="flex shrink-0 items-center gap-3 whitespace-nowrap text-xs text-muted">
                    {labelJenisKasus(k) !== 'Data' && <span>{labelJenisKasus(k)}</span>}
                    {!k.aktif && <span>Nonaktif</span>}
                    <button
                      type="button" onClick={() => bukaUbah(k)}
                      disabled={berjalan || formKotor || sibukId !== null}
                      title={formKotor ? 'Simpan atau batalkan form yang sedang terisi lebih dulu.' : undefined}
                      aria-label={`Ubah kasus ${k.id}`}
                      className="font-medium text-primary hover:underline focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50 disabled:no-underline"
                    >
                      Ubah
                    </button>
                    <button
                      type="button" onClick={() => gantiStatus(k)}
                      disabled={berjalan || sibukId !== null}
                      aria-label={`${k.aktif ? 'Nonaktifkan' : 'Aktifkan'} kasus ${k.id}`}
                      className="font-medium text-primary hover:underline focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50 disabled:no-underline"
                    >
                      {sibukId === k.id && sibukAksi === 'status' ? 'Menyimpan…' : (k.aktif ? 'Nonaktifkan' : 'Aktifkan')}
                    </button>
                    <button
                      type="button" onClick={() => hapusKasus(k)}
                      disabled={berjalan || formKotor || sibukId !== null}
                      title={formKotor ? 'Simpan atau batalkan form yang sedang terisi lebih dulu.' : undefined}
                      aria-label={`Hapus kasus ${k.id}`}
                      className="font-medium text-error hover:underline focus-visible:ring-2 focus-visible:ring-error/40 disabled:cursor-not-allowed disabled:opacity-50 disabled:no-underline"
                    >
                      {sibukId === k.id && sibukAksi === 'hapus' ? 'Menghapus…' : 'Hapus'}
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
      {dialog}
    </div>
  );
}
