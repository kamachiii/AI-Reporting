import { Code2, Database, FileText, Search, X } from 'lucide-react';

const JENIS = [
  { nilai: '', label: 'Semua' },
  { nilai: 'text', label: 'Teks' },
  { nilai: 'example', label: 'Contoh SQL' },
];

// Bilah statistik dan saring di atas daftar Global KB: tiga lencana jumlah, pil jenis, dan kolom cari.
// Props: stats {total, text, example}; statsLoading; galatStats (teks galat statistik, kosong bila baik: angka diganti
// tanda hubung dan pesannya tampil di bawah lencana); kindFilter ('' | 'text' | 'example'); search (teks kolom cari);
// onJenis(nilai) memilih jenis; onSearch(teks) mengubah teks; onCari(event) mengirim form cari; onBersihkan() mengosongkan cari.
export default function GlobalKbToolbar({ stats, statsLoading, galatStats = '', kindFilter, onJenis, search, onSearch, onCari, onBersihkan }) {
  const angka = (nilai) => (statsLoading ? '...' : galatStats ? '-' : nilai?.toLocaleString('id-ID'));

  return (
    <div className="p-4 border-b border-hairline bg-canvas/60 flex flex-wrap items-center justify-between gap-3">
      {/* Stats Badges */}
      <div className="flex flex-col gap-1 text-xs">
        <div className="flex items-center gap-2">
        <span className="px-2.5 py-1 bg-surface border border-hairline rounded-md text-muted font-medium flex items-center gap-1.5">
          <Database size={13} className="text-primary" /> Total:{' '}
          <strong className="text-ink">{angka(stats.total)}</strong>
        </span>
        <span className="px-2.5 py-1 bg-surface border border-hairline rounded-md text-muted font-medium flex items-center gap-1.5">
          <FileText size={13} className="text-info-600" /> Teks/Aturan:{' '}
          <strong className="text-ink">{angka(stats.text)}</strong>
        </span>
        <span className="px-2.5 py-1 bg-surface border border-hairline rounded-md text-muted font-medium flex items-center gap-1.5">
          <Code2 size={13} className="text-positive-600" /> Contoh SQL:{' '}
          <strong className="text-ink">{angka(stats.example)}</strong>
        </span>
        </div>
        {galatStats && <p role="alert" className="text-error">{galatStats}</p>}
      </div>

      {/* Search & Kind Filters */}
      <div className="flex items-center gap-2">
        {/* Filter Pills */}
        <div className="flex rounded-md border border-hairline bg-surface-soft p-0.5 text-xs">
          {JENIS.map(({ nilai, label }) => (
            <button
              key={label}
              onClick={() => onJenis(nilai)}
              className={`px-2.5 py-1 rounded font-medium transition-colors cursor-pointer ${
                kindFilter === nilai ? 'bg-surface text-primary shadow-kartu' : 'text-muted hover:text-ink'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Search Bar */}
        <form onSubmit={onCari} className="relative w-56">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" size={14} aria-hidden="true" />
          <input
            type="text"
            aria-label="Cari kata kunci"
            placeholder="Cari kata kunci..."
            value={search}
            onChange={(e) => onSearch(e.target.value)}
            className="w-full pl-8 pr-7 py-1 text-xs border border-hairline rounded-md bg-surface focus:outline-none focus:ring-1 focus:ring-primary/40"
          />
          {search && (
            <button
              type="button"
              onClick={onBersihkan}
              aria-label="Bersihkan pencarian"
              className="absolute right-2 top-1/2 -translate-y-1/2 text-muted hover:text-ink cursor-pointer"
            >
              <X size={12} aria-hidden="true" />
            </button>
          )}
        </form>
      </div>
    </div>
  );
}
