import { Search, X } from 'lucide-react';

// Kolom cari di dalam panel/pemilih: ikon kaca pembesar di kiri, tombol bersihkan bila `onBersihkan` diberikan.
// `ukuran`: 'sedang' (bawaan) atau 'kecil'. `inputRef` dan atribut lain (onKeyDown, autoFocus, ...) diteruskan ke <input>.
// Untuk bilah cari di kepala halaman admin pakai BilahCari.
const UKURAN = { sedang: 'py-2 text-sm', kecil: 'py-1.5 text-xs' };

export default function KolomCari({ nilai, onUbah, onBersihkan, placeholder, label, ukuran = 'sedang', inputRef, className = '', ...sisa }) {
  const bisaBersihkan = Boolean(onBersihkan && nilai);
  return (
    <div className={`relative ${className}`}>
      <Search size={ukuran === 'kecil' ? 13 : 14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
      <input
        ref={inputRef}
        type="search"
        value={nilai}
        onChange={(event) => onUbah(event.target.value)}
        placeholder={placeholder}
        aria-label={label || placeholder}
        className={`w-full rounded-md border border-hairline pl-8 text-ink ${bisaBersihkan ? 'pr-8' : 'pr-3'} ${UKURAN[ukuran]}`}
        {...sisa}
      />
      {bisaBersihkan && (
        <button type="button" onClick={onBersihkan} aria-label="Kosongkan pencarian" className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-1 text-muted hover:bg-surface-soft">
          <X size={12} aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
