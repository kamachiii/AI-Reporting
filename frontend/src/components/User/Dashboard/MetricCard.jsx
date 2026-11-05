import { Database, RotateCcw } from 'lucide-react';

export function KartuKosong({ pesan, aksi, labelAksi = 'Coba Lagi' }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-8 px-4 text-center">
      <div className="w-9 h-9 rounded-lg bg-surface-soft border border-hairline text-muted flex items-center justify-center">
        <Database size={16} />
      </div>
      <p className="text-xs text-body font-sans max-w-xs">{pesan}</p>
      {aksi && (
        <button
          type="button"
          onClick={aksi}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-canvas hover:bg-surface-soft border border-hairline text-xs font-medium text-ink transition-colors cursor-pointer"
        >
          <RotateCcw size={12} className="text-primary" />
          {labelAksi}
        </button>
      )}
    </div>
  );
}

export default function MetricCard({ judul, sub, kanan, children, metrik, onUlangi, tinggiMin }) {
  const tersedia = !metrik || metrik.available !== false;
  const gagal = metrik && metrik.ok === false && metrik.available !== false;
  const kosong = metrik && metrik.ok === true && (!metrik.rows || metrik.rows.length === 0);
  const pesanTidakTersedia = metrik?.alasan === 'di_luar_scope_role'
    ? 'Bagian ini tidak ditampilkan karena berada di luar cakupan akses akun Anda.'
    : metrik?.alasan === 'scope_metrik_tidak_dapat_diverifikasi'
      ? 'Bagian ini tidak ditampilkan karena cakupan data belum dapat diverifikasi.'
      : 'Metrik ini tidak tersedia di database cabang ini.';

  return (
    <section className="bg-surface-card border border-hairline rounded-lg shadow-2xs">
      <header className="flex items-start justify-between gap-2 px-4 pt-3.5 pb-2">
        <div className="min-w-0">
          <h3 className="font-serif text-base text-ink font-medium tracking-tight">{judul}</h3>
          {sub && <p className="text-[11px] text-muted-soft font-sans mt-0.5">{sub}</p>}
        </div>
        {kanan}
      </header>
      <div className="px-4 pb-4" style={tinggiMin ? { minHeight: tinggiMin } : undefined}>
        {!tersedia ? (
          <KartuKosong pesan={pesanTidakTersedia} />
        ) : gagal ? (
          <KartuKosong
            pesan={metrik.alasan === 'timeout_10_detik'
              ? 'Query melebihi batas waktu — persempit rentang tanggal lalu coba lagi.'
              : 'Gagal memuat metrik ini.'}
            aksi={onUlangi}
          />
        ) : kosong ? (
          <KartuKosong pesan="Tidak ada data pada periode ini — coba ubah rentang tanggal." />
        ) : (
          children
        )}
      </div>
    </section>
  );
}
