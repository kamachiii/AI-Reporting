import { Link } from 'react-router-dom';
import { STATE_LABELS, dateText, numberText, stateTone } from '../../../utils/aiQuotaTampil';

function StatusPill({ children, tone = 'neutral' }) {
  const tones = {
    neutral: 'border-hairline bg-surface-soft text-body',
    positive: 'border-success/30 bg-success/10 text-ink',
    warning: 'border-warning/40 bg-warning/10 text-ink',
    negative: 'border-error/30 bg-error/10 text-ink',
  };
  return <span className={`inline-flex min-h-8 items-center rounded-md border px-2.5 py-1 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

// Kepala detail satu cabang: nama, status langganan AI, status pemetaan, dan pemberitahuan masa tenggang/blokir.
// Props: tenant (rekaman cabang), localTimezone (zona perangkat admin untuk teks tanggal).
export default function KepalaCabangKuota({ tenant, localTimezone }) {
  const state = tenant?.subscription_state || 'active';
  const mappingIsActive = tenant?.is_active ?? true;
  return (
    <section aria-labelledby="selected-branch-title" className="rounded-xl border border-hairline bg-surface p-4 sm:p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-medium text-muted">{tenant.company_name || 'Perusahaan tidak diketahui'} · {tenant.branch_code}</p>
          <h3 id="selected-branch-title" className="mt-1 wrap-break-word font-serif text-xl text-ink">{tenant.branch_name || tenant.branch_code}</h3>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill tone={stateTone(state)}>AI: {STATE_LABELS[state] || state}</StatusPill>
          <StatusPill tone={mappingIsActive ? 'positive' : 'negative'}>Pemetaan: {mappingIsActive ? 'Aktif' : 'Dijeda'}</StatusPill>
          <Link to="/admin/ai-config" className="inline-flex min-h-10 items-center rounded-md px-2 text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">Provider & model</Link>
        </div>
      </div>
      {state === 'grace' && <p role="status" className="mt-4 rounded-md border border-warning/40 bg-warning/10 px-3 py-2.5 text-sm text-body">Akses AI masih aktif selama masa tenggang, sampai {dateText(tenant.subscription_ends_at, localTimezone)} ditambah {numberText(tenant.subscription_grace_days)} hari.</p>}
      {['expired', 'suspended', 'scheduled'].includes(state) && <p role="status" className="mt-4 rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-sm text-body">Permintaan AI baru diblokir sampai status langganan diperbarui. Riwayat dan fitur non-AI tetap tersedia.</p>}
    </section>
  );
}
