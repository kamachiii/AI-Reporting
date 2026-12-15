import { Search, X } from 'lucide-react';
import { bilahHalaman } from '../../../utils/adminUi';

// Bilah di atas daftar admin: kolom cari di kiri, aksi halaman (children) di kanan. Satu kartu, sama dengan
// bilah filter di halaman Log. Label kolom cari lewat aria-label; teks bantu cukup di placeholder.
export default function BilahCari({ id, label, placeholder, nilai, onUbah, onBersihkan, children }) {
  return (
    <section aria-label="Pencarian dan aksi" className={bilahHalaman}>
      <label className="flex min-w-0 flex-1 basis-64 items-center gap-2 rounded-lg border border-hairline bg-canvas px-3 focus-within:ring-2 focus-within:ring-primary/20">
        <Search size={15} aria-hidden="true" className="shrink-0 text-muted" />
        <input
          id={id}
          type="search"
          aria-label={label}
          placeholder={placeholder}
          value={nilai}
          onChange={(e) => onUbah(e.target.value)}
          className="min-h-11 w-full min-w-0 bg-transparent text-sm text-ink placeholder:text-muted focus-visible:outline-none [&::-webkit-search-cancel-button]:hidden"
        />
        {nilai && (
          <button type="button" onClick={onBersihkan} aria-label="Bersihkan pencarian" title="Bersihkan pencarian" className="rounded p-1 text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
            <X size={14} aria-hidden="true" />
          </button>
        )}
      </label>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </section>
  );
}
