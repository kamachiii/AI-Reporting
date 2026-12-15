import { useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import useErrorCenter from './useErrorCenter';
import TombolMuatUlang from './common/TombolMuatUlang';
import { bilahHalaman, kelasPil, tombolSekunderKecil, tombolUtamaKecil } from '../../utils/adminUi';
import { KerangkaPanelDaftar } from './common/KerangkaAdmin';
import { insidenDariParams, judulInsiden, langkahInsiden, RINGKASAN_UMUM, statusInsidenLabel } from '../../utils/errorIncident';
import TeksJeda from './common/TeksJeda';
import KartuDaftar from './common/KartuDaftar';
import LencanaStatus from './common/LencanaStatus';

const PAGE_SIZE = 100;
const FILTERS = [
  ['open', 'Belum ditangani'],
  ['acknowledged', 'Sedang ditangani'],
  ['resolved', 'Selesai'],
  ['all', 'Semua'],
];
const NADA_STATUS = { open: 'bad', acknowledged: 'netral', resolved: 'ok' };
const dateLabel = value => value ? new Intl.DateTimeFormat('id-ID', {
  timeZone: 'Asia/Jakarta', dateStyle: 'medium', timeStyle: 'short',
}).format(new Date(value)) : 'Belum tercatat';

export default function ErrorCenterTab({ halamanTersedia = null }) {
  const navigate = useNavigate();
  const { muatInsiden, ubahStatus } = useErrorCenter();
  // `?insiden=<id>` (tautan dari detail log Aktivitas): buka filter "Semua", gulir ke kartu itu dan tandai.
  const [searchParams] = useSearchParams();
  const insidenId = insidenDariParams(searchParams);
  const [filter, setFilter] = useState(insidenId ? 'all' : 'open');
  const digulir = useRef(null);
  const [offset, setOffset] = useState(0);
  const [version, setVersion] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);

  // Tautan baru ke insiden lain saat tab sudah terbuka: kembali ke "Semua" halaman pertama. Kunjungan tanpa parameter tidak tersentuh.
  const [insidenLama, setInsidenLama] = useState(insidenId);
  if (insidenId !== insidenLama) {
    setInsidenLama(insidenId);
    if (insidenId) { setFilter('all'); setOffset(0); }
  }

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
          const response = await muatInsiden({ status: filter, limit: PAGE_SIZE, offset }, controller.signal);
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
  }, [filter, offset, version, muatInsiden]);

  const updateStatus = async (incident, status) => {
    setBusyId(incident.id);
    setError('');
    try {
      await ubahStatus(incident.id, status);
      setVersion(value => value + 1);
    } catch {
      setError('Status insiden belum berhasil diperbarui. Coba lagi.');
    } finally {
      setBusyId(null);
    }
  };

  // Insiden di luar halaman/filter yang dimuat: tidak ada kartu yang ditandai dan tidak ada yang digulir (daftar tetap normal).
  useEffect(() => {
    if (!insidenId || digulir.current === insidenId || !data?.data.some(incident => Number(incident.id) === insidenId)) return;
    digulir.current = insidenId;
    document.getElementById(`insiden-${insidenId}`)?.scrollIntoView?.({ block: 'center' });
  }, [data, insidenId]);

  // Sumber dibuka penuh: log insiden bisa berkelas uji/admin, yang tersembunyi pada sumber bawaan.
  const openAudit = id => navigate(`/admin/audit-log?period=all&sumber=semua&log_id=${encodeURIComponent(id)}`);

  return <section className="space-y-4" aria-label="Pusat error">
    <section aria-label="Filter insiden" className={`${bilahHalaman} justify-between`}>
      <nav aria-label="Filter status insiden" className="flex flex-wrap items-center gap-1">
        {FILTERS.map(([value, label]) => <button key={value} type="button" aria-pressed={filter === value}
          onClick={() => { setOffset(0); setFilter(value); }}
          className={kelasPil(filter === value)}>
          {label}
        </button>)}
      </nav>
      <TombolMuatUlang ringkas onClick={() => setVersion(value => value + 1)} sibuk={loading} label="Muat ulang insiden" />
    </section>

    {error && <div role="alert" className="rounded-xl border border-error/40 bg-surface px-4 py-3 text-sm text-body">
      <p>{error}</p><button type="button" onClick={() => setVersion(value => value + 1)} className="mt-2 min-h-11 text-sm font-medium text-primary-active underline underline-offset-2 focus-visible:ring-2 focus-visible:ring-primary/40">Coba lagi</button>
    </div>}

    {loading && !data ? <KerangkaPanelDaftar label="Memuat insiden…" baris={5} kartu /> : null}
    {!loading && !data && !error ? <p role="status" className="py-8 text-center text-sm text-muted">Pusat error belum memiliki data.</p> : null}
    {data && data.data.length === 0 && !error ? <div className="rounded-xl border border-dashed border-hairline bg-surface px-5 py-10 text-center">
      <p className="font-medium text-ink">Tidak ada insiden {filter === 'open' ? 'yang menunggu penanganan' : 'pada status ini'}.</p>
      <p className="mt-1 text-sm text-muted">Kegagalan baru yang tercatat akan muncul di sini.</p>
    </div> : null}

    {data?.data.length > 0 && <KartuDaftar label="Daftar insiden" judul="Insiden" jumlah={data.total} keterangan="Dikelompokkan agar kejadian berulang terlihat tanpa membuka detail sensitif · diperbarui otomatis tiap 15 detik">
      <div className="divide-y divide-hairline-soft">
      {data.data.map(incident => { const langkah = langkahInsiden(incident, halamanTersedia); return <article key={incident.id} id={`insiden-${incident.id}`} aria-current={Number(incident.id) === insidenId ? 'true' : undefined}
        className={`grid min-w-0 gap-4 px-4 py-5 sm:px-5 xl:grid-cols-[minmax(0,1fr)_auto] xl:items-start ${Number(incident.id) === insidenId ? 'bg-primary/5 ring-2 ring-inset ring-primary/40' : ''}`}>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h4 className="font-medium text-ink">{judulInsiden(incident)}{incident.branch_code ? <span className="font-normal text-muted"> · {incident.branch_code}</span> : null}</h4>
            <LencanaStatus tone={NADA_STATUS[incident.status] || 'netral'}>{statusInsidenLabel(incident.status)}</LencanaStatus>
          </div>
          {incident.summary && incident.summary !== RINGKASAN_UMUM && incident.summary !== judulInsiden(incident) && <p className="mt-1 text-sm text-body">{incident.summary}</p>}
          <p className="mt-2 rounded-lg bg-canvas px-3 py-2 text-sm text-body"><span className="font-medium text-ink">Langkah berikutnya: </span>{langkah.teks}</p>
          <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 text-xs sm:grid-cols-3 lg:grid-cols-[repeat(auto-fill,minmax(9.5rem,1fr))]">
            <div><dt className="text-muted">Cabang</dt><dd className="mt-1 break-words font-medium">{incident.branch_code || 'Global'}</dd></div>
            {incident.role && <div><dt className="text-muted">Role terdampak</dt><dd className="mt-1 break-words font-medium">{incident.role}</dd></div>}
            <div><dt className="text-muted">Kode sebab</dt><dd className="mt-1 font-mono"><TeksJeda teks={incident.reason_code || incident.code} /></dd></div>
            <div><dt className="text-muted">Kejadian tercatat</dt><dd className="mt-1 font-mono tabular-nums">{Number(incident.occurrence_count).toLocaleString('id-ID')} kali</dd></div>
            <div><dt className="text-muted">Terakhir terjadi</dt><dd className="mt-1 font-mono tabular-nums">{dateLabel(incident.last_seen_at)}</dd></div>
          </dl>
        </div>
        <div className="flex flex-wrap gap-2 xl:justify-end">
          {langkah.ke && <button type="button" onClick={() => navigate(`/admin/${langkah.ke.path}`)}
            className={`${tombolUtamaKecil} min-h-11`}>{langkah.ke.label}</button>}
          {incident.status === 'open' && <button type="button" disabled={busyId === incident.id} onClick={() => updateStatus(incident, 'acknowledged')}
            className={`${tombolSekunderKecil} min-h-11`}>Tandai ditangani</button>}
          {incident.status !== 'resolved' && <button type="button" disabled={busyId === incident.id} onClick={() => updateStatus(incident, 'resolved')}
            className={`${tombolSekunderKecil} min-h-11`}>Selesaikan</button>}
          {incident.status === 'resolved' && <button type="button" disabled={busyId === incident.id} onClick={() => updateStatus(incident, 'open')}
            className={`${tombolSekunderKecil} min-h-11`}>Buka kembali</button>}
          {incident.last_audit_id && <button type="button" onClick={() => openAudit(incident.last_audit_id)}
            className={`${tombolSekunderKecil} min-h-11`}>Buka log audit</button>}
        </div>
      </article>; })}
      </div>
      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline-soft px-4 py-3 text-xs text-muted sm:px-5" aria-live="polite">
        <p>Menampilkan {data.total === 0 ? 0 : offset + 1}–{Math.min(offset + PAGE_SIZE, data.total)} dari {data.total.toLocaleString('id-ID')} insiden</p>
      {data.total > PAGE_SIZE && <div className="flex gap-2">
        <button type="button" disabled={offset === 0} onClick={() => setOffset(value => Math.max(0, value - PAGE_SIZE))}
          className={`${tombolSekunderKecil} min-h-11`}>Sebelumnya</button>
        <button type="button" disabled={offset + PAGE_SIZE >= data.total} onClick={() => setOffset(value => value + PAGE_SIZE)}
          className={`${tombolSekunderKecil} min-h-11`}>Berikutnya</button>
      </div>}
      </footer>
    </KartuDaftar>}
  </section>;
}
