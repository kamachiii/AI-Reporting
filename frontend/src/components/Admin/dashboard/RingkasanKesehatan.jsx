import { Link } from 'react-router-dom';
import { dashboardBucketLabel, dashboardComparable, dashboardDelta, dashboardSuccessTrend, dashboardNumber as number, dashboardStates, dashboardTopFailingBranch } from '../../../utils/adminDashboard';

const WARNA_NADA = { baik: 'text-success', buruk: 'text-error', netral: 'text-muted' };
const tautan = 'inline-flex min-h-6 max-md:min-h-11 items-center text-xs text-primary underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40';

// Panel pembuka dashboard: seberapa sehat operasi pada periode ini dan apa penyebab kegagalannya.
// Kiri menjawab "berapa", kanan menjawab "kenapa"; keduanya dari cakupan filter yang sama.
export default function RingkasanKesehatan({ data, pembanding, alasan, labelAlasan, tautanInsiden, tautanLog }) {
  const aktivitas = data.activity;
  const lalu = data.comparison?.activity;
  const sebanding = dashboardComparable(aktivitas.total, lalu?.total);
  const perubahan = sebanding ? dashboardDelta(aktivitas.success_rate, lalu?.success_rate, { jenis: 'poin', arahBaik: 'naik' }) : null;
  const warnaGagal = dashboardStates.find(([kunci]) => kunci === 'error')[2];
  const status = dashboardStates.map(([kunci, label, warna]) => ({ kunci, label, warna, nilai: aktivitas[kunci] || 0 })).filter((row) => row.nilai > 0);
  const gagal = (aktivitas.error || 0) + (aktivitas.rejected || 0);
  // Penyumbang kegagalan hanya bermakna bila ada lebih dari satu cabang untuk dibandingkan.
  const cabang = (data.branch_breakdown?.length || 0) > 1 ? dashboardTopFailingBranch(data.branch_breakdown) : null;
  const tren = dashboardSuccessTrend(data.timeline);
  const labelWaktu = (tanggal) => dashboardBucketLabel(tanggal, data.scope.grain, data.scope.year_stride);
  const persen = (nilai) => `${number(Math.round(nilai * 10) / 10)}%`;
  const satuan = { hour: 'jam', day: 'tanggal', month: 'bulan', year: 'tahun' }[data.scope.grain] || 'waktu';
  // Laporan parsial bukan kegagalan: dipisah supaya jumlah daftar cocok dengan angka gagal/ditolak.
  const urut = [...alasan].filter((row) => row.code !== 'partial_result').sort((a, b) => b.count - a.count);
  const parsial = alasan.find((row) => row.code === 'partial_result');
  const terbesar = urut[0]?.count || 1;
  const adaTautan = urut.some((row) => row.ke);

  return (
    <section aria-labelledby="dashboard-kesehatan" className="grid min-w-0 overflow-hidden rounded-xl border border-hairline bg-surface lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
      <div className="min-w-0 px-6 py-6">
        <h3 id="dashboard-kesehatan" className="text-sm font-medium text-body">Operasi berhasil</h3>
        <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <p className="font-serif text-6xl leading-none tracking-tight text-ink lining-nums tabular-nums">
            {aktivitas.success_rate == null ? '—' : <>{number(aktivitas.success_rate)}<span className="text-4xl text-muted">%</span></>}
          </p>
          {lalu && !sebanding && <p className="text-sm text-muted">{lalu.total ? `Periode lalu hanya ${number(lalu.total)} aktivitas, terlalu sedikit untuk dibandingkan` : 'Periode lalu belum ada aktivitas untuk dibandingkan'}</p>}
          {perubahan && (
            <p className="text-sm">
              <span className={`font-medium tabular-nums ${WARNA_NADA[perubahan.nada]}`}>
                <span aria-hidden="true">{{ naik: '▲', turun: '▼', tetap: '■' }[perubahan.arah]} </span>{perubahan.teks}
              </span>
              <span className="text-muted"> {pembanding}</span>
            </p>
          )}
        </div>

        {aktivitas.total > 0 && (
          <>
            <div className="mt-6 flex h-3 gap-0.5 overflow-hidden rounded-sm" aria-hidden="true">
              {status.map((row) => <span key={row.kunci} style={{ flexGrow: row.nilai, backgroundColor: row.warna }} className="min-w-1.5" />)}
            </div>
            <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-body">
              {status.map((row) => (
                <li key={row.kunci} className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full" style={{ backgroundColor: row.warna }} aria-hidden="true" />
                  <span className="font-medium tabular-nums text-ink">{number(row.nilai)}</span> {row.label.toLowerCase()}
                </li>
              ))}
            </ul>
          </>
        )}

        {tren && (
          <figure className="mt-6">
            <div className="flex h-16 items-end gap-0.5 border-b border-hairline" role="img"
              aria-label={`Keberhasilan per ${satuan}: terendah ${labelWaktu(tren.terendah.date)} ${persen(tren.terendah.rate)}, terakhir ${labelWaktu(tren.terakhir.date)} ${persen(tren.terakhir.rate)}`}>
              {tren.titik.map((row) => (
                <span key={row.date} title={row.rate == null ? `${labelWaktu(row.date)}: tidak ada aktivitas` : `${labelWaktu(row.date)}: ${persen(row.rate)} dari ${number(row.total)} aktivitas`}
                  className="min-w-0 flex-1 rounded-t-sm" style={{ height: row.rate == null ? '2px' : `${Math.max(4, (row.rate - tren.dasar) / (100 - tren.dasar) * 100)}%`, backgroundColor: row.rate == null ? 'var(--color-hairline)' : row === tren.terendah ? warnaGagal : 'var(--color-chart-sage)', opacity: row.rate == null || row === tren.terendah ? 1 : 0.75 }} />
              ))}
            </div>
            <figcaption className="mt-2 text-xs text-muted">
              Keberhasilan per {satuan}, sumbu {tren.dasar}–100%. Terendah <span className="text-ink">{labelWaktu(tren.terendah.date)} ({persen(tren.terendah.rate)})</span>, terakhir <span className="text-ink">{labelWaktu(tren.terakhir.date)} ({persen(tren.terakhir.rate)})</span>.
            </figcaption>
          </figure>
        )}

        <p className="mt-5 max-w-prose text-[13px] leading-relaxed text-body text-pretty">
          {number(aktivitas.total)} aktivitas tercatat: {number(aktivitas.chat_total)} chat dan {number(aktivitas.admin_actions)} aksi admin.
          {gagal > 0 && cabang ? (cabang.failed === gagal
            ? <> Semua kegagalan datang dari <span className="font-medium text-ink">{cabang.nama}</span>.</>
            : <> Kegagalan terbanyak datang dari <span className="font-medium text-ink">{cabang.nama}</span> ({number(cabang.failed)} dari {number(gagal)}).</>) : ''}
          {' '}Status sukses belum menjamin setiap jawaban benar.
        </p>
      </div>

      <div className="min-w-0 border-t border-hairline bg-surface-soft/60 px-6 py-6 lg:border-l lg:border-t-0">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h3 className="text-sm font-medium text-body">Penyebab kegagalan</h3>
          <span className="flex gap-x-4">
            {tautanInsiden && <Link to={tautanInsiden} className={tautan}>Lihat insiden</Link>}
            {tautanLog && <Link to={tautanLog} className={tautan}>Lihat log</Link>}
          </span>
        </div>
        {urut.length ? (
          <ol className="mt-4 space-y-3.5">
            {urut.map((row) => (
              <li key={row.code} className="min-w-0">
                <div className="flex items-baseline gap-3 text-[13px]">
                  <span className="min-w-0 flex-1 truncate text-body" title={labelAlasan(row.code)}>{labelAlasan(row.code)}</span>
                  <span className="font-medium tabular-nums text-ink">{number(row.count)}</span>
                  {row.ke ? (
                    <Link to={`/admin/${row.ke.path}`} aria-label={`${row.ke.label} untuk ${labelAlasan(row.code)}`} title={row.ke.label}
                      className={`${tautan} w-14 justify-end`}>Periksa</Link>
                  ) : adaTautan && <span className="w-14" aria-hidden="true" />}
                </div>
                <div className={`mt-1.5 h-1.5 ${adaTautan ? 'mr-17' : ''} rounded-full bg-hairline-soft`} aria-hidden="true">
                  <div className="h-full rounded-full" style={{ backgroundColor: warnaGagal, width: `${Math.max(2, row.count / terbesar * 100)}%` }} />
                </div>
              </li>
            ))}
          </ol>
        ) : null}
        {parsial && (
          <p className="mt-5 flex items-baseline gap-3 border-t border-hairline pt-3 text-[13px] text-muted">
            <span className="min-w-0 flex-1">{labelAlasan('partial_result')}, bukan kegagalan</span>
            <span className="tabular-nums">{number(parsial.count)}</span>
            {adaTautan && <span className="w-14" aria-hidden="true" />}
          </p>
        )}
        {!urut.length && (
          <p className="mt-4 text-[13px] text-muted">Tidak ada kegagalan tercatat dalam cakupan ini.</p>
        )}
      </div>
    </section>
  );
}
