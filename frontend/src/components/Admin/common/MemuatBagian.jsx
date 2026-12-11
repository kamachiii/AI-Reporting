import { Loader2 } from 'lucide-react';

// Satu bentuk "sedang memuat" untuk halaman/bagian yang belum punya kerangka tabel.
// polos: tanpa kartu, untuk dipakai di dalam kartu yang sudah ada.
export default function MemuatBagian({ label = 'Memuat…', polos = false, className = '' }) {
  return (
    <div role="status" aria-live="polite"
      className={`flex items-center justify-center gap-2 px-4 py-10 text-sm text-muted ${polos ? '' : 'rounded-xl border border-hairline bg-surface'} ${className}`}>
      <Loader2 size={16} className="shrink-0 animate-spin text-primary motion-reduce:animate-none" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
