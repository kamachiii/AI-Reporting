import { AlertCircle, RefreshCw } from 'lucide-react';

export default function ResourceError({ title, stale = false, description, onRetry, busy = false }) {
  return <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg border border-error/20 bg-error/5 px-4 py-3 text-sm">
    <AlertCircle size={17} className="shrink-0 text-error" aria-hidden="true" />
    <div className="min-w-0 flex-1"><p className="font-medium text-ink">{title}</p><p className="mt-1 text-xs text-muted">{description || (stale ? 'Data terakhir tetap ditampilkan dan belum berhasil diperbarui.' : 'Data belum berhasil dimuat. Ini bukan berarti daftarnya kosong.')}</p></div>
    <button type="button" disabled={busy} onClick={onRetry} className="inline-flex items-center gap-2 rounded-md border border-hairline bg-surface px-3 py-2 text-xs font-medium hover:bg-canvas focus-visible:ring-2 focus-visible:ring-primary/40"><RefreshCw size={13} className={busy ? 'animate-spin' : ''} aria-hidden="true" />Coba lagi</button>
  </div>;
}
