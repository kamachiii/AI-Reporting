import { useState } from 'react';
import { Link } from 'react-router-dom';
import TabelGeser from '../common/TabelGeser';
import { tabelKartuHp } from '../../../utils/adminUi';
import { dashboardCompact, dashboardLogUrl, dashboardNumber as number } from '../../../utils/adminDashboard';
import { formatDurationMs } from '../../../utils/formatDuration';

const AWAL = 10;

// Kolom yang bisa diurutkan; semuanya dari besar ke kecil karena yang dicari adalah penyumbang terbesar.
const URUTAN = [
  ['failed', 'Gagal/ditolak'],
  ['total', 'Aktivitas'],
  ['reported_tokens', 'Token'],
  ['usd_cost', 'Biaya'],
];

const usd = (nilai) => {
  const angka = Number(nilai);
  if (!angka) return '—';
  return angka.toLocaleString('id-ID', { maximumFractionDigits: angka < 1 ? 4 : 2, minimumFractionDigits: angka < 1 ? 0 : 2 });
};

const sel = 'px-3 py-3 text-right tabular-nums';

// Rincian per cabang: siapa penyumbang kegagalan, pemakaian, dan biaya terbesar dalam cakupan filter.
// Nama cabang menautkan ke Log Aktivitas cabang itu (khusus admin sistem).
export default function RincianCabang({ baris, scope, cakupan }) {
  const [urut, setUrut] = useState('failed');
  const [semua, setSemua] = useState(false);
  // Satu cabang hanya mengulang angka ringkasan di atas; rincian baru berguna mulai dua cabang.
  if (!baris || baris.length < 2) return null;
  const terurut = [...baris].sort((a, b) => Number(b[urut] || 0) - Number(a[urut] || 0));
  const tampil = semua ? terurut : terurut.slice(0, AWAL);
  const kolomUrut = cakupan ? URUTAN.filter(([kunci]) => kunci !== 'usd_cost') : URUTAN;
  const kolom = [['total', 'Aktivitas'], ['success_rate', 'Keberhasilan'], ['failed', 'Gagal/ditolak'], ['chat_avg_latency_ms', 'Rata-rata chat'], ['reported_tokens', 'Token'], ...(cakupan ? [] : [['usd_cost', 'Biaya (USD)']])];
  return (
    <section aria-labelledby="dashboard-rincian-cabang" className="min-w-0 rounded-xl border border-hairline bg-surface">
      <header className="flex flex-wrap items-end justify-between gap-3 px-6 pb-4 pt-5">
        <div className="min-w-0">
          <h3 id="dashboard-rincian-cabang" className="text-sm font-medium text-body">Rincian per cabang</h3>
          <p className="mt-1 text-xs text-muted">Periode dan cakupan sama dengan filter di atas.</p>
        </div>
        <label className="flex items-center gap-2 text-xs text-muted">
          Urutkan
          <select value={urut} onChange={(event) => setUrut(event.target.value)}
            className="min-h-9 rounded-md border border-hairline bg-surface px-2 text-xs text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
            {kolomUrut.map(([kunci, label]) => <option key={kunci} value={kunci}>{label} terbanyak</option>)}
          </select>
        </label>
      </header>
      <TabelGeser>
        <table className={`w-full min-w-[600px] border-collapse text-left text-[13px] [&_td]:whitespace-nowrap ${tabelKartuHp} max-md:[&_tbody_td:last-child]:col-span-1! max-md:[&_tbody_td:last-child]:border-t-0!`}>
          <thead>
            <tr className="border-y border-hairline text-xs text-muted">
              <th scope="col" className="py-2.5 pl-6 pr-4 font-medium">Cabang</th>
              {kolom.map(([kunci, label]) => (
                <th key={kunci} scope="col" aria-sort={urut === kunci ? 'descending' : undefined}
                  className={`whitespace-nowrap px-3 py-2.5 text-right font-medium ${urut === kunci ? 'text-ink' : ''} ${kunci === 'usd_cost' ? 'pr-6' : ''}`}>
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline-soft">
            {tampil.map((row) => {
              const nama = row.branch_name || row.branch_code || 'Tanpa cabang';
              const keterangan = !row.branch_code ? 'Aksi admin tanpa cabang' : row.branch_name ? row.branch_code : 'Cabang tidak terdaftar';
              const rasio = row.success_rate ?? 0;
              return (
                <tr key={row.branch_code ?? '—'} className="align-middle">
                  <th scope="row" className="max-w-64 py-3 pl-6 pr-4 text-left font-normal max-md:col-span-2 max-md:block max-md:max-w-none max-md:px-3">
                    {row.branch_code && !cakupan ? (
                      <Link to={dashboardLogUrl({ ...scope, branch_code: row.branch_code, branch_codes: [], company_code: '' })}
                        title={`Buka log ${nama}`}
                        className="block truncate font-medium text-ink underline decoration-muted-soft/60 underline-offset-4 hover:text-primary hover:decoration-primary focus-visible:ring-2 focus-visible:ring-primary/40">
                        {nama}
                      </Link>
                    ) : <span className="block truncate font-medium text-ink">{nama}</span>}
                    <span className="block truncate text-xs text-muted" title={row.company_name || undefined}>{keterangan}</span>
                  </th>
                  <td data-label="Aktivitas" className={sel}>{number(row.total)}</td>
                  <td data-label="Keberhasilan" className={sel}>
                    {row.success_rate == null ? '—' : (
                      <span className="inline-flex items-center gap-2.5">
                        <span className="h-1.5 w-10 overflow-hidden rounded-full bg-hairline-soft max-md:hidden" aria-hidden="true">
                          <span className="block h-full rounded-full bg-chart-sage" style={{ width: `${rasio}%` }} />
                        </span>
                        {number(row.success_rate)}%
                      </span>
                    )}
                  </td>
                  <td data-label="Gagal/ditolak" className={`${sel} ${row.failed ? 'font-medium text-error' : 'text-muted'}`}>{number(row.failed)}</td>
                  <td data-label="Rata-rata chat" className={`${sel} ${row.chat_avg_latency_ms == null ? 'text-muted' : ''}`}>{formatDurationMs(row.chat_avg_latency_ms) || '—'}</td>
                  <td data-label="Token" className={`${sel} ${row.reported_tokens ? '' : 'text-muted'}`} title={`${number(row.reported_tokens)} token`}>{row.reported_tokens ? dashboardCompact(row.reported_tokens) : '—'}</td>
                  {!cakupan && (
                    <td data-label="Biaya (USD)" className={`${sel} pr-6 ${Number(row.usd_cost) ? '' : 'text-muted'}`}
                      title={row.usd_unknown_calls ? `${number(row.usd_unknown_calls)} panggilan tanpa biaya USD` : undefined}>
                      {usd(row.usd_cost)}{row.usd_unknown_calls ? '*' : ''}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </TabelGeser>
      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline px-6 py-3 text-xs text-muted">
        <span>
          {number(tampil.length)} dari {number(baris.length)} cabang
          {!cakupan && baris.some((row) => row.usd_unknown_calls) ? ' · * sebagian panggilan belum punya biaya USD' : ''}
        </span>
        {baris.length > AWAL && (
          <button type="button" onClick={() => setSemua((nilai) => !nilai)}
            className="inline-flex min-h-9 items-center rounded-md px-2 font-medium text-primary hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-primary/40">
            {semua ? 'Tampilkan 10 teratas' : `Tampilkan semua (${number(baris.length)})`}
          </button>
        )}
      </footer>
    </section>
  );
}
