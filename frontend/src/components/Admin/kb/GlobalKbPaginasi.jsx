import { ChevronLeft, ChevronRight } from 'lucide-react';

// Kaki daftar Global KB: rentang item yang tampil dan tombol halaman sebelumnya/berikutnya.
// Props: page (mulai 1); total (jumlah item di server); totalPages; dari/sampai (nomor item pertama dan
// terakhir di halaman ini, dari rentangHalaman); setPage(fungsi atau angka) seperti setter useState.
export default function GlobalKbPaginasi({ page, total, totalPages, dari, sampai, setPage }) {
  return (
    <div className="px-6 py-3 border-t border-hairline bg-surface-soft/40 flex items-center justify-between text-xs text-muted">
      <span>
        Menampilkan{' '}
        <strong className="text-ink">
          {dari}
        </strong>
        -
        <strong className="text-ink">
          {sampai}
        </strong>{' '}
        dari <strong className="text-ink">{total.toLocaleString('id-ID')}</strong> item
      </span>

      <div className="flex items-center gap-1">
        <button
          onClick={() => setPage((p) => Math.max(1, p - 1))}
          disabled={page <= 1}
          className="p-1.5 border border-hairline rounded bg-surface text-muted hover:text-ink disabled:opacity-40 transition-colors cursor-pointer"
          aria-label="Halaman sebelumnya"
        >
          <ChevronLeft size={14} />
        </button>
        <span className="px-3 py-1 font-medium text-ink bg-surface border border-hairline rounded">
          {page} / {totalPages}
        </span>
        <button
          onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
          disabled={page >= totalPages}
          className="p-1.5 border border-hairline rounded bg-surface text-muted hover:text-ink disabled:opacity-40 transition-colors cursor-pointer"
          aria-label="Halaman berikutnya"
        >
          <ChevronRight size={14} />
        </button>
      </div>
    </div>
  );
}
