import { LABEL_SEJAK_RUN } from '../../../utils/evaluasi';
import { FOKUS } from './umum';

// Kasus gagal dikelompokkan menurut penyebabnya: "9 gagal" tidak memberi arah, tetapi "6 karena
// SQL ditolak verifier" menunjuk ke mana harus melihat.
export default function KelompokGagal({ kelompok }) {
  return (
    <div className="divide-y divide-hairline rounded-md border border-hairline">
      {kelompok.map((g) => (
        <details key={g.label} className="group">
          <summary className={`flex cursor-pointer list-none items-center justify-between gap-3 px-3 py-2.5 text-sm hover:bg-canvas ${FOKUS}`}>
            <span className="min-w-0 truncate text-ink">{g.label}</span>
            <span className="font-mono text-xs tabular-nums text-muted">{g.jumlah} kasus</span>
          </summary>
          <ul className="space-y-2 border-t border-hairline bg-canvas/60 px-3 py-3 text-sm">
            {g.kasus.map((c, i) => (
              <li key={`${c.id}-${i}`} className="min-w-0">
                <p className="text-ink text-pretty">
                  {c.pertanyaan}
                  {c.sejakRun !== 'sama' && (
                    <span className="ml-2 text-xs text-muted" title="Hasil ini milik kasus yang dulu, bukan yang sekarang">({LABEL_SEJAK_RUN[c.sejakRun]})</span>
                  )}
                </p>
                {c.alasan && <p className="text-xs text-muted text-pretty">{c.alasan}</p>}
              </li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}
