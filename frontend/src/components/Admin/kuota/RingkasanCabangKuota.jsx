import { AlertTriangle, RotateCcw } from 'lucide-react';
import AngkaPemakaian from './AngkaPemakaian';
import { PERIOD_LABELS, dateText, numberText } from '../../../utils/aiQuotaTampil';

// Seksi "Ringkasan" detail cabang: periode, tiga angka pemakaian, catatan biaya belum lengkap, pesan hasil aksi,
// dan tombol mulai jendela baru. Props: tenant, message ({ type, text } | null), saving, resetting, onMulaiReset.
export default function RingkasanCabangKuota({ tenant, message, saving, resetting, onMulaiReset }) {
  const cycleUnknown = Number(tenant?.cycle_unknown_cost_calls || 0);
  const monthUnknown = Number(tenant?.monthly_unknown_cost_calls || 0);
  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h3 className="font-serif text-lg text-ink">Pemakaian AI</h3>
          <p className="mt-1 text-sm text-muted">Periode {PERIOD_LABELS[tenant.quota_period] || 'harian'} · reset pukul {tenant.quota_reset_time || '00:00'} ({tenant.quota_timezone || 'Asia/Jakarta'})</p>
        </div>
        <p className="text-xs text-muted">Jendela: {dateText(tenant.quota_window_start, tenant.quota_timezone)} – {dateText(tenant.quota_window_end, tenant.quota_timezone)}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <AngkaPemakaian label="Token pada periode ini" used={tenant.tokens_used} remaining={tenant.tokens_remaining} limit={tenant.daily_token_quota} unlimited={tenant.daily_token_quota == null} />
        <AngkaPemakaian label="Biaya pada periode ini" used={tenant.cycle_cost_usd} remaining={tenant.cycle_cost_remaining_usd} limit={tenant.daily_cost_quota_usd} currency unlimited={tenant.daily_cost_quota_usd == null} />
        <AngkaPemakaian label="Biaya bulan ini" used={tenant.monthly_cost_usd} remaining={tenant.monthly_cost_remaining_usd} limit={tenant.monthly_cost_quota_usd} currency unlimited={tenant.monthly_cost_quota_usd == null} />
      </div>
      {(cycleUnknown > 0 || monthUnknown > 0) && <div role="note" className="flex gap-2 rounded-md border border-warning/40 bg-warning/10 px-3 py-2.5 text-sm text-body">
        <AlertTriangle size={17} aria-hidden="true" className="mt-0.5 shrink-0 text-ink" />
        <p>Perkiraan biaya belum lengkap. {cycleUnknown > 0 && <>{numberText(cycleUnknown)} panggilan pada periode ini</>}{cycleUnknown > 0 && monthUnknown > 0 && ' dan '}{monthUnknown > 0 && <>{numberText(monthUnknown)} panggilan bulan ini</>} belum memiliki biaya terhitung.</p>
      </div>}
      {message && <p role={message.type === 'error' ? 'alert' : 'status'} aria-live="polite" className={`rounded-md border px-3 py-2.5 text-sm ${message.type === 'error' ? 'border-error/30 bg-error/5 text-ink' : 'border-success/30 bg-success/10 text-ink'}`}>{message.text}</p>}
      <div className="flex flex-col gap-3 border-t border-hairline pt-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs text-muted">{tenant.quota_manual_reset_at
          ? `Reset manual terakhir: ${dateText(tenant.quota_manual_reset_at, tenant.quota_timezone)}`
          : 'Jendela belum pernah direset manual.'}</p>
        <button type="button" onClick={onMulaiReset} disabled={saving || resetting} className="inline-flex min-h-11 items-center justify-center gap-2 self-start rounded-md border border-hairline px-4 py-2 text-sm font-medium text-body transition-colors hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-60 sm:self-auto">
          <RotateCcw size={16} aria-hidden="true" />Mulai jendela baru
        </button>
      </div>
    </div>
  );
}
