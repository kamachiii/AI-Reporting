import { Loader2 } from 'lucide-react';
import { labelDurasi, teksKemajuan } from '../../../utils/evaluasi';

// Wilayah aria-live di bawah bilah atas: kemajuan run yang berjalan dan galat run.
// Props: berjalan, dipantau (run yang dipantau atau null), kemajuanRun, detik, galatRun.
export default function StatusRunEvaluasi({ berjalan, dipantau, kemajuanRun, detik, galatRun }) {
  return (
    <div aria-live="polite">
      {berjalan && (
        <p role="status" className="flex items-center gap-3 rounded-lg border border-hairline bg-surface px-4 py-3 text-sm text-body">
          <Loader2 size={16} className="animate-spin text-primary" aria-hidden="true" />
          <span>
            {dipantau ? (
              <>
                Evaluasi berjalan: <span className="font-mono tabular-nums">{teksKemajuan(kemajuanRun)}</span>,{' '}
                <span className="font-mono tabular-nums">{labelDurasi(detik)}</span>. Run tetap berjalan di server
                bila halaman ini ditutup; kasus yang selesai langsung tersimpan.
              </>
            ) : 'Memulai evaluasi…'}
          </span>
        </p>
      )}
      {galatRun && (
        <p role="alert" className="max-w-3xl rounded-md border border-error/20 bg-error/5 px-4 py-3 text-sm text-ink text-pretty">{galatRun}</p>
      )}
    </div>
  );
}
