import { useEffect,useMemo,useState } from 'react';
import { Link,useSearchParams } from 'react-router-dom';
import { ChevronLeft,ChevronRight } from 'lucide-react';
import { api } from '../../services/api';
import { formatManualCosts } from '../../utils/aiUsage';
import { formatDurationMs } from '../../utils/formatDuration';
import { dashboardPeriods,dashboardParams,dashboardScope,dashboardFilterScope,dashboardHistoryEmptyLabel,dashboardDataScopeKey,dashboardNumber as number,dashboardLogUrl,dashboardTokenParts } from '../../utils/adminDashboard';
import { labelTingkat, wilayahAdmin } from '../../utils/aksesAdmin';
import DashboardCharts from './dashboard/DashboardCharts';
import DashboardFilters from './dashboard/DashboardFilters';
import { gridKartuAngka } from '../../utils/adminUi';
import KartuAngka from './common/KartuAngka';
import ResourceError from './common/ResourceError';
import { judulInsiden, langkahInsiden } from '../../utils/errorIncident';

const control='inline-flex items-center justify-center gap-2 rounded-lg border border-hairline bg-surface px-3 py-2 text-xs font-medium transition-colors hover:bg-surface-soft disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40';
const reasonLabel={unknown:'Alasan belum terklasifikasi',provider_failure:'Gangguan provider',partial_result:'Laporan parsial',query_timeout:'Waktu SQL habis',request_timeout:'Waktu chat habis',access_denied:'Akses ditolak',sql_invalid:'SQL tidak sah',sql_parser_unsupported:'Bentuk SQL belum didukung',application_failure:'Kegagalan aplikasi',generation_failure:'Jawaban belum dihasilkan',token_quota_exhausted:'Kuota token habis',usd_quota_exhausted:'Batas estimasi USD habis'};

// Kode tanpa label dashboard memakai judul yang sama dengan kartu di Error & Alert.
const labelAlasan=code=>reasonLabel[code] || judulInsiden({reason_code:code});

export default function AdminDashboard({ user, halamanTersedia = null }) {
  const bisaBuka=path=>!halamanTersedia || halamanTersedia.includes(path);
  const [urlParams,setUrlParams]=useSearchParams();
  const query=urlParams.toString();
  const scope=useMemo(()=>dashboardScope(new URLSearchParams(query)),[query]);
  // Admin perusahaan/cabang terikat pada perusahaannya. Kalau akun hanya punya
  // satu, perusahaan itu dipakai sejak awal supaya angka yang tampil bukan
  // angka lintas perusahaan. Admin sistem bebas memilih, termasuk tidak memilih.
  const perusahaanWajib=useMemo(()=>{
    if (!user || user.is_platform_admin) return '';
    const milik=user.companies || [];
    return milik.length===1 ? milik[0] : '';
  },[user]);
  const [version,setVersion]=useState(0);
  const [state,setState]=useState({key:null,scopeKey:null,data:null,error:''});
  const key=JSON.stringify([scope,version]);
  const scopeKey=dashboardDataScopeKey(scope);
  useEffect(()=>{
    if (!perusahaanWajib || scope.company_code) return;
    const next=dashboardParams({...scope,company_code:perusahaanWajib});
    if (next.toString()!==dashboardParams(scope).toString()) setUrlParams(next,{replace:true});
  },[perusahaanWajib,scope,setUrlParams]);
  // Cakupan yang boleh dipilih akun ini; server tetap memegang batas terakhir.
  const cakupan=useMemo(()=>{
    if (!user || user.is_platform_admin) return null;
    return {
      perusahaanTetap:(user.companies || []).length===1,
      wilayah:wilayahAdmin(user, scope.company_code || perusahaanWajib),
      label:labelTingkat(user),
    };
  },[user,scope.company_code,perusahaanWajib]);
  useEffect(()=>{
    let active=true;
    const abort=new AbortController();
    const params=dashboardParams(scope);
    params.set('offset',String(scope.offset));
    api.getAdminDashboard(params,abort.signal).then(data=>{
      if (!data?.activity || !data?.usage?.summary || !Array.isArray(data.timeline)) throw new Error('Invalid dashboard');
      if (active) setState({key,scopeKey,data,error:''});
    }).catch(()=>{if(active)setState({key,scopeKey,data:null,error:'Dashboard belum berhasil dimuat'});});
    return ()=>{active=false;abort.abort();};
  },[scope,key,scopeKey]);
  const loading=state.key!==key,data=loading && state.scopeKey!==scopeKey ? null : state.data;
  const summary=data?.usage.summary,costs=summary?.costs || [];
  const unpriced=costs.reduce((sum,row)=>sum+Number(row.unpriced_calls || 0),0);
  const knownCacheCalls=costs.reduce((sum,row)=>sum+Number(row.cache_priced_calls || 0),0);
  const savings=costs.filter(row=>row.currency && row.saved_cost!=null && row.cache_priced_calls>0);
  const parts=summary ? dashboardTokenParts(summary) : [];
  const periodLabel=dashboardPeriods.find(([value])=>value===scope.period)[1];
  const changeScope=next=>{const value=dashboardFilterScope(scope,next);const params=dashboardParams(value);if(params.toString()===dashboardParams(scope).toString())return;setUrlParams(params);};
  // Kartu biaya hanya bermakna bagi yang mengelola tagihan platform. Admin
  // perusahaan/cabang melihat pemakaian dan kuotanya sendiri, bukan tarif
  // lintas provider — angka itu milik admin sistem.
  const kartu=[
    ['Aktivitas tercatat',number(data?.activity?.total??0),`${number(data?.activity?.chat_total??0)} chat · ${number(data?.activity?.admin_actions??0)} aksi admin`],
    ['Keberhasilan operasi',data?.activity?.success_rate==null ? '—' : `${number(data.activity.success_rate)}%`,`${number(data?.activity?.success??0)} sukses · ${number(data?.activity?.partial??0)} parsial · ${number((data?.activity?.error??0)+(data?.activity?.rejected??0))} gagal/ditolak`],
    ['Rata-rata chat sukses',formatDurationMs(data?.activity?.chat_avg_latency_ms) || '—','Termasuk provider dan aplikasi; aksi admin dipisahkan.'],
    ['Token provider',number(summary?.reported_tokens??0),`+ ≈${number(summary?.estimated_tokens??0)} perkiraan · cache tetap masuk kuota`],
  ];
  const hemat=savings.map(row=>({...row,estimated_cost:row.saved_cost}));
  if (!cakupan) kartu.push(
    ['Estimasi biaya',(formatManualCosts(costs,{ringkas:true}) ? `${formatManualCosts(costs,{ringkas:true})}${unpriced ? ' (sebagian)' : ''}` : null) || (summary?.calls ? 'Belum tersedia' : 'Tidak ada panggilan'),unpriced ? `${number(unpriced)} panggilan belum memiliki biaya; total masih sebagian.` : 'Tarif manual historis, bukan tagihan aktual provider.',formatManualCosts(costs) ? `Persis: ${formatManualCosts(costs)}` : undefined],
    ['Estimasi hemat',formatManualCosts(hemat,{ringkas:true}) || 'Belum dapat dihitung',summary?.calls ? `${number(knownCacheCalls)}/${number(summary.calls)} panggilan dengan bukti cache dan tarif.` : 'Belum ada panggilan dalam periode ini.',formatManualCosts(hemat) ? `Persis: ${formatManualCosts(hemat)}` : undefined]);
  return <div className="space-y-5">
    <DashboardFilters scope={scope} options={data?.branch_options || state.data?.branch_options || []} companies={data?.company_options || state.data?.company_options || []} onApply={changeScope} logUrl={dashboardLogUrl(data?.scope)} loading={loading} onRefresh={()=>setVersion(value=>value+1)} updatedAt={data?.scope.generated_at} cakupan={cakupan} />
    {/* Lencana cakupan: admin perusahaan melihat seluruh cabang perusahaannya,
        admin cabang melihat cabang-cabang yang ditugaskan. */}
    {cakupan && <p className="inline-flex flex-wrap items-center gap-2 text-[11px] text-muted">{cakupan.label} · {cakupan.wilayah ? `wilayah ${cakupan.wilayah.join(', ')}` : 'seluruh cabang perusahaan'}</p>}
    {loading && !data && <div role="status" className="grid gap-3 sm:grid-cols-3"><p className="sr-only">Memuat dashboard…</p>{[1,2,3,4,5,6].map(index=><div key={index} className="h-28 rounded-xl border border-hairline bg-surface p-5"><div className="h-2 w-24 rounded bg-surface-soft" /><div className="mt-4 h-5 w-32 rounded bg-surface-soft" /></div>)}</div>}
    {!loading && state.error && <ResourceError title={state.error} onRetry={()=>setVersion(v=>v+1)} />}
    {data && <>
      {/* Yang mendesak dulu: alasan kegagalan terbanyak beserta halaman yang menanganinya, sebelum angka dan grafik. */}
      <section aria-labelledby="dashboard-perhatian" className="min-w-0 rounded-xl border border-hairline bg-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <h3 id="dashboard-perhatian" className="text-sm font-semibold">Yang perlu diperhatikan</h3>
          <span className="flex flex-wrap items-center gap-x-4">
            {bisaBuka('error-alert') && <Link to="/admin/error-alert" className="inline-flex min-h-6 items-center text-xs text-primary underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">Lihat insiden</Link>}
            {!cakupan && <Link to={dashboardLogUrl(data.scope)} className="inline-flex min-h-6 items-center text-xs text-primary underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">Lihat log</Link>}
          </span>
        </div>
        <p className="mt-1 text-[11px] leading-relaxed text-muted">Alasan kegagalan terbanyak dalam cakupan filter.</p>
        {data.reasons.length ? <ul className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">{[...data.reasons].sort((x,y)=>y.count-x.count).map(row=>{const ke=langkahInsiden({reason_code:row.code},halamanTersedia).ke;return <li key={row.code} className="flex min-w-0 items-center gap-3 rounded-lg border border-hairline-soft px-3 py-2 text-xs">
          <span className="min-w-0 flex-1 text-body">{labelAlasan(row.code)}</span>
          <span className="font-mono tabular-nums text-ink">{number(row.count)}</span>
          {ke && <Link to={`/admin/${ke.path}`} title={ke.label} aria-label={`${ke.label} untuk ${labelAlasan(row.code)}`} className="inline-flex min-h-6 shrink-0 items-center text-primary underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">Periksa</Link>}
        </li>;})}</ul> : <p className="mt-3 text-xs text-muted">Tidak ada kegagalan tercatat dalam cakupan ini.</p>}
      </section>
      <div className={gridKartuAngka}>{kartu.map(([label,value,note,judul])=><KartuAngka key={label} label={label} nilai={value} catatan={note} judul={judul} />)}</div>
      <DashboardCharts data={data} cakupan={cakupan} />
      <div className="grid gap-4">
        <section className="min-w-0 rounded-xl border border-hairline bg-surface p-5"><h3 className="text-sm font-semibold">Komposisi input terdata</h3><p className="mt-1 text-[11px] leading-relaxed text-muted">Cache dihitung di dalam input, bukan ditambahkan ke total token.</p>{summary.input_tokens>0 && <div className="mt-4 flex h-2 overflow-hidden rounded-full bg-surface-soft" aria-hidden="true">{parts.map((part,index)=><span key={part.name} style={{width:`${part.value/summary.input_tokens*100}%`,backgroundColor:['var(--color-primary)','var(--color-chart-sage)','var(--color-chart-stone)'][index]}} />)}</div>}<dl className="mt-4 space-y-3">{parts.map(part=><div key={part.name} className="flex flex-wrap justify-between gap-2 text-xs"><dt className="text-muted">{part.name}</dt><dd className="font-mono tabular-nums">{number(part.value)}</dd></div>)}<div className="flex justify-between border-t border-hairline-soft pt-3 text-xs"><dt className="text-muted">Output terdata</dt><dd className="font-mono tabular-nums">{number(summary.output_tokens)}</dd></div></dl><p className="mt-3 text-[10px] leading-relaxed text-muted">{number(summary.cache_unknown_calls)} panggilan tanpa rincian cache · {number(summary.unknown_calls)} tanpa total token provider. Rincian hanya mencakup komponen yang tersedia.</p><p className="mt-4 text-[10px] leading-relaxed text-muted">{number(unpriced)} panggilan belum memiliki estimasi biaya. {number(summary.cache_fallback_calls)} memakai tarif input biasa karena tarif cache belum diisi. {number(summary.legacy_calls)} memakai perhitungan historis lama.</p>{costs.filter(row=>Number(row.extra_cache_cost)>0).map(row=><p key={row.currency} className="mt-2 text-[10px] text-primary-active">Tarif cache lebih mahal: tambahan {formatManualCosts([{currency:row.currency,estimated_cost:row.extra_cache_cost}])}.</p>)}</section>
      </div>
      <details className="rounded-xl border border-hairline bg-surface p-5"><summary className="cursor-pointer text-sm font-semibold">Riwayat pemakaian harian</summary><p className="mt-2 text-[11px] text-muted">{periodLabel} · maksimal 30 tanggal per halaman; total kartu/grafik tetap seluruh cakupan.</p><div className="mt-4 overflow-x-auto"><table className="w-full text-left text-xs"><thead className="text-muted"><tr>{['Tanggal WIB','Token provider','Perkiraan',...(cakupan?[]:['Estimasi biaya'])].map(label=><th key={label} className="whitespace-nowrap border-b border-hairline px-3 py-2.5 font-medium">{label}</th>)}</tr></thead><tbody>{data.usage.daily.map(day=>{const prices=data.usage.daily_costs.filter(row=>row.date===day.date);return <tr key={day.date} className="border-b border-hairline-soft font-mono tabular-nums"><td className="whitespace-nowrap px-3 py-3">{day.date}</td><td className="px-3 py-3">{number(day.reported_tokens)}</td><td className="px-3 py-3">≈{number(day.estimated_tokens)}</td>{!cakupan && <td className="px-3 py-3">{formatManualCosts(prices) || 'Belum tersedia'}{prices.some(row=>row.unpriced_calls>0) ? ' (sebagian)' : ''}</td>}</tr>;})}{!data.usage.daily.length && <tr><td colSpan={cakupan?3:4} className="px-3 py-4 text-muted">{dashboardHistoryEmptyLabel(data.usage.history.total_days)}</td></tr>}</tbody></table></div>{data.usage.history.total_days>0 && <div className="mt-3 flex items-center justify-between text-xs text-muted"><span>{data.usage.daily.length ? `${data.usage.history.offset+1}–${Math.min(data.usage.history.offset+data.usage.daily.length,data.usage.history.total_days)} / ${data.usage.history.total_days} tanggal` : 'Tidak ada tanggal di halaman ini'}</span><div className="flex gap-2">{!data.usage.daily.length && <button type="button" className={control} disabled={loading} onClick={()=>changeScope({offset:0})}>Ke awal</button>}<button type="button" aria-label="Hari pemakaian sebelumnya" title="Halaman sebelumnya" className={control} disabled={loading || !scope.offset} onClick={()=>changeScope({offset:Math.max(0,scope.offset-30)})}><ChevronLeft size={14} aria-hidden="true" /></button><button type="button" aria-label="Hari pemakaian berikutnya" title="Halaman berikutnya" className={control} disabled={loading || !data.usage.history.has_more} onClick={()=>changeScope({offset:scope.offset+30})}><ChevronRight size={14} aria-hidden="true" /></button></div></div>}</details>
      {!cakupan && <p className="text-[10px] leading-relaxed text-muted">Batas USD memakai estimasi tarif manual yang tersimpan saat panggilan, bukan tagihan aktual. Tarif IDR atau panggilan tanpa estimasi tidak dikonversi ke USD dan ditandai sebagai pemakaian yang belum tercakup.</p>}
    </>}
  </div>;
}
