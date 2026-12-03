import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../../services/api';

const PAGE_SIZE = 100;
const FILTERS = [
  ['open', 'Belum ditangani'],
  ['acknowledged', 'Sedang ditangani'],
  ['resolved', 'Selesai'],
  ['all', 'Semua'],
];
const STATUS_LABELS = { open: 'Belum ditangani', acknowledged: 'Sedang ditangani', resolved: 'Selesai' };
const dateLabel = value => value ? new Intl.DateTimeFormat('id-ID', {
  timeZone: 'Asia/Jakarta', dateStyle: 'medium', timeStyle: 'short',
}).format(new Date(value)) : 'Belum tercatat';

export default function ErrorCenterTab() {
  const navigate = useNavigate();
  const [filter, setFilter] = useState('open');
  const [offset, setOffset] = useState(0);
  const [version, setVersion] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);

  useEffect(() => {
    let disposed = false;
    let timer;
    let controller;
    let firstLoad = true;
    const load = async () => {
      if (document.visibilityState === 'visible') {
        controller = new AbortController();
        if (firstLoad) setLoading(true);
        try {
          const response = await api.getErrorIncidents({ status: filter, limit: PAGE_SIZE, offset }, controller.signal);
          if (!Array.isArray(response?.data) || !Number.isFinite(response.total)) {
            throw new Error('Respons pusat error tidak valid.');
          }
          if (!disposed) {
            if (offset > 0 && response.data.length === 0) {
              setOffset(Math.max(0, Math.ceil(response.total / PAGE_SIZE - 1) * PAGE_SIZE));
              return;
            }
            setData(response);
            setError('');
          }
        } catch {
          if (!disposed && !controller.signal.aborted) {
            setError('Pusat error belum berhasil dimuat. Periksa koneksi, lalu coba lagi.');
          }
        } finally {
          firstLoad = false;
          if (!disposed) setLoading(false);
        }
      }
      if (!disposed) timer = window.setTimeout(load, 15000);
    };
    load();
    return () => {
      disposed = true;
      window.clearTimeout(timer);
      controller?.abort();
    };
  }, [filter, offset, version]);

  const updateStatus = async (incident, status) => {
    setBusyId(incident.id);
    setError('');
    try {
      await api.updateErrorIncidentStatus(incident.id, status);
      setVersion(value => value + 1);
    } catch {
      setError('Status insiden belum berhasil diperbarui. Coba lagi.');
    } finally {
      setBusyId(null);
    }
  };

  const openAudit = id => navigate(`/admin/audit-log?period=all&log_id=${encodeURIComponent(id)}`);

  return <section className="space-y-5" aria-labelledby="error-center-title">
    <div className="flex flex-wrap items-end justify-between gap-3 border-b border-hairline pb-4">
      <div className="max-w-2xl">
        <h3 id="error-center-title" className="font-serif text-xl text-ink">Pantau kegagalan aplikasi</h3>
        <p className="mt-1 text-sm leading-relaxed text-muted">Insiden dikelompokkan agar kejadian berulang terlihat tanpa membuka detail sensitif di daftar ini.</p>
      </div>
      <button type="button" onClick={() => setVersion(value => value + 1)} disabled={loading}
        className="min-h-11 rounded-md border border-hairline bg-surface px-4 py-2 text-sm font-medium text-body transition-colors hover:bg-surface-soft disabled:opacity-60 focus-visible:ring-2 focus-visible:ring-primary/40">
        Muat ulang
      </button>
    </div>

    <div className="flex flex-wrap gap-2" role="group" aria-label="Filter status insiden">
      {FILTERS.map(([value, label]) => <button key={value} type="button" aria-pressed={filter === value}
        onClick={() => { setOffset(0); setFilter(value); }}
        className={`min-h-11 rounded-md border px-3 py-2 text-sm transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${filter === value ? 'border-primary/40 bg-primary/10 text-primary-active' : 'border-hairline bg-surface text-body hover:bg-surface-soft'}`}>
        {label}
      </button>)}
    </div>

    {error && <div role="alert" className="rounded-md border border-error/40 bg-surface px-4 py-3 text-sm text-body">
      <p>{error}</p><button type="button" onClick={() => setVersion(value => value + 1)} className="mt-2 min-h-11 text-sm font-medium text-primary-active underline underline-offset-2 focus-visible:ring-2 focus-visible:ring-primary/40">Coba lagi</button>
    </div>}

    {loading && !data ? <p role="status" aria-live="polite" className="py-8 text-center text-sm text-muted">Memuat insiden…</p> : null}
    {!loading && !data && !error ? <p role="status" className="py-8 text-center text-sm text-muted">Pusat error belum memiliki data.</p> : null}
    {data && data.data.length === 0 && !error ? <div className="rounded-md border border-dashed border-hairline bg-surface px-5 py-10 text-center">
      <p className="font-medium text-ink">Tidak ada insiden {filter === 'open' ? 'yang menunggu penanganan' : 'pada status ini'}.</p>
      <p className="mt-1 text-sm text-muted">Kegagalan baru yang tercatat akan muncul di sini.</p>
    </div> : null}

    {data?.data.length > 0 && <div className="divide-y divide-hairline border-y border-hairline">
      {data.data.map(incident => <article key={incident.id} className="grid min-w-0 gap-4 py-5 md:grid-cols-[minmax(0,1fr)_auto] md:items-start">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h4 className="font-medium text-ink">{incident.summary}</h4>
            <span className="text-xs text-muted">{STATUS_LABELS[incident.status] || incident.status}</span>
          </div>
          <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 text-xs sm:grid-cols-3">
            <div><dt className="text-muted">Cabang</dt><dd className="mt-1 break-words font-medium">{incident.branch_code || 'Global'}</dd></div>
            <div><dt className="text-muted">Role terdampak</dt><dd className="mt-1 break-words font-medium">{incident.role || 'Tidak diketahui'}</dd></div>
            <div><dt className="text-muted">Kode sebab</dt><dd className="mt-1 break-words font-mono">{incident.reason_code || incident.code}</dd></div>
            <div><dt className="text-muted">Kejadian tercatat</dt><dd className="mt-1 font-mono tabular-nums">{Number(incident.occurrence_count).toLocaleString('id-ID')} kali</dd></div>
            <div><dt className="text-muted">Terakhir terjadi</dt><dd className="mt-1 font-mono tabular-nums">{dateLabel(incident.last_seen_at)}</dd></div>
          </dl>
        </div>
        <div className="flex flex-wrap gap-2 md:justify-end">
          {incident.status === 'open' && <button type="button" disabled={busyId === incident.id} onClick={() => updateStatus(incident, 'acknowledged')}
            className="min-h-11 rounded-md border border-hairline bg-surface px-3 py-2 text-xs font-medium text-body hover:bg-surface-soft disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary/40">Tandai ditangani</button>}
          {incident.status !== 'resolved' && <button type="button" disabled={busyId === incident.id} onClick={() => updateStatus(incident, 'resolved')}
            className="min-h-11 rounded-md bg-primary px-3 py-2 text-xs font-medium text-on-primary hover:bg-primary-active disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary/40">Selesaikan</button>}
          {incident.status === 'resolved' && <button type="button" disabled={busyId === incident.id} onClick={() => updateStatus(incident, 'open')}
            className="min-h-11 rounded-md border border-hairline bg-surface px-3 py-2 text-xs font-medium text-body hover:bg-surface-soft disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary/40">Buka kembali</button>}
          {incident.last_audit_id && <button type="button" onClick={() => openAudit(incident.last_audit_id)}
            className="min-h-11 rounded-md border border-hairline bg-surface px-3 py-2 text-xs font-medium text-primary-active hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40">Buka log audit</button>}
        </div>
      </article>)}
    </div>}
    {data && <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted" aria-live="polite">
      <p>Menampilkan {data.total === 0 ? 0 : offset + 1}–{Math.min(offset + PAGE_SIZE, data.total)} dari {data.total.toLocaleString('id-ID')} insiden. Diperbarui otomatis setiap 15 detik.</p>
      {data.total > PAGE_SIZE && <div className="flex gap-2">
        <button type="button" disabled={offset === 0} onClick={() => setOffset(value => Math.max(0, value - PAGE_SIZE))}
          className="min-h-11 rounded-md border border-hairline bg-surface px-3 py-2 font-medium text-body hover:bg-surface-soft disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary/40">Sebelumnya</button>
        <button type="button" disabled={offset + PAGE_SIZE >= data.total} onClick={() => setOffset(value => value + PAGE_SIZE)}
          className="min-h-11 rounded-md border border-hairline bg-surface px-3 py-2 font-medium text-body hover:bg-surface-soft disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary/40">Berikutnya</button>
      </div>}
    </div>}
  </section>;
}
