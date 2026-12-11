import { RefreshCw } from 'lucide-react';
import { tombolSekunder } from '../../../utils/adminUi';

// Satu bentuk tombol muat ulang untuk semua halaman admin.
// ringkas: hanya ikon (untuk bilah filter yang sempit).
export default function TombolMuatUlang({ onClick, sibuk = false, label = 'Muat ulang', labelSibuk = 'Memuat…', ringkas = false, title, ariaLabel, className = '' }) {
  const ikon = <RefreshCw size={15} aria-hidden="true" className={sibuk ? 'animate-spin motion-reduce:animate-none' : ''} />;
  if (ringkas) {
    return (
      <button type="button" onClick={onClick} disabled={sibuk} aria-label={ariaLabel || label} title={title || label}
        className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-hairline bg-surface text-muted transition-colors hover:bg-surface-soft hover:text-ink disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 ${className}`}>
        {ikon}
      </button>
    );
  }
  return (
    <button type="button" onClick={onClick} disabled={sibuk} aria-label={ariaLabel} title={title} className={`${tombolSekunder} disabled:cursor-wait ${className}`}>
      {ikon}<span>{sibuk ? labelSibuk : label}</span>
    </button>
  );
}
