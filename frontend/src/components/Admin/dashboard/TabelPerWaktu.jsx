import { useState } from 'react';
import { ChevronDown, ChevronLeft, ChevronRight } from 'lucide-react';
import TabelGeser from '../common/TabelGeser';
import { dashboardBucketLabel, dashboardHistoryEmptyLabel, dashboardNumber as number } from '../../../utils/adminDashboard';

const tombolHalaman = 'inline-flex h-9 w-9 items-center justify-center rounded-lg border border-hairline bg-surface text-muted transition-colors hover:bg-surface-soft hover:text-ink disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40';
const angka = 'px-3 py-2.5 text-right tabular-nums';
const bulanPendek = new Intl.DateTimeFormat('id-ID', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });

const usd = (nilai) => {
  if (nilai == null) return null;
  const n = Number(nilai);
  return n.toLocaleString('id-ID', { maximumFractionDigits: n < 1 ? 4 : 2, minimumFractionDigits: n ? 2 : 0 });
};

// Nol tampil redup supaya hari yang bermasalah (gagal, ditolak) menonjol tanpa warna tambahan.
const Sel = ({ nilai, nada = '', judul }) => (
  <td className={`${angka} ${!nilai ? 'text-muted-soft' : nada}`} title={judul}>{nilai == null ? '—' : number(nilai)}</td>
);

// Satu tabel angka per waktu: menggantikan "angka sumber grafik" dan "riwayat pemakaian harian" yang dulu
// mengulang tanggal dan token yang sama. Tampilan per kelompok waktu grafik mencakup seluruh periode;
// tampilan per tanggal (berhalaman) hanya ditawarkan bila grafik dikelompokkan selain per tanggal.
export default function TabelPerWaktu({ data, cakupan, scope, loading, onHalaman }) {
  const [mode, setMode] = useState('grafik');
  const grain = data.scope.grain;
  const satuan = { hour: 'jam', day: 'tanggal', month: 'bulan', year: 'tahun' }[grain] || 'waktu';
  const adaHarian = grain !== 'day';
  const tampilHarian = adaHarian && mode === 'harian';
  const biaya = !cakupan;

  const biayaPerWaktu = new Map(data.cost_timeline.filter((row) => row.currency === 'USD').map((row) => [row.date, row]));
  const baris = tampilHarian
    ? data.usage.daily.map((hari) => {
      const harga = data.usage.daily_costs.find((row) => row.date === hari.date && row.currency === 'USD');
      return { kunci: hari.date, label: bulanPendek.format(new Date(`${hari.date}T00:00:00Z`)), reported: hari.reported_tokens, estimated: hari.estimated_tokens, usd: harga?.estimated_cost ?? null, sebagian: harga?.unpriced_calls > 0 };
    })
    : [...data.timeline].reverse().map((row) => {
      const harga = biayaPerWaktu.get(row.date);
      return { kunci: row.date, label: dashboardBucketLabel(row.date, grain, data.scope.year_stride), total: row.total, success: row.success, partial: row.partial, failed: (row.error || 0) + (row.rejected || 0), reported: row.reported_tokens, estimated: row.estimated_tokens, usd: harga?.estimated_cost ?? null, sebagian: harga?.unpriced_calls > 0 };
    });
  const jumlah = (kunci) => baris.reduce((total, row) => total + Number(row[kunci] || 0), 0);
  const riwayat = data.usage.history;

  return (
    <details className="group min-w-0 rounded-xl border border-hairline bg-surface">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-6 py-4 hover:bg-surface-soft/50 focus-visible:ring-2 focus-visible:ring-primary/40 [&::-webkit-details-marker]:hidden">
        <span>
          <span className="block text-sm font-medium text-body">Angka per {tampilHarian ? 'tanggal' : satuan}</span>
          <span className="mt-0.5 block text-xs text-muted">Aktivitas, token, dan biaya yang membentuk grafik di atas. Waktu dalam WIB.</span>
        </span>
        <ChevronDown size={16} aria-hidden="true" className="shrink-0 text-muted transition-transform group-open:rotate-180" />
      </summary>

      {adaHarian && (
        <div role="group" aria-label="Kelompok waktu tabel" className="flex gap-1 px-6 pb-3">
          {[['grafik', `Per ${satuan}`], ['harian', 'Per tanggal']].map(([nilai, label]) => (
            <button key={nilai} type="button" aria-pressed={mode === nilai} onClick={() => setMode(nilai)}
              className={`rounded-md px-3 py-1.5 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${mode === nilai ? 'bg-surface-soft font-medium text-ink' : 'text-muted hover:text-ink'}`}>
              {label}
            </button>
          ))}
        </div>
      )}

      <TabelGeser>
        <table className="w-full min-w-[640px] border-collapse text-[13px] [&_td]:whitespace-nowrap">
          <thead>
            <tr className="border-y border-hairline text-xs text-muted [&>th]:whitespace-nowrap">
              <th scope="col" className="sticky left-0 z-10 bg-surface py-2.5 pl-6 pr-4 text-left font-medium">{tampilHarian ? 'Tanggal' : satuan[0].toUpperCase() + satuan.slice(1)}</th>
              {!tampilHarian && <>
                <th scope="col" className="px-3 py-2.5 text-right font-medium">Aktivitas</th>
                <th scope="col" className="px-3 py-2.5 text-right font-medium">Sukses</th>
                <th scope="col" className="px-3 py-2.5 text-right font-medium">Parsial</th>
                <th scope="col" className="px-3 py-2.5 text-right font-medium">Gagal/ditolak</th>
              </>}
              <th scope="col" className="px-3 py-2.5 text-right font-medium">Token provider</th>
              <th scope="col" className={`px-4 py-2.5 text-right font-medium ${biaya ? '' : 'pr-6'}`}>Perkiraan</th>
              {biaya && <th scope="col" className="py-2.5 pl-4 pr-6 text-right font-medium">Biaya (USD)</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline-soft">
            {baris.map((row) => (
              <tr key={row.kunci}>
                <th scope="row" className="sticky left-0 z-10 bg-surface py-2.5 pl-6 pr-4 text-left font-normal whitespace-nowrap text-ink">{row.label}</th>
                {!tampilHarian && <>
                  <Sel nilai={row.total} nada="text-ink" />
                  <Sel nilai={row.success} />
                  <Sel nilai={row.partial} />
                  <Sel nilai={row.failed} nada="font-medium text-error" />
                </>}
                <Sel nilai={row.reported} nada="text-ink" />
                <Sel nilai={row.estimated} />
                {biaya && (
                  <td className={`py-2.5 pl-4 pr-6 text-right tabular-nums ${row.usd == null || !Number(row.usd) ? 'text-muted-soft' : ''}`}
                    title={row.usd == null ? 'Belum ada tarif' : `Persis: USD ${row.usd}${row.sebagian ? ' (sebagian panggilan tanpa tarif)' : ''}`}>
                    {usd(row.usd) ?? '—'}{row.sebagian ? '*' : ''}
                  </td>
                )}
              </tr>
            ))}
            {!baris.length && (
              <tr><td colSpan={8} className="px-6 py-5 text-muted">{tampilHarian ? dashboardHistoryEmptyLabel(riwayat.total_days) : 'Belum ada catatan dalam cakupan ini.'}</td></tr>
            )}
          </tbody>
          {baris.length > 1 && (
            <tfoot>
              <tr className="border-t border-hairline bg-surface-soft/50 font-medium text-ink">
                <th scope="row" className="sticky left-0 z-10 bg-surface-soft py-2.5 pl-6 pr-4 text-left">Total{tampilHarian ? ' halaman ini' : ''}</th>
                {!tampilHarian && <>
                  <td className={angka}>{number(jumlah('total'))}</td>
                  <td className={angka}>{number(jumlah('success'))}</td>
                  <td className={angka}>{number(jumlah('partial'))}</td>
                  <td className={`${angka} ${jumlah('failed') ? 'text-error' : ''}`}>{number(jumlah('failed'))}</td>
                </>}
                <td className={angka}>{number(jumlah('reported'))}</td>
                <td className={angka}>{number(jumlah('estimated'))}</td>
                {biaya && <td className="py-2.5 pl-4 pr-6 text-right tabular-nums">{usd(jumlah('usd'))}</td>}
              </tr>
            </tfoot>
          )}
        </table>
      </TabelGeser>

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline px-6 py-3 text-xs text-muted">
        <span>
          {tampilHarian && riwayat.total_days > 0
            ? `${number(riwayat.offset + 1)}–${number(Math.min(riwayat.offset + data.usage.daily.length, riwayat.total_days))} dari ${number(riwayat.total_days)} tanggal`
            : `${number(baris.length)} ${satuan}, terbaru di atas`}
          {biaya && baris.some((row) => row.sebagian) ? '. * Sebagian panggilan belum punya tarif.' : ''}
        </span>
        {tampilHarian && riwayat.total_days > 0 && (
          <span className="flex gap-2">
            {!data.usage.daily.length && <button type="button" className={`${tombolHalaman} w-auto px-3 text-xs`} disabled={loading} onClick={() => onHalaman(0)}>Ke awal</button>}
            <button type="button" aria-label="Tanggal sebelumnya" className={tombolHalaman} disabled={loading || !scope.offset} onClick={() => onHalaman(Math.max(0, scope.offset - 30))}><ChevronLeft size={14} aria-hidden="true" /></button>
            <button type="button" aria-label="Tanggal berikutnya" className={tombolHalaman} disabled={loading || !riwayat.has_more} onClick={() => onHalaman(scope.offset + 30)}><ChevronRight size={14} aria-hidden="true" /></button>
          </span>
        )}
      </footer>
    </details>
  );
}
