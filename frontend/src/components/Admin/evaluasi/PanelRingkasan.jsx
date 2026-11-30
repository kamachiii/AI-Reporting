import { Play } from 'lucide-react';
import { dataTren, infoKesehatan, kelompokAlasan } from '../../../utils/evaluasi';
import KelompokGagal from './KelompokGagal';
import TrenRun from './TrenRun';
import { FOKUS, TOMBOL_UTAMA } from './umum';

function Kartu({ judul, keterangan, children, aksi }) {
  return (
    <section className="min-w-0 rounded-lg border border-hairline bg-white p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-serif text-lg text-ink text-balance">{judul}</h3>
          {keterangan && <p className="mt-0.5 text-xs text-muted text-pretty">{keterangan}</p>}
        </div>
        {aksi}
      </div>
      {children}
    </section>
  );
}

export default function PanelRingkasan({ runs, ringkasan, detailTerpercaya, memuatDetail, onBuka, onJalankan, bisaJalan }) {
  if (!runs.length) {
    return (
      <div className="rounded-lg border border-dashed border-hairline bg-white px-6 py-12 text-center">
        <h3 className="font-serif text-xl text-ink">Belum ada run evaluasi</h3>
        <p className="mx-auto mt-2 max-w-md text-sm text-muted text-pretty">
          Jalankan evaluasi untuk menjawab seluruh pertanyaan uji aktif lewat AI sungguhan, lalu bandingkan hasilnya dengan SQL acuan.
        </p>
        <button type="button" onClick={onJalankan} disabled={!bisaJalan} className={`${TOMBOL_UTAMA} mt-5`}>
          <Play size={15} aria-hidden="true" />Jalankan evaluasi
        </button>
      </div>
    );
  }

  const sah = ringkasan.terakhirDipercaya;
  const terakhir = ringkasan.terakhir;
  const kelompok = detailTerpercaya ? kelompokAlasan(detailTerpercaya) : [];
  const terbaruBermasalah = terakhir && sah && terakhir.id !== sah.id;
  // Run terbaru bisa dilewati karena tercemar ATAU karena hanya sebagian (batas kasus).
  const alasanTerbaru = terakhir && infoKesehatan(terakhir.kesehatan).dipercaya === true && !ringkasan.terakhirLengkap
    ? `hanya memuat ${terakhir.total} kasus (run sebagian)`
    : `berstatus ${terakhir ? infoKesehatan(terakhir.kesehatan).label.toLowerCase() : ''}`;

  return (
    <div className="space-y-5">
      {terbaruBermasalah && (
        <p role="status" className="rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 text-pretty">
          Run terbaru (<span className="font-mono tabular-nums">#{terakhir.id}</span>) {alasanTerbaru}, jadi angka akurasi di atas berasal dari run sah lengkap terakhir (<span className="font-mono tabular-nums">#{sah.id}</span>).{' '}
          <button type="button" onClick={() => onBuka(terakhir.id)} className={`font-medium underline underline-offset-2 ${FOKUS}`}>Lihat run #{terakhir.id}</button>
        </p>
      )}
      <Kartu judul="Tren akurasi" keterangan={`${Math.min(runs.length, 14)} run terakhir, kiri paling lama.`}>
        <TrenRun data={dataTren(runs)} />
      </Kartu>
      <Kartu
        judul={sah ? <>Kasus yang tidak lulus di run <span className="font-mono tabular-nums">#{sah.id}</span></> : 'Kasus yang tidak lulus'}
        keterangan={sah ? 'Run sah terakhir, dikelompokkan menurut penyebab.' : 'Belum ada run sah, jadi belum ada yang dapat dibaca.'}
        aksi={sah && (
          <button type="button" onClick={() => onBuka(sah.id)} className={`inline-flex min-h-10 items-center text-sm font-medium text-primary hover:underline ${FOKUS}`}>
            Rincian lengkap
          </button>
        )}
      >
        {!sah && <p className="text-sm text-muted">Jalankan ulang evaluasi bila penyedia AI sudah stabil.</p>}
        {sah && memuatDetail && <p role="status" className="text-sm text-muted">Memuat rincian…</p>}
        {sah && !memuatDetail && detailTerpercaya && kelompok.length === 0 && (
          <p className="text-sm text-muted">Semua kasus pada run ini lulus.</p>
        )}
        {sah && !memuatDetail && !detailTerpercaya && (
          <p className="text-sm text-muted">Rincian run ini belum dapat dimuat.</p>
        )}
        {kelompok.length > 0 && <KelompokGagal kelompok={kelompok} />}
      </Kartu>
    </div>
  );
}
