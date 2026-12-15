import { TAB_EVALUASI } from '../../../utils/evaluasiHalaman';
import { FOKUS } from './umum';

// Daftar tab Ringkasan / Riwayat run / Pertanyaan uji.
// Props: tab (id aktif), hitungan ({ [id]: angka | null }), onPilih(id), onGeser(indeks, arah).
export default function TabEvaluasi({ tab, hitungan, onPilih, onGeser }) {
  return (
    <div role="tablist" aria-label="Bagian evaluasi" className="flex gap-1 overflow-x-auto border-b border-hairline">
      {TAB_EVALUASI.map((t, indeks) => {
        const aktif = t.id === tab;
        return (
          <button
            key={t.id} id={`tab-eval-${t.id}`} type="button" role="tab" tabIndex={aktif ? 0 : -1}
            aria-selected={aktif} aria-controls="panel-eval" onClick={() => onPilih(t.id)}
            onKeyDown={(e) => {
              if (e.key === 'ArrowRight') { e.preventDefault(); onGeser(indeks, 1); }
              else if (e.key === 'ArrowLeft') { e.preventDefault(); onGeser(indeks, -1); }
            }}
            className={`min-h-11 shrink-0 border-b-2 px-4 text-sm font-medium transition-colors ${FOKUS} ${aktif ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}
          >
            {t.label}
            {hitungan[t.id] !== null && (
              <span className="ml-2 font-mono text-xs tabular-nums text-muted">{hitungan[t.id]}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
