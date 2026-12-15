import { formatQuotaUSD } from '../../../utils/aiQuotaFormat';
import { numberText, pemakaianKuota } from '../../../utils/aiQuotaTampil';

// Kartu satu angka pemakaian (token atau biaya) dengan sisa dan bilah persentase.
// Props: label, used, remaining, limit, currency (format USD), unlimited (tanpa batas).
export default function AngkaPemakaian({ label, used, remaining, limit, currency = false, unlimited = false }) {
  const format = currency ? formatQuotaUSD : numberText;
  const remainingText = unlimited ? 'Tanpa batas' : format(remaining);
  const { percentage, thresholdLabel } = pemakaianKuota(used, limit);
  return (
    <div className="min-w-0 rounded-md border border-hairline bg-surface p-4">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className="mt-2 wrap-break-word font-mono text-lg font-semibold tabular-nums text-ink">{format(used)}</p>
      <p className="mt-1 text-xs text-muted">Tersisa: <span className="font-mono tabular-nums text-body">{remainingText}</span></p>
      {percentage !== null && <>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-surface-soft" role="progressbar" aria-label={`${label} terpakai`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(percentage)} aria-valuetext={`${format(used)} dari ${format(limit)}`}>
          <div className={`h-full ${percentage >= 95 ? 'bg-error' : percentage >= 80 ? 'bg-warning' : 'bg-primary'}`} style={{ width: `${percentage}%` }} />
        </div>
        {thresholdLabel && <p className="mt-1.5 text-xs font-medium text-body">{thresholdLabel} ({Math.round(percentage)}%)</p>}
      </>}
    </div>
  );
}
