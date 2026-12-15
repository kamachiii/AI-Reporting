import { useEffect, useMemo, useState } from 'react';
import { X } from 'lucide-react';
import useTerakhir from '../../../hooks/useTerakhir';
import ModalFrame from '../common/ModalFrame';
import {
  LABEL_SEJAK_RUN, kelompokAlasan, labelDurasi, pengujiRun, pesanGalatEval, ringkasRun,
  ringkasanPerubahan, statistikRun, tandaiRincian, teksLatensi,
} from '../../../utils/evaluasi';
import KelompokGagal from './KelompokGagal';
import { FOKUS, waktuTeks } from './umum';
import useEvaluasi from './useEvaluasi';
import { LabelKesehatan, SelAkurasi } from './elemen';

const FORMAT_ANGKA = new Intl.NumberFormat('id-ID');
const LULUS = new Set(['persis', 'semantik']);

function Statistik({ judul, nilai }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted">{judul}</dt>
      <dd className="mt-0.5 font-mono text-lg tabular-nums text-ink">{nilai}</dd>
    </div>
  );
}

// Rincian satu run, dibuka dari riwayat atau setelah evaluasi selesai. Menjawab "kenapa run ini
// gagal": kasus tidak lulus dikelompokkan menurut penyebab, dan seluruh kasus bisa dibuka.
// `kasus` = daftar kasus saat ini (null bila belum dimuat), untuk menandai kasus yang sudah
// diubah atau dihapus sejak run itu.
export default function ModalDetailRun({ kode, runId: runIdProp, open, kasus, onClose }) {
  // Modal selalu terpasang (animasi keluarnya perlu itu): id ditahan selama memudar.
  const runId = useTerakhir(runIdProp);
  const { muatRun } = useEvaluasi();
  const [hasil, setHasil] = useState(null); // { runId, data, galat }
  const [semuaKasus, setSemuaKasus] = useState(false);

  useEffect(() => {
    if (runId === null || runId === undefined) return undefined;
    const kontrol = new AbortController();
    muatRun(kode, runId, kontrol.signal)
      .then((data) => setHasil({ runId, data, galat: '' }))
      .catch((error) => {
        if (error?.code !== 'ERR_CANCELED') {
          setHasil({ runId, data: null, galat: pesanGalatEval(error, 'Rincian run belum berhasil dimuat.') });
        }
      });
    return () => kontrol.abort();
  }, [kode, runId, muatRun]);

  const milik = hasil && hasil.runId === runId ? hasil : null;
  const data = milik?.data || null;
  const rincian = useMemo(() => (data ? tandaiRincian(data.detail, kasus, data.created_at) : []), [data, kasus]);
  const perubahan = useMemo(() => ringkasanPerubahan(rincian), [rincian]);
  const kelompok = useMemo(() => kelompokAlasan(rincian), [rincian]);
  const stat = useMemo(() => (data ? statistikRun(data.detail) : null), [data]);
  const ringkas = data ? ringkasRun(data) : null;

  return (
    <ModalFrame open={open} onClose={onClose} labelId="judul-detail-run" panelClassName="max-w-3xl">
      <div className="relative mx-auto max-h-[90vh] max-w-3xl overflow-y-auto rounded-xl border border-hairline bg-surface p-6 shadow-xl">
        <button
          type="button" onClick={onClose} aria-label="Tutup rincian run" title="Tutup"
          className={`absolute right-2 top-2 rounded p-2.5 text-muted transition-colors hover:text-ink ${FOKUS}`}
        >
          <X size={20} aria-hidden="true" />
        </button>
        <h3 id="judul-detail-run" className="font-serif text-xl text-ink">Run <span className="font-mono tabular-nums">#{runId}</span></h3>

        {!milik && <p role="status" aria-live="polite" className="py-10 text-center text-sm text-muted">Memuat rincian…</p>}
        {milik?.galat && <p role="alert" className="mt-4 rounded-md border border-error/20 bg-error/5 px-4 py-3 text-sm text-ink">{milik.galat}</p>}

        {data && ringkas && stat && (
          <div className="mt-4 space-y-6">
            <div className="space-y-2">
              <p className="text-sm text-muted">
                {waktuTeks(data.created_at)} · penguji {pengujiRun(data)}
                {data.penguji && data.dijalankan_oleh && data.penguji !== data.dijalankan_oleh && ` · dijalankan oleh ${data.dijalankan_oleh}`}
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-lg"><SelAkurasi ringkas={ringkas} /></span>
                <LabelKesehatan kesehatan={ringkas.kesehatan} />
              </div>
              <p className="max-w-2xl text-sm text-muted text-pretty">{ringkas.kesehatan.arti}</p>
              {teksLatensi(data.kesehatan_rincian) && (
                <p className="max-w-2xl text-sm text-ink text-pretty">Lambat: {teksLatensi(data.kesehatan_rincian)}</p>
              )}
            </div>

            <dl className="grid grid-cols-2 gap-4 border-y border-hairline py-4 sm:grid-cols-4">
              <Statistik judul="Total waktu" nilai={labelDurasi(stat.detik)} />
              <Statistik judul="Panggilan AI per kasus" nilai={stat.panggilanRata.toFixed(1).replace('.', ',')} />
              <Statistik judul="Token AI" nilai={FORMAT_ANGKA.format(stat.token)} />
              <Statistik judul="Ditolak verifier" nilai={FORMAT_ANGKA.format(data.pelanggaran_verifier)} />
            </dl>

            {(perubahan.diubah > 0 || perubahan.dihapus > 0) && (
              <p role="note" className="rounded-md border border-caution-200 bg-caution-50 px-4 py-3 text-sm text-caution-900 text-pretty">
                Sejak run ini, <span className="font-mono tabular-nums">{perubahan.diubah}</span> kasus diubah dan{' '}
                <span className="font-mono tabular-nums">{perubahan.dihapus}</span> kasus dihapus. Hasil di bawah mencerminkan kasus yang dulu, bukan yang sekarang.
              </p>
            )}

            <section aria-labelledby="judul-gagal-run" className="space-y-3">
              <h4 id="judul-gagal-run" className="font-serif text-lg text-ink">
                Kasus yang tidak lulus <span className="font-mono text-sm tabular-nums text-muted">({kelompok.reduce((s, g) => s + g.jumlah, 0)})</span>
              </h4>
              {kelompok.length === 0
                ? <p className="text-sm text-muted">Semua kasus pada run ini lulus.</p>
                : <KelompokGagal kelompok={kelompok} />}
            </section>

            <section aria-labelledby="judul-semua-run" className="space-y-3">
              <div className="flex items-center justify-between gap-3">
                <h4 id="judul-semua-run" className="font-serif text-lg text-ink">Semua kasus</h4>
                <button
                  type="button" onClick={() => setSemuaKasus((v) => !v)} aria-expanded={semuaKasus}
                  className={`inline-flex min-h-10 items-center text-sm font-medium text-primary hover:underline ${FOKUS}`}
                >
                  {semuaKasus ? 'Sembunyikan' : `Tampilkan ${data.detail.length} kasus`}
                </button>
              </div>
              {semuaKasus && (
                <div className="relative max-h-80 overflow-auto rounded-md border border-hairline">
                  <table className="w-full text-left text-sm">
                    <thead className="sticky top-0 border-b border-hairline bg-surface text-xs text-muted">
                      <tr>
                        <th scope="col" className="px-3 py-2 font-medium">Hasil</th>
                        <th scope="col" className="px-3 py-2 font-medium">Pertanyaan</th>
                        <th scope="col" className="px-3 py-2 text-right font-medium">Detik</th>
                        <th scope="col" className="px-3 py-2 text-right font-medium">AI</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-hairline">
                      {rincian.map((c, i) => (
                        <tr key={`${c.id}-${i}`}>
                          <td className="whitespace-nowrap px-3 py-2 text-xs text-body">{LULUS.has(c.status) ? 'Lulus' : 'Gagal'}</td>
                          <td className="min-w-0 px-3 py-2 text-ink text-pretty">
                            {c.pertanyaan}
                            {c.sejakRun !== 'sama' && <span className="ml-2 text-xs text-muted">({LABEL_SEJAK_RUN[c.sejakRun]})</span>}
                          </td>
                          <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-body">{c.durasi_s ?? '-'}</td>
                          <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-body">{c.llm_calls ?? '-'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </ModalFrame>
  );
}
