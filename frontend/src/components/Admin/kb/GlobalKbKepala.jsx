import { BookOpen, CheckCircle2, Plus } from 'lucide-react';

// Kepala panel Global KB: ikon, judul, lencana "Permanen (SSOT)", dan tombol Tambah Item.
// Props: onTambah() membuka form item baru.
export default function GlobalKbKepala({ onTambah }) {
  return (
    <div className="px-6 py-4 border-b border-hairline flex items-center justify-between bg-surface-soft/40">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
          <BookOpen size={20} />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-ink">Global Knowledge Base</h2>
            <span className="px-2 py-0.5 rounded text-[11px] font-medium bg-positive-50 text-positive-700 border border-positive-200 flex items-center gap-1">
              <CheckCircle2 size={12} /> Permanen (SSOT)
            </span>
          </div>
          <p className="text-xs text-muted">
            Pengetahuan bisnis, kamus skema, dan contoh SQL yang berlaku lintas-tenant
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={onTambah}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-primary text-on-primary rounded-md hover:bg-primary-active transition-colors shadow-kartu cursor-pointer"
        >
          <Plus size={14} /> Tambah Item
        </button>

      </div>
    </div>
  );
}
