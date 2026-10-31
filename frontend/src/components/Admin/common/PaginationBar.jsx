import { ChevronLeft, ChevronRight } from 'lucide-react';

export default function PaginationBar({ page, totalPages, onChange, totalItems, pageSize }) {
  if (totalItems === 0) return null;
  const startItem = (page - 1) * pageSize + 1;
  const endItem = Math.min(page * pageSize, totalItems);

  return (
    <div className="flex items-center justify-between px-3 py-2.5 border-t border-hairline text-xs text-muted flex-wrap gap-2">
      <span aria-live="polite" aria-atomic="true">
        Menampilkan {startItem}-{endItem} dari {totalItems}
      </span>
      <div className="flex items-center gap-1">
        <button
          type="button"
          aria-label="Halaman sebelumnya"
          title="Halaman sebelumnya"
          onClick={() => onChange(page - 1)}
          disabled={page <= 1}
          className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md border border-hairline transition-colors hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <ChevronLeft size={16} aria-hidden="true" />
        </button>
        <span aria-current="page" aria-live="polite" aria-atomic="true" className="min-w-24 px-2 text-center font-medium text-ink">
          Halaman {page} dari {totalPages}
        </span>
        <button
          type="button"
          aria-label="Halaman berikutnya"
          title="Halaman berikutnya"
          onClick={() => onChange(page + 1)}
          disabled={page >= totalPages}
          className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md border border-hairline transition-colors hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <ChevronRight size={16} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
