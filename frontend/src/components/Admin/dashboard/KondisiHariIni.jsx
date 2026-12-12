import { Link } from 'react-router-dom';
import { dashboardCompact, dashboardNumber as number, dashboardQuotaWatch } from '../../../utils/adminDashboard';

const tautan = 'inline-flex min-h-6 max-md:min-h-11 items-center text-xs text-primary underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40';
const NADA = {
  habis: { batang: 'bg-error', teks: 'text-error' },
  awas: { batang: 'bg-warning', teks: 'text-warning' },
  aman: { batang: 'bg-chart-sage', teks: 'text-body' },
};
const TAMPIL = 4;

const rincianKuota = (row) => [
  row.quota > 0 ? `${number(row.used)} dari ${number(row.quota)} token` : null,
  Number(row.usd_quota) > 0 ? `USD ${Number(row.usd_cost).toLocaleString('id-ID', { maximumFractionDigits: 2 })} dari ${Number(row.usd_quota).toLocaleString('id-ID', { maximumFractionDigits: 2 })}` : null,
].filter(Boolean).join(', ');

// Kondisi saat ini, terlepas dari filter periode: insiden yang belum ditangani dan kuota harian cabang.
// Ini yang perlu ditindak hari ini; panel di bawahnya menjelaskan periode yang dipilih.
export default function KondisiHariIni({ quotas, insidenTerbuka, tautanInsiden, tautanKuota }) {
  const { urut, awas, tanpaBatas } = dashboardQuotaWatch(quotas);
  const adaInsiden = Number.isFinite(insidenTerbuka);
  const tampil = urut.slice(0, TAMPIL);
  return (
    <section aria-labelledby="dashboard-hari-ini" className={`grid min-w-0 rounded-xl border border-hairline bg-surface ${adaInsiden ? 'md:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]' : ''}`}>
      {adaInsiden && (
        <div className="flex min-w-0 flex-col px-6 py-5">
          <h3 id="dashboard-hari-ini" className="text-sm font-medium text-body">Hari ini</h3>
          <p className={`mt-3 font-serif text-4xl leading-none lining-nums tabular-nums ${insidenTerbuka ? 'text-error' : 'text-ink'}`}>{number(insidenTerbuka)}</p>
          <p className="mt-1.5 text-xs text-body">{insidenTerbuka ? 'insiden belum ditangani' : 'Tidak ada insiden terbuka'}</p>
          {insidenTerbuka > 0 && tautanInsiden && <Link to={tautanInsiden} className={`${tautan} mt-auto pt-3`}>Tangani insiden</Link>}
        </div>
      )}
      <div className={`min-w-0 px-6 py-5 ${adaInsiden ? 'border-t border-hairline md:border-l md:border-t-0' : ''}`}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h3 id={adaInsiden ? undefined : 'dashboard-hari-ini'} className="text-sm font-medium text-body">
            Kuota harian{adaInsiden ? '' : ' hari ini'}
            <span className="font-normal text-muted">: {awas ? `${number(awas)} cabang di atas 80%` : (urut.length > 1 ? 'semua cabang di bawah 80%' : 'di bawah 80%')}</span>
          </h3>
          {tautanKuota && <Link to={tautanKuota} className={tautan}>Kelola kuota</Link>}
        </div>
        {tampil.length ? (
          <ul className="mt-3 grid gap-y-2.5">
            {tampil.map((row) => {
              const nada = NADA[row.nada];
              return (
                <li key={row.branch_code} className="min-w-0" title={rincianKuota(row)}>
                  <div className="flex items-baseline gap-3 text-[13px]">
                    <span className="min-w-0 flex-1 truncate text-body">{row.branch_name}</span>
                    <span className="text-xs text-muted">{row.quota > 0 ? `${dashboardCompact(row.used)} / ${dashboardCompact(row.quota)}` : `USD ${Number(row.usd_cost).toLocaleString('id-ID', { maximumFractionDigits: 2 })} / ${Number(row.usd_quota).toLocaleString('id-ID', { maximumFractionDigits: 2 })}`}</span>
                    <span className={`w-12 text-right font-medium tabular-nums ${nada.teks}`}>{number(row.percentage)}%</span>
                  </div>
                  <div className="mt-1.5 h-1.5 rounded-full bg-hairline-soft" aria-hidden="true">
                    <div className={`h-full rounded-full ${nada.batang}`} style={{ width: `${Math.min(100, Math.max(1, row.percentage || 0))}%` }} />
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="mt-3 text-[13px] text-muted">Belum ada cabang dengan batas kuota harian.</p>
        )}
        <p className="mt-3 text-xs text-muted">
          Dihitung sejak 00.00 WIB, tidak mengikuti filter periode.
          {urut.length > TAMPIL ? ` ${number(urut.length - TAMPIL)} cabang lain di bawahnya.` : ''}
          {tanpaBatas ? ` ${number(tanpaBatas)} cabang tanpa batas.` : ''}
        </p>
      </div>
    </section>
  );
}
