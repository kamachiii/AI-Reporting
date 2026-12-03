import { AlertTriangle, Lightbulb, Compass, ArrowUpDown, Info } from 'lucide-react';
import { catatanFilterBatalRetur } from '../../../utils/filterBatalRetur';
import { barisTransparency } from '../../../utils/konteksPresentasi';

/** HIGH-6 (T-6): catatan disclosure filter batal/retur, tepat di bawah ringkasan. */
export function CatatanFilterBatalRetur({ status }) {
  const catatan = catatanFilterBatalRetur(status);
  if (!catatan) return null;
  const peringatan = catatan.level === 'peringatan';
  return (
    <p
      className={`flex items-start gap-1.5 text-[11px] font-sans leading-relaxed ${
        peringatan ? 'text-accent-amber' : 'text-muted'
      }`}
    >
      {peringatan
        ? <AlertTriangle size={12} className="shrink-0 mt-0.5" />
        : <Info size={12} className="shrink-0 mt-0.5" />}
      <span>{catatan.teks}</span>
    </p>
  );
}

/** Bar konteks presentasi: gema filter + echo modifikasi + disclosure column drift + footnote rumus (P5, MEDIUM-4/T-13). */
export function KonteksPresentasi({ konteks }) {
  if (!konteks) return null;
  const rumus = Array.isArray(konteks.catatan_rumus) ? konteks.catatan_rumus : [];
  const transparency = barisTransparency(konteks);
  if (!konteks.gema_filter && rumus.length === 0 && transparency.length === 0) return null;
  return (
    <div className="px-3 py-2 bg-surface-card/60 border border-hairline rounded-md text-[11px] font-sans text-body space-y-1 shadow-kartu">
      {konteks.gema_filter && (
        <p className="flex items-center gap-1.5">
          <Compass size={12} className="text-primary shrink-0" />
          <span>Data: <span className="font-medium text-ink">{konteks.gema_filter}</span></span>
        </p>
      )}
      {transparency.map((baris, i) => {
        const peringatan = baris.level === 'peringatan';
        return (
          <p
            key={`${baris.jenis}-${i}`}
            className={`flex items-start gap-1.5 ${peringatan ? 'text-accent-amber' : 'text-muted'}`}
          >
            {peringatan
              ? <AlertTriangle size={12} className="shrink-0 mt-0.5" />
              : <ArrowUpDown size={12} className="text-primary shrink-0 mt-0.5" />}
            <span>
              {peringatan ? 'Perhatian: ' : 'Penyesuaian: '}
              <span className={peringatan ? 'font-medium' : 'text-ink'}>{baris.teks}</span>
            </span>
          </p>
        );
      })}
      {rumus.map((r, i) => (
        <p key={i} className="flex items-start gap-1.5 text-muted">
          <Lightbulb size={12} className="text-accent-amber shrink-0 mt-0.5" />
          <span>Rumus: {r}</span>
        </p>
      ))}
    </div>
  );
}
