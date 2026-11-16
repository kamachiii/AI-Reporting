import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, RotateCcw, Search } from 'lucide-react';
import { api } from '../../services/api';
import ResourceError from './common/ResourceError';
import { buildQuotaPayload, createQuotaDraft } from '../../utils/aiQuotaForm';
import { formatQuotaUSD } from '../../utils/aiQuotaFormat';

const EMPTY = [];
const PERIOD_LABELS = { daily: 'Harian', weekly: 'Mingguan', monthly: 'Bulanan' };
const STATE_LABELS = {
  active: 'Aktif',
  grace: 'Masa tenggang',
  expired: 'Berakhir',
  suspended: 'Ditangguhkan',
  scheduled: 'Terjadwal',
};
const QUOTA_FIELDS = [
  'daily_token_quota', 'daily_cost_quota_usd', 'monthly_cost_quota_usd',
  'quota_period', 'quota_reset_time', 'quota_timezone',
];
const SUBSCRIPTION_FIELDS = [
  'subscription_starts_at', 'subscription_ends_at',
  'subscription_grace_days', 'subscription_suspended',
];
const SECTIONS = [
  { id: 'overview', label: 'Ringkasan' },
  { id: 'quota', label: 'Kuota & reset' },
  { id: 'subscription', label: 'Langganan AI' },
];

function errorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map(item => item.msg).filter(Boolean).join(' ');
  return fallback;
}

function numberText(value) {
  if (value === null || value === undefined || value === '') return 'Belum tersedia';
  const text = String(value).trim();
  if (/^-?\d+$/.test(text)) return new Intl.NumberFormat('id-ID').format(BigInt(text));
  const number = Number(text);
  return Number.isFinite(number) ? new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 }).format(number) : 'Belum tersedia';
}

function dateText(value, timezone, emptyLabel = 'Tidak ditetapkan') {
  if (!value) return emptyLabel;
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return 'Tanggal tidak valid';
  try {
    return new Intl.DateTimeFormat('id-ID', {
      timeZone: timezone || 'Asia/Jakarta',
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(date);
  } catch {
    return new Intl.DateTimeFormat('id-ID', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
  }
}

function StatusPill({ children, tone = 'neutral' }) {
  const tones = {
    neutral: 'border-hairline bg-surface-soft text-body',
    positive: 'border-success/30 bg-success/10 text-ink',
    warning: 'border-warning/40 bg-warning/10 text-ink',
    negative: 'border-error/30 bg-error/10 text-ink',
  };
  return <span className={`inline-flex min-h-8 items-center rounded-md border px-2.5 py-1 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

function stateTone(state) {
  if (state === 'active') return 'positive';
  if (state === 'grace' || state === 'scheduled') return 'warning';
  if (state === 'expired' || state === 'suspended') return 'negative';
  return 'neutral';
}

function TenantChoices({ tenants, selectedBranch, filteredTenants, search, onSearch, onSelect, id }) {
  return (
    <>
      <label className="block min-w-0" htmlFor={id}>
        <span className="mb-1.5 block text-sm font-medium text-body">Cari cabang</span>
        <span className="relative block">
          <Search size={16} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input id={id} type="search" value={search} onChange={event => onSearch(event.target.value)} placeholder="Nama cabang, perusahaan, atau kode" className="min-h-11 w-full rounded-md border border-hairline bg-white py-2 pl-9 pr-3 text-sm text-ink placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
        </span>
      </label>
      <ul aria-label="Daftar cabang" className="mt-3 max-h-[58vh] space-y-1 overflow-y-auto pr-1 xl:max-h-[calc(100vh-19rem)]">
        {filteredTenants.map(tenant => {
          const selected = tenant.branch_code === selectedBranch;
          const state = tenant.subscription_state || 'active';
          return (
            <li key={tenant.branch_code}>
              <button type="button" aria-pressed={selected} onClick={() => onSelect(tenant.branch_code)} className={`w-full rounded-md border px-3 py-2.5 text-left transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${selected ? 'border-primary/40 bg-primary/5' : 'border-transparent hover:border-hairline hover:bg-surface-soft'}`}>
                <span className="block wrap-break-word text-sm font-medium leading-snug text-ink">{tenant.branch_name || tenant.branch_code}</span>
                <span className="mt-1 block wrap-break-word text-xs leading-snug text-muted">{tenant.company_name || 'Perusahaan tidak diketahui'}</span>
                <span className="mt-0.5 block font-mono text-[11px] tabular-nums text-muted">{tenant.branch_code}</span>
                <span className={`mt-1.5 inline-flex items-center gap-1.5 text-xs ${state === 'active' ? 'text-success' : state === 'grace' || state === 'scheduled' ? 'text-warning' : 'text-error'}`}>
                  <span aria-hidden="true" className={`size-1.5 rounded-full ${state === 'active' ? 'bg-success' : state === 'grace' || state === 'scheduled' ? 'bg-warning' : 'bg-error'}`} />
                  {STATE_LABELS[state] || state}
                </span>
              </button>
            </li>
          );
        })}
        {filteredTenants.length === 0 && <li className="px-3 py-4 text-sm text-muted">Tidak ada cabang yang cocok.</li>}
        {tenants.length === 0 && <li className="px-3 py-4 text-sm text-muted">Belum ada cabang.</li>}
      </ul>
    </>
  );
}

function UsageFigure({ label, used, remaining, limit, currency = false, unlimited = false }) {
  const format = currency ? formatQuotaUSD : numberText;
  const remainingText = unlimited ? 'Tanpa batas' : format(remaining);
  const usedNumber = Number(used || 0);
  const limitNumber = Number(limit);
  const percentage = Number.isFinite(limitNumber) && limitNumber > 0
    ? Math.min(100, Math.max(0, usedNumber / limitNumber * 100))
    : null;
  const thresholdLabel = percentage >= 100 ? 'Batas tercapai'
    : percentage >= 95 ? 'Hampir habis'
      : percentage >= 80 ? 'Mendekati batas'
        : null;
  return (
    <div className="min-w-0 rounded-md border border-hairline bg-white p-4">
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

export default function AIQuotasPage() {
  const [tenants, setTenants] = useState(EMPTY);
  const [selectedBranch, setSelectedBranch] = useState('');
  const [search, setSearch] = useState('');
  const [draftState, setDraftState] = useState({ branchCode: '', values: createQuotaDraft() });
  const [section, setSection] = useState('overview');
  const [mobilePickerOpen, setMobilePickerOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [message, setMessage] = useState(null);
  const [formError, setFormError] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);
  const dialogRef = useRef(null);

  const selectedTenant = tenants.find(tenant => tenant.branch_code === selectedBranch) || null;
  const draft = selectedTenant && draftState.branchCode === selectedTenant.branch_code
    ? draftState.values
    : createQuotaDraft(selectedTenant || {});
  const filteredTenants = useMemo(() => {
    const query = search.trim().toLocaleLowerCase('id-ID');
    if (!query) return tenants;
    return tenants.filter(tenant => [tenant.branch_name, tenant.company_name, tenant.branch_code]
      .some(value => String(value || '').toLocaleLowerCase('id-ID').includes(query)));
  }, [search, tenants]);
  const localTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'zona waktu perangkat';

  useEffect(() => {
    const controller = new AbortController();
    async function loadTenants() {
      try {
        const response = await api.getAIQuotas(controller.signal);
        if (!response || !Array.isArray(response.tenants)) {
          throw new Error('Respons daftar kuota tidak sesuai kontrak: daftar cabang tidak tersedia.');
        }
        const records = response.tenants;
        if (controller.signal.aborted) return;
        setTenants(records);
        setSelectedBranch(current => records.some(tenant => tenant.branch_code === current)
          ? current
          : records[0]?.branch_code || '');
        setLoadError('');
      } catch (error) {
        if (controller.signal.aborted || error.name === 'AbortError' || error.code === 'ERR_CANCELED') return;
        setLoadError(errorMessage(error, error.message || 'Daftar cabang gagal dimuat.'));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    loadTenants();
    return () => controller.abort();
  }, [reloadKey]);

  const reloadTenants = () => {
    setLoading(true);
    setLoadError('');
    setReloadKey(current => current + 1);
  };

  useEffect(() => {
    if (!selectedBranch) return;
    const revealSelectedBranch = () => {
      document.querySelectorAll('[aria-label="Daftar cabang"]').forEach(list => {
        if (!list.clientHeight) return;
        const selected = list.querySelector('button[aria-pressed="true"]');
        if (!selected) return;
        const listBounds = list.getBoundingClientRect();
        const selectedBounds = selected.getBoundingClientRect();
        const adjustment = selectedBounds.top < listBounds.top
          ? selectedBounds.top - listBounds.top
          : selectedBounds.bottom > listBounds.bottom
            ? selectedBounds.bottom - listBounds.bottom
            : 0;
        if (adjustment) list.scrollTop += adjustment;
      });
    };
    revealSelectedBranch();
    window.addEventListener('resize', revealSelectedBranch);
    return () => window.removeEventListener('resize', revealSelectedBranch);
  }, [selectedBranch, search, tenants.length, mobilePickerOpen]);

  // Dialog bawaan browser hilang seketika saat close(). Saat ditutup, kelas
  // .dialog-keluar dipasang lebih dulu dan penutupan sebenarnya ditunda selama
  // durasi animasinya, supaya panelnya sempat memudar.
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    if (confirmReset) {
      dialog.classList.remove('dialog-keluar');
      if (!dialog.open) dialog.showModal();
      return undefined;
    }
    if (!dialog.open) return undefined;
    dialog.classList.add('dialog-keluar');
    const jeda = window.setTimeout(() => {
      dialog.classList.remove('dialog-keluar');
      if (dialog.open) dialog.close();
    }, 180);
    return () => window.clearTimeout(jeda);
  }, [confirmReset]);

  const selectTenant = branchCode => {
    const tenant = tenants.find(item => item.branch_code === branchCode);
    setSelectedBranch(branchCode);
    setDraftState({ branchCode, values: createQuotaDraft(tenant || {}) });
    setSection('overview');
    setMobilePickerOpen(false);
    setFormError('');
    setMessage(null);
  };

  const setField = (field, value) => {
    setDraftState(current => {
      const values = current.branchCode === selectedTenant?.branch_code
        ? current.values
        : createQuotaDraft(selectedTenant || {});
      return { branchCode: selectedTenant?.branch_code || '', values: { ...values, [field]: value } };
    });
    setFormError('');
    setMessage(null);
  };

  const handleSave = async event => {
    event.preventDefault();
    if (!selectedTenant) return;
    setFormError('');
    setMessage(null);
    let payload;
    try {
      const fields = section === 'quota' ? QUOTA_FIELDS : SUBSCRIPTION_FIELDS;
      const sectionDraft = section === 'quota'
        ? { ...createQuotaDraft(), dailyTokenQuota: draft.dailyTokenQuota, cycleCostQuota: draft.cycleCostQuota, monthlyCostQuota: draft.monthlyCostQuota, period: draft.period, resetTime: draft.resetTime, timezone: draft.timezone }
        : { ...createQuotaDraft(), startsAt: draft.startsAt, endsAt: draft.endsAt, graceDays: draft.graceDays, suspended: draft.suspended };
      const completePayload = buildQuotaPayload(sectionDraft);
      payload = Object.fromEntries(fields.map(field => [field, completePayload[field]]));
    } catch (error) {
      setFormError(error.message);
      return;
    }

    setSaving(true);
    try {
      await api.updateAIQuota(selectedTenant.branch_code, payload);
      const savedLabel = section === 'quota' ? 'Kuota dan jadwal reset' : 'Masa langganan AI';
      setMessage({ type: 'success', text: `${savedLabel} untuk ${selectedTenant.branch_name || selectedTenant.branch_code} berhasil disimpan.` });
      reloadTenants();
    } catch (error) {
      setFormError(errorMessage(error, 'Pengaturan belum tersimpan. Periksa nilai dan coba lagi.'));
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    if (!selectedTenant) return;
    setResetting(true);
    setMessage(null);
    try {
      await api.resetAIQuota(selectedTenant.branch_code);
      setConfirmReset(false);
      setMessage({ type: 'success', text: 'Jendela pemakaian baru dimulai. Riwayat pemakaian tetap tersimpan.' });
      reloadTenants();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessage(error, 'Jendela kuota tidak berhasil direset. Riwayat tidak diubah.') });
    } finally {
      setResetting(false);
    }
  };

  if (loading && tenants.length === 0) {
    return <div role="status" aria-live="polite" className="py-10 text-center text-sm text-muted">Memuat data cabang…</div>;
  }

  if (loadError && tenants.length === 0) {
    return <ResourceError title="Data kuota belum dapat dimuat" description={loadError} onRetry={reloadTenants} busy={loading} />;
  }

  if (tenants.length === 0) {
    return <section className="rounded-lg border border-dashed border-hairline bg-white px-5 py-10 text-center">
      <h3 className="font-serif text-xl text-ink">Belum ada cabang</h3>
      <p className="mt-2 text-sm text-muted">Cabang yang dapat diatur akan muncul di sini.</p>
      {loadError && <p role="alert" className="mt-4 text-sm text-error">{loadError}</p>}
      <button type="button" onClick={reloadTenants} disabled={loading} className="mt-4 min-h-11 rounded-md border border-hairline px-4 py-2 text-sm font-medium text-ink hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">{loading ? 'Memuat…' : 'Muat ulang'}</button>
    </section>;
  }

  const state = selectedTenant?.subscription_state || 'active';
  const mappingIsActive = selectedTenant?.is_active ?? true;
  const cycleUnknown = Number(selectedTenant?.cycle_unknown_cost_calls || 0);
  const monthUnknown = Number(selectedTenant?.monthly_unknown_cost_calls || 0);
  const tabPanelId = `ai-quota-panel-${section}`;
  const tabId = `ai-quota-tab-${section}`;

  const tenantPicker = (id) => (
    <TenantChoices
      id={id}
      tenants={tenants}
      selectedBranch={selectedBranch}
      filteredTenants={filteredTenants}
      search={search}
      onSearch={setSearch}
      onSelect={selectTenant}
    />
  );

  return (
    <div className="space-y-5 xl:grid xl:grid-cols-[17rem_minmax(0,1fr)] xl:items-start xl:gap-5 xl:space-y-0">
      <section aria-label="Pilih cabang" className="hidden rounded-lg border border-hairline bg-white p-4 xl:sticky xl:top-6 xl:block">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h3 className="font-serif text-lg text-ink">Cabang</h3>
          <span className="text-xs tabular-nums text-muted">{tenants.length}</span>
        </div>
        {tenantPicker('tenant-search-desktop')}
      </section>

      <details className="rounded-lg border border-hairline bg-white xl:hidden" open={mobilePickerOpen} onToggle={event => setMobilePickerOpen(event.currentTarget.open)}>
        <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 focus-visible:ring-2 focus-visible:ring-primary/40 [&::-webkit-details-marker]:hidden">
          <span className="min-w-0">
            <span className="block text-xs text-muted">Cabang yang dipilih</span>
            <span className="block truncate text-sm font-medium text-ink">{selectedTenant?.branch_name || 'Pilih cabang'}</span>
          </span>
          <span className="shrink-0 text-xs font-medium text-primary">{mobilePickerOpen ? 'Tutup' : 'Ganti'}</span>
        </summary>
        <div className="border-t border-hairline p-4">
          {tenantPicker('tenant-search-mobile')}
        </div>
      </details>

      {loadError && <ResourceError title="Data pemakaian belum berhasil diperbarui" stale description={loadError} onRetry={reloadTenants} busy={loading} />}

      {selectedTenant ? <div className="min-w-0 space-y-5">
        <section aria-labelledby="selected-branch-title" className="rounded-lg border border-hairline bg-white p-4 sm:p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <p className="text-xs font-medium text-muted">{selectedTenant.company_name || 'Perusahaan tidak diketahui'} · {selectedTenant.branch_code}</p>
              <h3 id="selected-branch-title" className="mt-1 wrap-break-word font-serif text-xl text-ink">{selectedTenant.branch_name || selectedTenant.branch_code}</h3>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill tone={stateTone(state)}>AI: {STATE_LABELS[state] || state}</StatusPill>
              <StatusPill tone={mappingIsActive ? 'positive' : 'negative'}>Pemetaan: {mappingIsActive ? 'Aktif' : 'Dijeda'}</StatusPill>
              <Link to="/admin/ai-config" className="inline-flex min-h-10 items-center rounded-md px-2 text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">Provider & model</Link>
            </div>
          </div>
          {state === 'grace' && <p role="status" className="mt-4 rounded-md border border-warning/40 bg-warning/10 px-3 py-2.5 text-sm text-body">Akses AI masih aktif selama masa tenggang, sampai {dateText(selectedTenant.subscription_ends_at, localTimezone)} ditambah {numberText(selectedTenant.subscription_grace_days)} hari.</p>}
          {['expired', 'suspended', 'scheduled'].includes(state) && <p role="status" className="mt-4 rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-sm text-body">Permintaan AI baru diblokir sampai status langganan diperbarui. Riwayat dan fitur non-AI tetap tersedia.</p>}
        </section>

        <div role="tablist" aria-label="Informasi dan pengaturan cabang" className="flex gap-1 overflow-x-auto border-b border-hairline">
          {SECTIONS.map((item, index) => {
            const selected = item.id === section;
            const moveFocus = nextIndex => {
              const next = SECTIONS[(nextIndex + SECTIONS.length) % SECTIONS.length];
              setSection(next.id);
              setFormError('');
              setMessage(null);
              document.getElementById(`ai-quota-tab-${next.id}`)?.focus();
            };
            return <button key={item.id} id={`ai-quota-tab-${item.id}`} type="button" role="tab" tabIndex={selected ? 0 : -1} aria-selected={selected} aria-controls={`ai-quota-panel-${item.id}`} onClick={() => { setSection(item.id); setFormError(''); setMessage(null); }} onKeyDown={event => {
              if (event.key === 'ArrowRight') { event.preventDefault(); moveFocus(index + 1); }
              else if (event.key === 'ArrowLeft') { event.preventDefault(); moveFocus(index - 1); }
              else if (event.key === 'Home') { event.preventDefault(); moveFocus(0); }
              else if (event.key === 'End') { event.preventDefault(); moveFocus(SECTIONS.length - 1); }
            }} className={`min-h-11 shrink-0 border-b-2 px-3 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 sm:px-4 ${selected ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}>
              {item.label}
            </button>;
          })}
        </div>

        <section id={tabPanelId} role="tabpanel" aria-labelledby={tabId} tabIndex={0} className="min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40">
          {section === 'overview' && <div className="space-y-5">
            <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <h3 className="font-serif text-lg text-ink">Pemakaian AI</h3>
                <p className="mt-1 text-sm text-muted">Periode {PERIOD_LABELS[selectedTenant.quota_period] || 'harian'} · reset pukul {selectedTenant.quota_reset_time || '00:00'} ({selectedTenant.quota_timezone || 'Asia/Jakarta'})</p>
              </div>
              <p className="text-xs text-muted">Jendela: {dateText(selectedTenant.quota_window_start, selectedTenant.quota_timezone)} – {dateText(selectedTenant.quota_window_end, selectedTenant.quota_timezone)}</p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <UsageFigure label="Token pada periode ini" used={selectedTenant.tokens_used} remaining={selectedTenant.tokens_remaining} limit={selectedTenant.daily_token_quota} unlimited={selectedTenant.daily_token_quota == null} />
              <UsageFigure label="Biaya pada periode ini" used={selectedTenant.cycle_cost_usd} remaining={selectedTenant.cycle_cost_remaining_usd} limit={selectedTenant.daily_cost_quota_usd} currency unlimited={selectedTenant.daily_cost_quota_usd == null} />
              <UsageFigure label="Biaya bulan ini" used={selectedTenant.monthly_cost_usd} remaining={selectedTenant.monthly_cost_remaining_usd} limit={selectedTenant.monthly_cost_quota_usd} currency unlimited={selectedTenant.monthly_cost_quota_usd == null} />
            </div>
            {(cycleUnknown > 0 || monthUnknown > 0) && <div role="note" className="flex gap-2 rounded-md border border-warning/40 bg-warning/10 px-3 py-2.5 text-sm text-body">
              <AlertTriangle size={17} aria-hidden="true" className="mt-0.5 shrink-0 text-ink" />
              <p>Perkiraan biaya belum lengkap. {cycleUnknown > 0 && <>{numberText(cycleUnknown)} panggilan pada periode ini</>}{cycleUnknown > 0 && monthUnknown > 0 && ' dan '}{monthUnknown > 0 && <>{numberText(monthUnknown)} panggilan bulan ini</>} belum memiliki biaya terhitung.</p>
            </div>}
            {message && <p role={message.type === 'error' ? 'alert' : 'status'} aria-live="polite" className={`rounded-md border px-3 py-2.5 text-sm ${message.type === 'error' ? 'border-error/30 bg-error/5 text-ink' : 'border-success/30 bg-success/10 text-ink'}`}>{message.text}</p>}
            <div className="flex flex-col gap-3 border-t border-hairline pt-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-muted">{selectedTenant.quota_manual_reset_at
                ? `Reset manual terakhir: ${dateText(selectedTenant.quota_manual_reset_at, selectedTenant.quota_timezone)}`
                : 'Jendela belum pernah direset manual.'}</p>
              <button type="button" onClick={() => { setMessage(null); setConfirmReset(true); }} disabled={saving || resetting} className="inline-flex min-h-11 items-center justify-center gap-2 self-start rounded-md border border-hairline px-4 py-2 text-sm font-medium text-body transition-colors hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-60 sm:self-auto">
                <RotateCcw size={16} aria-hidden="true" />Mulai jendela baru
              </button>
            </div>
          </div>}

          {section === 'quota' && <form onSubmit={handleSave} className="space-y-5">
            <div>
              <h3 className="font-serif text-lg text-ink">Kuota & jadwal reset</h3>
              <p className="mt-1 text-sm leading-relaxed text-muted">Kosongkan batas yang tidak ingin digunakan. Batas biaya memakai estimasi tarif yang tercatat, bukan tagihan aktual provider.</p>
            </div>
            <fieldset disabled={saving || resetting} className="grid min-w-0 gap-x-5 gap-y-4 sm:grid-cols-2 xl:grid-cols-3">
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Batas token per periode</span>
                <input type="number" inputMode="numeric" min="1000" max="2147483647" step="1" value={draft.dailyTokenQuota} onChange={event => setField('dailyTokenQuota', event.target.value)} placeholder="Tanpa batas token" className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
                <span className="mt-1 block text-xs text-muted">Kosongkan jika tidak ingin membatasi token.</span>
              </label>
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Batas biaya per periode (USD)</span>
                <input type="number" inputMode="decimal" min="0.00000001" step="any" value={draft.cycleCostQuota} onChange={event => setField('cycleCostQuota', event.target.value)} placeholder="Tanpa batas" className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
              </label>
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Batas biaya bulanan (USD)</span>
                <input type="number" inputMode="decimal" min="0.00000001" step="any" value={draft.monthlyCostQuota} onChange={event => setField('monthlyCostQuota', event.target.value)} placeholder="Tanpa batas" className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
              </label>
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Periode kuota token & biaya siklus</span>
                <select value={draft.period} onChange={event => setField('period', event.target.value)} className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 text-sm text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
                  <option value="daily">Harian</option><option value="weekly">Mingguan</option><option value="monthly">Bulanan</option>
                </select>
              </label>
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Jam reset</span>
                <input type="time" step="60" required value={draft.resetTime} onChange={event => setField('resetTime', event.target.value)} className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 font-mono text-sm tabular-nums text-ink focus-visible:ring-2 focus-visible:ring-primary/40" />
              </label>
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Zona waktu reset</span>
                <input type="text" required value={draft.timezone} onChange={event => setField('timezone', event.target.value)} placeholder="Asia/Jakarta" autoComplete="off" spellCheck="false" className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 text-sm text-ink placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
                <span className="mt-1 block text-xs text-muted">Contoh: Asia/Jakarta (WIB).</span>
              </label>
            </fieldset>
            {formError && <p role="alert" className="rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-sm text-ink">{formError}</p>}
            {message && <p role={message.type === 'error' ? 'alert' : 'status'} aria-live="polite" className={`rounded-md border px-3 py-2.5 text-sm ${message.type === 'error' ? 'border-error/30 bg-error/5 text-ink' : 'border-success/30 bg-success/10 text-ink'}`}>{message.text}</p>}
            <div className="flex justify-end border-t border-hairline pt-4">
              <button type="submit" disabled={saving || resetting} className="min-h-11 rounded-md bg-primary-active px-5 py-2 text-sm font-semibold text-on-primary transition-colors hover:brightness-95 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-60">{saving ? 'Menyimpan…' : 'Simpan kuota'}</button>
            </div>
          </form>}

          {section === 'subscription' && <form onSubmit={handleSave} className="space-y-5">
            <div>
              <h3 className="font-serif text-lg text-ink">Masa langganan AI</h3>
              <p className="mt-1 text-sm leading-relaxed text-muted">Pengaturan ini hanya membatasi permintaan AI baru. Riwayat dan fitur non-AI tetap dapat digunakan.</p>
            </div>
            <fieldset disabled={saving || resetting} className="grid min-w-0 gap-x-5 gap-y-4 sm:grid-cols-2 xl:grid-cols-3">
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Mulai pada</span>
                <input type="text" inputMode="text" maxLength={16} autoComplete="off" spellCheck="false" value={draft.startsAt} onChange={event => setField('startsAt', event.target.value)} placeholder="DD/MM/YYYY HH:mm" aria-describedby="subscription-start-hint subscription-timezone-note" className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
                <span id="subscription-start-hint" className="mt-1 block text-xs text-muted">Format DD/MM/YYYY HH:mm. Kosongkan untuk tanpa tanggal mulai.</span>
              </label>
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Berakhir pada</span>
                <input type="text" inputMode="text" maxLength={16} autoComplete="off" spellCheck="false" value={draft.endsAt} onChange={event => setField('endsAt', event.target.value)} placeholder="DD/MM/YYYY HH:mm" aria-describedby="subscription-end-hint subscription-timezone-note" className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
                <span id="subscription-end-hint" className="mt-1 block text-xs text-muted">Format DD/MM/YYYY HH:mm. Kosongkan untuk tanpa tanggal berakhir.</span>
              </label>
              <label className="block min-w-0">
                <span className="mb-1.5 block text-sm font-medium text-body">Masa tenggang (hari)</span>
                <input type="number" min="0" max="30" step="1" required value={draft.graceDays} onChange={event => setField('graceDays', event.target.value)} className="min-h-11 w-full rounded-md border border-hairline bg-white px-3 py-2 font-mono text-sm tabular-nums text-ink focus-visible:ring-2 focus-visible:ring-primary/40" />
                <span className="mt-1 block text-xs text-muted">Akses AI berlanjut selama masa tenggang.</span>
              </label>
            </fieldset>
            <p id="subscription-timezone-note" className="rounded-md border border-hairline bg-surface-soft px-3 py-2.5 text-xs leading-relaxed text-body">Waktu tanggal mengikuti zona perangkat admin: <span className="font-medium text-ink">{localTimezone}</span>.</p>
            <label className="flex min-h-12 items-center gap-3 rounded-md border border-hairline bg-white px-3 py-2.5 text-sm text-body">
              <input type="checkbox" checked={draft.suspended} onChange={event => setField('suspended', event.target.checked)} className="size-4 accent-primary focus-visible:ring-2 focus-visible:ring-primary/40" />
              <span><span className="block font-medium text-ink">Tangguhkan langganan AI</span><span className="mt-0.5 block text-xs text-muted">Menghentikan permintaan AI baru tanpa menonaktifkan fitur aplikasi lainnya.</span></span>
            </label>
            {formError && <p role="alert" className="rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-sm text-ink">{formError}</p>}
            {message && <p role={message.type === 'error' ? 'alert' : 'status'} aria-live="polite" className={`rounded-md border px-3 py-2.5 text-sm ${message.type === 'error' ? 'border-error/30 bg-error/5 text-ink' : 'border-success/30 bg-success/10 text-ink'}`}>{message.text}</p>}
            <div className="flex justify-end border-t border-hairline pt-4">
              <button type="submit" disabled={saving || resetting} className="min-h-11 rounded-md bg-primary-active px-5 py-2 text-sm font-semibold text-on-primary transition-colors hover:brightness-95 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-60">{saving ? 'Menyimpan…' : 'Simpan langganan'}</button>
            </div>
          </form>}
        </section>
      </div> : <section className="rounded-lg border border-dashed border-hairline bg-white px-5 py-10 text-center">
        <h3 className="font-serif text-xl text-ink">Pilih cabang untuk mulai</h3>
        <p className="mt-2 text-sm text-muted">Cari nama cabang, perusahaan, atau kode di daftar cabang.</p>
      </section>}

      {/* Dialognya selalu ter-mount: kalau dilepas kondisional, animasi keluarnya
          tidak pernah sempat berjalan. */}
      <dialog ref={dialogRef} onClose={() => setConfirmReset(false)} aria-labelledby="quota-reset-title" aria-describedby="quota-reset-description" className="dialog-animasi m-auto w-[min(92vw,30rem)] rounded-lg border border-hairline bg-white p-0 text-ink backdrop:bg-ink/40">
        <div className="space-y-4 p-5 sm:p-6">
          <div>
            <h2 id="quota-reset-title" className="font-serif text-xl">Mulai jendela kuota baru?</h2>
            <p id="quota-reset-description" className="mt-2 text-sm leading-relaxed text-muted">Pemakaian sejak sekarang dihitung pada jendela baru untuk {selectedTenant?.branch_name || selectedTenant?.branch_code}. Riwayat pemakaian tidak dihapus.</p>
          </div>
          {message?.type === 'error' && <p role="alert" className="text-sm text-error">{message.text}</p>}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <button type="button" onClick={() => setConfirmReset(false)} disabled={resetting} className="min-h-11 rounded-md border border-muted-soft px-4 py-2 text-sm font-medium hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">Batal</button>
            <button type="button" onClick={handleReset} disabled={resetting} className="min-h-11 rounded-md bg-primary-active px-4 py-2 text-sm font-semibold text-on-primary hover:brightness-95 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">{resetting ? 'Memulai…' : 'Mulai jendela baru'}</button>
          </div>
        </div>
      </dialog>
    </div>
  );
}
