import { useEffect, useMemo, useRef, useState } from 'react';
import { CalendarDays, ChevronDown, RefreshCw } from 'lucide-react';
import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';

import { api } from '../../../services/api';
import {
  dashboardBucketLabel, dashboardNumber, dashboardParams, dashboardPeriods, dashboardRangeLabel,
} from '../../../utils/adminDashboard';
import { formatQuotaUSD } from '../../../utils/aiQuotaFormat';
import DashboardDateRangeModal from '../dashboard/DashboardDateRangeModal';

const tooltipStyle = { border: '1px solid var(--color-hairline)', borderRadius: 8, fontSize: 12, backgroundColor: 'var(--color-surface)' };
const kompak = (nilai) => new Intl.NumberFormat('id-ID', { notation: 'compact', maximumFractionDigits: 1 }).format(Number(nilai || 0));
const tombol = 'inline-flex h-9 items-center justify-center gap-2 rounded-lg border px-3 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40';

// Riwayat pemakaian per rentang waktu. Sumbernya endpoint dashboard (yang
// sudah mendukung periode dan banyak cabang), bukan endpoint kuota: kuota
// hanya mengenal jendela berjalan, sedangkan riwayat mengikuti rentang yang
// dipilih. Sisa kuota tidak ditampilkan di sini karena hanya bermakna untuk
// jendela berjalan.
export default function RiwayatPemakaian({ kodeCabang }) {
  const [periode, setPeriode] = useState({ period: 'month', date_from: '', date_to: '' });
  const [modalTanggal, setModalTanggal] = useState(false);
  const [muatUlang, setMuatUlang] = useState(0);
  const [state, setState] = useState({ kunci: '', data: null, galat: '' });
  const pembuka = useRef(null);

  const kunci = JSON.stringify([periode, kodeCabang, muatUlang]);
  useEffect(() => {
    let aktif = true;
    const batal = new AbortController();
    const params = dashboardParams({
      ...periode, branch_code: '', company_code: '', branch_codes: kodeCabang, offset: 0,
    });
    api.getAdminDashboard(params, batal.signal).then((data) => {
      if (!data?.usage?.summary || !Array.isArray(data.timeline)) throw new Error('kontrak');
      if (aktif) setState({ kunci, data, galat: '' });
    }).catch(() => {
      if (aktif) setState({ kunci, data: null, galat: 'Riwayat pemakaian belum berhasil dimuat. Coba muat ulang.' });
    });
    return () => { aktif = false; batal.abort(); };
  }, [kunci, periode, kodeCabang]);

  const memuat = state.kunci !== kunci;
  const data = memuat ? null : state.data;
  const ringkas = data?.usage.summary;
  const skop = data?.scope;
  const garis = useMemo(() => (data?.timeline || []).map((baris) => ({
    ...baris,
    label: dashboardBucketLabel(baris.date, skop?.grain, skop?.year_stride),
  })), [data, skop]);
  const biaya = useMemo(() => {
    const mataUang = [...new Set((data?.cost_timeline || []).filter((b) => b.currency && b.estimated_cost != null).map((b) => b.currency))][0];
    return {
      mataUang,
      baris: (data?.cost_timeline || []).filter((b) => b.currency === mataUang).map((b) => ({
        ...b,
        label: dashboardBucketLabel(b.date, skop?.grain, skop?.year_stride),
        nilai: Number(b.estimated_cost),
      })),
    };
  }, [data, skop]);

  const labelRentang = periode.period === 'custom'
    ? dashboardRangeLabel(periode.date_from, periode.date_to)
    : dashboardPeriods.find(([nilai]) => nilai === periode.period)?.[1];
  const biayaRingkas = (ringkas?.costs || []).filter((b) => b.currency && b.estimated_cost != null);
  const tanpaHarga = (ringkas?.costs || []).reduce((jumlah, b) => jumlah + Number(b.unpriced_calls || 0), 0);
  const adaToken = garis.some((baris) => baris.reported_tokens || baris.estimated_tokens);

  return (
    <section aria-label="Riwayat pemakaian" className="min-w-0 space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-hairline bg-surface px-4 py-3">
        <div className="min-w-0">
          <p className="text-[10px] font-medium uppercase tracking-wide text-muted">Rentang waktu</p>
          <p className="text-sm font-semibold text-ink">{labelRentang} <span className="font-normal text-muted">· {kodeCabang.length ? `${kodeCabang.length} cabang` : 'seluruh cabang'} · WIB</span></p>
        </div>
        <nav aria-label="Rentang riwayat" className="flex flex-wrap items-center gap-1">
          {dashboardPeriods.map(([nilai, label]) => (nilai === 'custom' ? (
            <button
              key={nilai}
              ref={pembuka}
              type="button"
              aria-haspopup="dialog"
              aria-pressed={periode.period === 'custom'}
              disabled={memuat}
              onClick={() => setModalTanggal(true)}
              className={`${tombol} max-w-56 ${periode.period === 'custom' ? 'border-primary/30 bg-primary/5 text-primary-active' : 'border-transparent text-muted hover:bg-surface-soft'}`}
            >
              <CalendarDays size={14} className="shrink-0" aria-hidden="true" />
              <span className="truncate">{periode.period === 'custom' ? labelRentang : label}</span>
              <ChevronDown size={12} className="shrink-0" aria-hidden="true" />
            </button>
          ) : (
            <button
              key={nilai}
              type="button"
              aria-pressed={periode.period === nilai}
              disabled={memuat}
              onClick={() => setPeriode({ period: nilai, date_from: '', date_to: '' })}
              className={`${tombol} ${periode.period === nilai ? 'border-primary/30 bg-primary/5 text-primary-active' : 'border-transparent text-muted hover:bg-surface-soft'}`}
            >
              {label}
            </button>
          )))}
          <button type="button" onClick={() => setMuatUlang((n) => n + 1)} disabled={memuat} aria-label="Muat ulang riwayat" title="Muat ulang riwayat" className={`${tombol} w-9 border-hairline px-0 text-muted hover:bg-surface-soft`}>
            <RefreshCw size={14} aria-hidden="true" className={memuat ? 'animate-spin motion-reduce:animate-none' : ''} />
          </button>
        </nav>
      </header>

      <div>
        {memuat && <p role="status" className="rounded-xl border border-hairline bg-surface py-10 text-center text-sm text-muted">Memuat riwayat {labelRentang?.toLowerCase()}…</p>}
        {!memuat && state.galat && (
          <p role="alert" className="rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-sm text-ink">{state.galat}</p>
        )}
        {!memuat && data && (
          <div className="space-y-4">
            <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                ['Token dari provider', dashboardNumber(ringkas.reported_tokens), 'Termasuk cache input'],
                ['Token perkiraan', dashboardNumber(ringkas.estimated_tokens), 'Panggilan tanpa laporan provider'],
                ['Panggilan AI', dashboardNumber(ringkas.calls), `${dashboardNumber(ringkas.requests)} permintaan`],
                ['Estimasi biaya', biayaRingkas.length ? biayaRingkas.map((b) => (b.currency === 'USD' ? formatQuotaUSD(b.estimated_cost) : `${b.currency} ${b.estimated_cost}`)).join(' · ') : 'Belum tersedia', tanpaHarga ? `${dashboardNumber(tanpaHarga)} panggilan belum berharga` : 'Tarif saat panggilan'],
              ].map(([label, nilai, catatan]) => (
                <div key={label} className="min-w-0 rounded-xl border border-hairline bg-surface p-4">
                  <dt className="text-xs font-medium text-muted">{label}</dt>
                  <dd className="mt-1.5 wrap-break-word font-mono text-lg font-semibold tabular-nums text-ink">{nilai}</dd>
                  <p className="mt-1 text-[11px] text-muted">{catatan}</p>
                </div>
              ))}
            </dl>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="min-w-0 rounded-xl border border-hairline bg-surface p-5">
                <h4 className="text-sm font-semibold text-ink">Token per {{ hour: 'jam', day: 'hari', month: 'bulan', year: 'tahun' }[skop.grain] || 'hari'}</h4>
                <div className="mt-2 flex gap-4 text-[10px] text-muted">
                  <span className="inline-flex items-center gap-1.5"><span className="size-2 rounded-sm bg-primary" aria-hidden="true" />Token provider</span>
                  <span className="inline-flex items-center gap-1.5"><span className="size-2 rounded-sm bg-muted-soft" aria-hidden="true" />Perkiraan</span>
                </div>
                {adaToken ? (
                  <div className="mt-2 h-56 w-full min-w-0" role="img" aria-label="Grafik token provider dan perkiraan menurut waktu">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={garis} margin={{ top: 12, right: 8, left: -12, bottom: 0 }}>
                        <CartesianGrid vertical={false} stroke="var(--color-chart-grid)" />
                        <XAxis dataKey="label" fontSize={10} tickLine={false} axisLine={false} minTickGap={24} />
                        <YAxis fontSize={10} tickLine={false} axisLine={false} tickFormatter={kompak} />
                        <Tooltip contentStyle={tooltipStyle} formatter={(nilai, nama) => [dashboardNumber(nilai), nama === 'reported_tokens' ? 'Token provider' : 'Perkiraan']} />
                        <Bar dataKey="reported_tokens" stackId="token" fill="var(--color-chart-coral)" maxBarSize={42} isAnimationActive={false} />
                        <Bar dataKey="estimated_tokens" stackId="token" fill="var(--color-chart-stone)" maxBarSize={42} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : <p className="py-10 text-center text-xs text-muted">Belum ada pemakaian token pada rentang ini.</p>}
              </div>

              <div className="min-w-0 rounded-xl border border-hairline bg-surface p-5">
                <h4 className="text-sm font-semibold text-ink">Estimasi biaya{biaya.mataUang ? ` (${biaya.mataUang})` : ''}</h4>
                <p className="mt-2 text-[10px] text-muted">Tarif saat panggilan, bukan tagihan aktual provider.</p>
                {biaya.baris.length ? (
                  <div className="mt-2 h-56 w-full min-w-0" role="img" aria-label="Grafik estimasi biaya menurut waktu">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={biaya.baris} margin={{ top: 12, right: 12, left: -8, bottom: 0 }}>
                        <CartesianGrid vertical={false} stroke="var(--color-chart-grid)" />
                        <XAxis dataKey="label" fontSize={10} tickLine={false} axisLine={false} minTickGap={24} />
                        <YAxis fontSize={10} tickLine={false} axisLine={false} tickFormatter={(nilai) => new Intl.NumberFormat('id-ID', { maximumSignificantDigits: 3 }).format(nilai)} />
                        <Tooltip contentStyle={tooltipStyle} formatter={(nilai, _nama, item) => [`${biaya.mataUang === 'USD' ? formatQuotaUSD(item.payload.estimated_cost) : item.payload.estimated_cost}${item.payload.unpriced_calls ? ' (sebagian)' : ''}`, 'Estimasi biaya']} />
                        <Line dataKey="nilai" stroke="var(--color-chart-sage)" strokeWidth={2} dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : <p className="py-10 text-center text-xs text-muted">Belum ada biaya tercatat pada rentang ini.</p>}
              </div>
            </div>

            {ringkas.usage_complete === false && (
              <p role="note" className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2.5 text-xs leading-relaxed text-body">
                Data pemakaian pada rentang ini belum lengkap: ada panggilan tanpa laporan token atau tanpa harga. Angka di atas adalah batas bawah, bukan total pasti.
              </p>
            )}
          </div>
        )}
      </div>

      <p className="text-[11px] leading-relaxed text-muted">Sisa kuota hanya bermakna untuk jendela berjalan, jadi dilihat di tab Kuota saat ini.</p>

      {modalTanggal && (
        <DashboardDateRangeModal
          scope={{ ...periode, branch_codes: kodeCabang }}
          onClose={() => { setModalTanggal(false); requestAnimationFrame(() => pembuka.current?.focus()); }}
          onApply={(nilai) => {
            setModalTanggal(false);
            setPeriode({ period: 'custom', date_from: nilai.date_from, date_to: nilai.date_to });
          }}
        />
      )}
    </section>
  );
}
