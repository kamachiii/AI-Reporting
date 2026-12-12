import { ChevronDown } from 'lucide-react';
import { formatManualCosts } from '../../../utils/aiUsage';
import { dashboardNumber as number, dashboardTokenParts } from '../../../utils/adminDashboard';

const WARNA = ['var(--color-muted)', 'var(--color-chart-sage)', 'var(--color-chart-stone)'];

// Rincian input dan cache, dilipat di dalam kartu Pemakaian token supaya token tidak tampil di tiga tempat.
export default function KomposisiToken({ summary, costs, cakupan }) {
  const parts = dashboardTokenParts(summary);
  const unpriced = costs.reduce((sum, row) => sum + Number(row.unpriced_calls || 0), 0);
  const knownCacheCalls = costs.reduce((sum, row) => sum + Number(row.cache_priced_calls || 0), 0);
  const hemat = costs.filter((row) => row.currency && row.saved_cost != null && row.cache_priced_calls > 0).map((row) => ({ ...row, estimated_cost: row.saved_cost }));
  return (
    <details className="group mt-4 border-t border-hairline-soft pt-3">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 text-xs font-medium text-body hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 [&::-webkit-details-marker]:hidden">
        <ChevronDown size={14} aria-hidden="true" className="-rotate-90 text-muted transition-transform group-open:rotate-0" />
        Rincian input, cache, dan output
      </summary>
      <div className="mt-3 space-y-3 text-xs">
        <p className="leading-relaxed text-muted">Cache dihitung di dalam input, bukan ditambahkan ke total token.</p>
        {summary.input_tokens > 0 && (
          <div className="flex h-2 gap-0.5 overflow-hidden rounded-sm" aria-hidden="true">
            {parts.filter((part) => part.value > 0).map((part) => <span key={part.name} className="min-w-1" style={{ flexGrow: part.value, backgroundColor: WARNA[parts.indexOf(part)] }} />)}
          </div>
        )}
        <dl className="space-y-2">
          {parts.map((part, indeks) => (
            <div key={part.name} className="flex items-center justify-between gap-3">
              <dt className="inline-flex items-center gap-2 text-body"><span className="h-2 w-2 rounded-full" style={{ backgroundColor: WARNA[indeks] }} aria-hidden="true" />{part.name}</dt>
              <dd className="tabular-nums text-ink">{number(part.value)}</dd>
            </div>
          ))}
          <div className="flex justify-between gap-3 border-t border-hairline-soft pt-2">
            <dt className="text-body">Output terdata</dt>
            <dd className="tabular-nums text-ink">{number(summary.output_tokens)}</dd>
          </div>
        </dl>
        {!cakupan && (
          <p className="text-body">
            Hemat dari cache: <span className="font-medium tabular-nums text-ink" title={formatManualCosts(hemat) ? `Persis: ${formatManualCosts(hemat)}` : undefined}>{formatManualCosts(hemat, { ringkas: true }) || 'belum dapat dihitung'}</span>
            {summary.calls ? <span className="text-muted">. Dihitung dari {number(knownCacheCalls)} dari {number(summary.calls)} panggilan yang punya bukti cache dan tarif.</span> : null}
          </p>
        )}
        <ul className="list-disc space-y-1 pl-4 leading-relaxed text-muted marker:text-hairline">
          <li>{number(summary.cache_unknown_calls)} panggilan tanpa rincian cache dan {number(summary.unknown_calls)} tanpa total token dari provider.</li>
          {!cakupan && <li>{number(unpriced)} panggilan belum punya estimasi biaya; {number(summary.cache_fallback_calls)} memakai tarif input biasa karena tarif cache belum diisi; {number(summary.legacy_calls)} memakai perhitungan lama.</li>}
          {!cakupan && costs.filter((row) => Number(row.extra_cache_cost) > 0).map((row) => (
            <li key={row.currency} className="text-warning">Tarif cache lebih mahal: tambahan {formatManualCosts([{ currency: row.currency, estimated_cost: row.extra_cache_cost }])}.</li>
          ))}
        </ul>
      </div>
    </details>
  );
}
