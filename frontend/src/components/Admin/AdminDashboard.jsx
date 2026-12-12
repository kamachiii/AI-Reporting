import { useEffect,useMemo,useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../../services/api';
import { formatManualCosts } from '../../utils/aiUsage';
import { formatDurationMs } from '../../utils/formatDuration';
import { dashboardParams,dashboardScope,dashboardFilterScope,dashboardDataScopeKey,dashboardNumber as number,dashboardLogUrl,dashboardDelta,dashboardComparisonLabel,dashboardCompact,dashboardComparable } from '../../utils/adminDashboard';
import { labelTingkat, wilayahAdmin } from '../../utils/aksesAdmin';
import DashboardCharts from './dashboard/DashboardCharts';
import DashboardFilters from './dashboard/DashboardFilters';
import RincianCabang from './dashboard/RincianCabang';
import RingkasanKesehatan from './dashboard/RingkasanKesehatan';
import StripMetrik from './dashboard/StripMetrik';
import TabelPerWaktu from './dashboard/TabelPerWaktu';
import KondisiHariIni from './dashboard/KondisiHariIni';
import ResourceError from './common/ResourceError';
import { judulInsiden, langkahInsiden } from '../../utils/errorIncident';

const reasonLabel={unknown:'Alasan belum terklasifikasi',provider_failure:'Gangguan provider',partial_result:'Laporan parsial',query_timeout:'Waktu SQL habis',request_timeout:'Waktu chat habis',access_denied:'Akses ditolak',sql_invalid:'SQL tidak sah',sql_parser_unsupported:'Bentuk SQL belum didukung',application_failure:'Kegagalan aplikasi',generation_failure:'Jawaban belum dihasilkan',token_quota_exhausted:'Kuota token habis',usd_quota_exhausted:'Batas estimasi USD habis'};

// Kode tanpa label dashboard memakai judul yang sama dengan kartu di Error & Alert.
const labelAlasan=code=>reasonLabel[code] || judulInsiden({reason_code:code});

export default function AdminDashboard({ user, halamanTersedia = null, insidenTerbuka = null }) {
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
  const changeScope=next=>{const value=dashboardFilterScope(scope,next);const params=dashboardParams(value);if(params.toString()===dashboardParams(scope).toString())return;setUrlParams(params);};
  // Keberhasilan operasi tampil besar di panel kesehatan; strip di bawahnya memuat angka pendukung beserta
  // perubahan terhadap periode pembanding dan grafik mini perjalanan periode ini. Perubahan hanya tampil bila
  // periode pembanding punya cukup data (dashboardComparable).
  const banding=data?.comparison,pembanding=dashboardComparisonLabel(banding);
  const aktivitasSebanding=dashboardComparable(data?.activity?.total,banding?.activity?.total);
  const pemakaianSebanding=dashboardComparable(summary?.calls,banding?.usage?.calls);
  const tipis=jenis=>{
    const jumlah=jenis==='aktivitas' ? banding?.activity?.total : banding?.usage?.calls,nama=jenis==='aktivitas' ? 'aktivitas' : 'panggilan AI';
    return jumlah ? `Periode lalu hanya ${number(jumlah)} ${nama}, terlalu sedikit untuk dibandingkan` : `Periode lalu belum ada ${nama} untuk dibandingkan`;
  };
  const biayaUsd=costs.find(row=>row.currency==='USD')?.estimated_cost;
  const metrik=[
    {label:'Rata-rata chat sukses',nilai:formatDurationMs(data?.activity?.chat_avg_latency_ms) || '—',
      perubahan:aktivitasSebanding ? dashboardDelta(data?.activity?.chat_avg_latency_ms,banding?.activity?.chat_avg_latency_ms,{arahBaik:'turun'}) : null,
      tanpaBanding:banding && !aktivitasSebanding ? tipis('aktivitas') : null,
      catatan:data?.activity?.chat_p95_latency_ms!=null
        ? `95% chat sukses selesai dalam ${formatDurationMs(data.activity.chat_p95_latency_ms)}. Dihitung dari pertanyaan masuk sampai jawaban selesai.`
        : 'Dari pertanyaan masuk sampai jawaban selesai, termasuk waktu provider.'},
    {label:'Token provider',nilai:dashboardCompact(summary?.reported_tokens??0),judul:`Persis: ${number(summary?.reported_tokens??0)} token`,
      seri:(data?.timeline || []).map(row=>row.reported_tokens ?? null),
      perubahan:pemakaianSebanding ? dashboardDelta(summary?.reported_tokens,banding?.usage?.reported_tokens) : null,
      tanpaBanding:banding && !pemakaianSebanding ? tipis('pemakaian') : null,
      catatan:summary?.estimated_tokens ? `Ditambah ≈${dashboardCompact(summary.estimated_tokens)} token perkiraan. Cache tetap masuk kuota.` : 'Termasuk token cache, yang tetap masuk kuota.'},
  ];
  // Biaya hanya untuk admin sistem; admin perusahaan/cabang tidak melihat tarif lintas provider.
  if (!cakupan) metrik.push(
    {label:'Estimasi biaya',nilai:(formatManualCosts(costs,{ringkas:true}) ? `${formatManualCosts(costs,{ringkas:true})}${unpriced ? '*' : ''}` : null) || (summary?.calls ? 'Belum ada' : '—'),
      judul:formatManualCosts(costs) ? `Persis: ${formatManualCosts(costs)}` : undefined,
      seri:(data?.cost_timeline || []).filter(row=>row.currency==='USD').map(row=>row.estimated_cost==null ? null : Number(row.estimated_cost)),
      // Hanya USD yang dibandingkan; mata uang lain tidak dikonversi.
      perubahan:pemakaianSebanding ? dashboardDelta(biayaUsd,biayaUsd==null ? null : banding?.usage?.usd_cost) : null,
      tanpaBanding:banding && !pemakaianSebanding ? tipis('pemakaian') : null,
      catatan:unpriced ? `* ${number(unpriced)} panggilan belum punya tarif, jadi total ini sebagian.` : 'Tarif manual saat panggilan, bukan tagihan provider.'});
  return <div className="space-y-5">
    <DashboardFilters scope={scope} options={data?.branch_options || state.data?.branch_options || []} companies={data?.company_options || state.data?.company_options || []} onApply={changeScope} logUrl={dashboardLogUrl(data?.scope)} loading={loading} onRefresh={()=>setVersion(value=>value+1)} updatedAt={data?.scope.generated_at} cakupan={cakupan} />
    {loading && !data && <div role="status" className="space-y-5" aria-busy="true"><p className="sr-only">Memuat dashboard…</p>
      <div className="grid overflow-hidden rounded-xl border border-hairline bg-surface lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]"><div className="space-y-4 px-6 py-6"><div className="h-3 w-28 rounded bg-surface-soft" /><div className="h-14 w-40 rounded bg-surface-soft" /><div className="h-3 rounded bg-surface-soft" /><div className="h-3 w-3/4 rounded bg-surface-soft" /></div><div className="space-y-4 border-t border-hairline bg-surface-soft/60 px-6 py-6 lg:border-l lg:border-t-0">{[1,2,3,4].map(i=><div key={i} className="h-3 rounded bg-surface-cream-strong/60" />)}</div></div>
      <div className="grid rounded-xl border border-hairline bg-surface sm:grid-cols-2 xl:grid-cols-3">{[1,2,3].map(i=><div key={i} className="space-y-3 px-6 py-5"><div className="h-3 w-24 rounded bg-surface-soft" /><div className="h-9 w-32 rounded bg-surface-soft" /></div>)}</div>
    </div>}
    {!loading && state.error && <ResourceError title={state.error} onRetry={()=>setVersion(v=>v+1)} />}
    {data && <>
      <KondisiHariIni quotas={data.quotas} insidenTerbuka={insidenTerbuka}
        tautanInsiden={bisaBuka('error-alert') ? '/admin/error-alert' : null} tautanKuota={bisaBuka('kuota-ai') ? '/admin/kuota-ai' : null} />
      <RingkasanKesehatan data={data} pembanding={pembanding} labelAlasan={labelAlasan}
        alasan={data.reasons.map(row=>({...row,ke:langkahInsiden({reason_code:row.code},halamanTersedia).ke}))}
        tautanInsiden={bisaBuka('error-alert') ? '/admin/error-alert' : null} tautanLog={cakupan ? null : dashboardLogUrl(data.scope)} />
      <StripMetrik metrik={metrik} pembanding={pembanding} />
      <DashboardCharts data={data} cakupan={cakupan} />
      <RincianCabang baris={data.branch_breakdown} scope={data.scope} cakupan={cakupan} />
      <TabelPerWaktu data={data} cakupan={cakupan} scope={scope} loading={loading} onHalaman={offset=>changeScope({offset})} />
      {!cakupan && <p className="max-w-prose text-xs leading-relaxed text-muted">Batas USD memakai estimasi tarif manual yang tersimpan saat panggilan, bukan tagihan aktual. Tarif IDR atau panggilan tanpa estimasi tidak dikonversi ke USD dan ditandai sebagai pemakaian yang belum tercakup.</p>}
    </>}
  </div>;
}
