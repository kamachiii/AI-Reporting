import { infoKesehatan, ringkasRun } from '../../../utils/evaluasi';
import { waktuTeks } from './umum';
import { LabelKesehatan } from './elemen';

function Sel({ judul, children, keterangan }) {
  return (
    <div className="min-w-0 px-5 py-4">
      <p className="text-xs text-muted">{judul}</p>
      <div className="mt-1.5 min-h-9">{children}</div>
      <p className="mt-1 text-xs text-muted text-pretty">{keterangan}</p>
    </div>
  );
}

const ANGKA = 'font-mono text-3xl tabular-nums text-ink';

// Empat angka yang menjawab "bagaimana mutu sekarang?" tanpa membuka tabel apa pun. Satu strip
// berpembatas hairline, bukan empat kartu terpisah: ia dibaca sebagai satu lembar laporan.
export default function KpiRingkasan({ ringkasan, kasus, memuat }) {
  const sah = ringkasan.terakhirDipercaya;
  const terakhir = ringkasan.terakhir;
  const ringkasSah = sah ? ringkasRun(sah) : null;
  const kesehatanTerakhir = terakhir ? infoKesehatan(terakhir.kesehatan) : null;
  const kosong = <span className={`${ANGKA} text-muted`}>—</span>;

  return (
    <section aria-label="Ringkasan mutu" className="grid grid-cols-2 divide-hairline rounded-lg border border-hairline bg-white lg:grid-cols-4 lg:divide-x">
      <Sel
        judul="Akurasi run sah terakhir"
        keterangan={ringkasSah
          ? `${ringkasSah.teksLulus} lulus · Run #${sah.id} · ${waktuTeks(sah.created_at)}`
          : (memuat ? 'Memuat…' : 'Belum ada run yang dapat dibaca sebagai akurasi.')}
      >
        {ringkasSah && ringkasSah.persen !== null
          ? <span className={ANGKA}>{ringkasSah.persen}<span className="text-xl text-muted">%</span></span>
          : kosong}
      </Sel>
      <Sel
        judul="Kesehatan run terbaru"
        keterangan={kesehatanTerakhir
          ? `Run #${terakhir.id}${ringkasan.terakhirLengkap ? '' : ` · sebagian (${terakhir.total} kasus)`} · ${waktuTeks(terakhir.created_at)}`
          : (memuat ? 'Memuat…' : 'Belum ada run.')}
      >
        {kesehatanTerakhir ? <LabelKesehatan kesehatan={kesehatanTerakhir} /> : kosong}
      </Sel>
      <Sel
        judul="Pertanyaan uji aktif"
        keterangan={kasus.total
          ? `${kasus.nonaktif} nonaktif · ${kasus.perJenis.lanjutan} lanjutan · ${kasus.perJenis.klarifikasi + kasus.perJenis.penolakan} klarifikasi atau penolakan`
          : (memuat ? 'Memuat…' : 'Belum ada pertanyaan uji.')}
      >
        {kasus.total
          ? <span className={ANGKA}>{kasus.aktif}<span className="text-xl text-muted">/{kasus.total}</span></span>
          : kosong}
      </Sel>
      <Sel
        judul="Run bermasalah"
        keterangan={ringkasan.total
          ? 'Diragukan atau tidak sah: gangguan penyedia AI, bukan jawaban salah.'
          : (memuat ? 'Memuat…' : 'Belum ada run.')}
      >
        {ringkasan.total
          ? <span className={ANGKA}>{ringkasan.bermasalah}<span className="text-xl text-muted">/{ringkasan.total}</span></span>
          : kosong}
      </Sel>
    </section>
  );
}
