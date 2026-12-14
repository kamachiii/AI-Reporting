import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react';
import { api } from '../../services/api';
import { formatManualCosts } from '../../utils/aiUsage';
import { formatBiayaRingkas } from '../../utils/aiQuotaFormat';
import { nominalRingkas } from '../../utils/formatAngka';
import WorkspaceModal from './WorkspaceModal';
import ResourceError from '../Admin/common/ResourceError';

const number = (v) => (v ?? 0).toLocaleString('id-ID');
const tabs = [['overview','Ringkasan'],['history','Riwayat harian']];
const periods = [['today','Hari ini'],['month','Bulan ini'],['year','Tahun ini'],['all','Semua']];
const amount = (currency,value) => value == null ? 'Belum tersedia' : formatManualCosts([{currency,estimated_cost:value}],{ringkas:true});
const token = (v) => nominalRingkas(v ?? 0);
const angkaPersen = (p) => `${p>0 && p<1 ? '<1' : new Intl.NumberFormat('id-ID',{maximumFractionDigits:0}).format(Math.min(999,p))}%`;
const usd = (v) => formatBiayaRingkas(v, 'USD') ?? 'Belum tersedia';
const cycleLabels = { daily: 'harian', weekly: 'mingguan', monthly: 'bulanan' };
const subscriptionLabels = { active: 'Aktif', grace: 'Masa tenggang', expired: 'Berakhir', suspended: 'Ditangguhkan', scheduled: 'Terjadwal' };
const quotaDateTime = (value, timezone) => value ? new Intl.DateTimeFormat('id-ID', { timeZone: timezone || 'Asia/Jakarta', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) : 'Belum ditentukan';

export default function UsageModal({ open, onClose, branchCode }) {
  const [state,setState] = useState({key:null,data:null,error:''});
  const [view,setView] = useState('overview');
  // Bulan berjalan: rentang yang paling sering ditanyakan dan jarang kosong, berbeda dengan "hari ini".
  const [period,setPeriod] = useState('month');
  const [offset,setOffset] = useState(0);
  const [version,setVersion] = useState(0);
  const requestKey = `${branchCode}:${period}:${offset}:${version}`;
  useEffect(() => {
    if (!open) return;
    let active=true;
    api.getChatUsage(branchCode,{period,offset,limit:30}).then(data => {
      if (!data?.today || !data?.summary || !data?.history || !Array.isArray(data.daily)) throw new Error('Laporan pemakaian belum lengkap.');
      if (active) setState({key:requestKey,data,error:''});
    }).catch(() => { if (active) setState({key:requestKey,data:null,error:'Pemakaian belum berhasil dimuat'}); });
    return () => { active=false; };
  },[open,branchCode,period,offset,requestKey]);
  const loading=state.key!==requestKey;
  const data=loading ? null : state.data;
  const today=data?.today;
  const summary=data?.summary;
  const costs=summary?.costs || [];
  const knownCosts=costs.filter(c => c.currency && c.cache_priced_calls>0 && c.saved_cost != null);
  const totalKnownCalls=costs.reduce((sum,c) => sum+Number(c.cache_priced_calls || 0),0);
  const used=today?.quota_used_tokens ?? ((today?.reported_tokens || 0)+(today?.estimated_tokens || 0));
  const progress=today?.quota ? Math.min(100,Math.max(0,used/today.quota*100)) : 0;
  const maximum=Math.max(1,...(data?.daily || []).map(d => d.reported_tokens || 0));
  const selectedLabel=periods.find(([key])=>key===period)?.[1];
  const cycleLabel=cycleLabels[today?.quota_period] || 'harian';
  const quotaTimezone=today?.quota_timezone || 'Asia/Jakarta';
  const pilihPeriode=<div role="group" aria-label="Periode pemakaian" className="flex flex-wrap items-center gap-1">{periods.map(([key,label]) => <button key={key} type="button" aria-pressed={period===key} onClick={()=>{setPeriod(key);setOffset(0);}} className={`rounded-full px-3 py-1.5 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${period===key ? 'bg-ink font-medium text-canvas' : 'text-muted hover:bg-surface-card hover:text-ink'}`}>{label}</button>)}</div>;
  // Setiap batas yang benar-benar dipasang admin, paling penuh lebih dulu: "Tidak dibatasi" hanya bila tidak ada satu pun.
  const persenDari=(dipakai,batasNilai)=>Number(batasNilai)>0 ? Number(dipakai || 0)/Number(batasNilai)*100 : 0;
  const batas=today ? [
    today.quota != null && {kunci:'token',label:`Token ${cycleLabel}`,persen:progress,rincian:`Sisa ${token(today.remaining_tokens)} dari ${token(today.quota)} token`},
    today.daily_cost_quota_usd != null && {kunci:'biaya',label:`Biaya ${cycleLabel}`,persen:persenDari(today.daily_cost_used_usd,today.daily_cost_quota_usd),rincian:`${usd(today.daily_cost_used_usd)} dari ${usd(today.daily_cost_quota_usd)}`},
    today.monthly_cost_quota_usd != null && {kunci:'bulanan',label:'Anggaran biaya bulan ini',persen:persenDari(today.monthly_cost_usd,today.monthly_cost_quota_usd),rincian:`${usd(today.monthly_cost_usd)} dari ${usd(today.monthly_cost_quota_usd)}`},
  ].filter(Boolean).sort((a,b)=>b.persen-a.persen) : [];
  const sisaHabis=today?.remaining_tokens===0 || (today?.daily_cost_remaining_usd!=null && Number(today.daily_cost_remaining_usd)<=0) || (today?.monthly_cost_remaining_usd!=null && Number(today.monthly_cost_remaining_usd)<=0);
  const hemat=formatManualCosts(knownCosts.map(c=>({...c,estimated_cost:c.saved_cost})),{ringkas:true});
  const porsiAnda=Number(summary?.reported_tokens)>0 ? Math.min(100,Number(summary.user_reported_tokens || 0)/Number(summary.reported_tokens)*100) : 0;
  const muatUlang=<button type="button" aria-label="Muat ulang pemakaian" title="Muat ulang pemakaian" disabled={loading} onClick={()=>setVersion(v=>v+1)} className="rounded-lg p-2 text-muted hover:bg-surface-card hover:text-ink transition-colors disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40"><RefreshCw size={15} className={loading ? 'animate-spin motion-reduce:animate-none' : ''} aria-hidden="true" /></button>;
  return <WorkspaceModal open={open} onClose={onClose} sedang contentKey={`${view}:${period}:${offset}`} title="Pemakaian AI"
    tabs={{label:'Bagian pemakaian',items:tabs,aktif:view,onPilih:setView}} aksi={<span className="text-xs text-muted">Cabang {branchCode}</span>}
    contentClassName="min-h-[24rem] px-5 py-6 sm:px-8 sm:py-7">
    <div className="mb-7 flex items-center justify-between gap-3">{pilihPeriode}{muatUlang}</div>
    {loading && <p role="status" className="py-12 text-center text-sm text-muted">Memuat pemakaian…</p>}
    {!loading && state.error && <ResourceError title={state.error} onRetry={()=>setVersion(v=>v+1)} />}
    {today && summary && <>
      {view==='overview' && <div className="space-y-9">
        {today.subscription_state && today.subscription_state!=='active' && <p role="status" className={`rounded-lg px-4 py-3 text-xs ${today.subscription_state === 'grace' ? 'bg-surface-card text-body' : 'bg-warning/10 text-body'}`}>Langganan AI: {subscriptionLabels[today.subscription_state] || today.subscription_state}.{today.subscription_state === 'grace' ? ` Masa tenggang sampai ${quotaDateTime(today.subscription_ends_at, quotaTimezone)} ditambah ${number(today.subscription_grace_days)} hari.` : ''}{['expired','suspended','scheduled'].includes(today.subscription_state) ? ' Pertanyaan baru belum bisa dijawab AI; riwayat tetap bisa dilihat.' : ''}</p>}
        <section aria-labelledby="pemakaian-periode">
          <h3 id="pemakaian-periode" className="sr-only">Pemakaian {selectedLabel.toLowerCase()}</h3>
          <p className="font-serif text-5xl leading-none tracking-tight lining-nums tabular-nums text-ink sm:text-6xl">{token(summary.user_reported_tokens)}<span className="ml-3 font-sans text-base tracking-normal text-muted">token</span></p>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-body">dipakai pertanyaan Anda {selectedLabel.toLowerCase()}, dari <span className="tabular-nums text-ink">{token(summary.reported_tokens)}</span> token seluruh cabang.</p>
          <div className="mt-4 h-1.5 max-w-xl overflow-hidden rounded-full bg-surface-card" role="img" aria-label={`Porsi Anda ${angkaPersen(porsiAnda)} dari pemakaian cabang`}><div className="h-full rounded-full bg-primary" style={{width:`${Math.max(porsiAnda>0 ? 1 : 0,porsiAnda)}%`}} /></div>
          <p className="mt-2 text-xs text-muted tabular-nums">{angkaPersen(porsiAnda)} dari pemakaian cabang · {number(summary.calls)} permintaan ke AI</p>
          <p className="mt-5 max-w-xl text-xs leading-relaxed text-muted">Token adalah satuan teks yang dibaca dan ditulis AI; jawaban yang besar atau berlanjut memakai lebih banyak.{(summary.estimated_tokens>0 || !summary.usage_complete) ? ` Sekitar ${token(summary.estimated_tokens)} token masih perkiraan.` : ''}</p>
        </section>
        <section aria-labelledby="pemakaian-kuota" className="grid gap-x-8 gap-y-3 border-t border-hairline pt-6 sm:grid-cols-[9rem_minmax(0,1fr)]">
          <h3 id="pemakaian-kuota" className="text-sm font-medium text-ink">Kuota cabang</h3>
          <div className="min-w-0">
            {!batas.length ? <p className="text-sm text-body">Tidak dibatasi. <span className="text-muted">Admin belum memasang batas token atau biaya.</span></p>
            : <ul className="space-y-4">{batas.map(b => <li key={b.kunci} className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-4 gap-y-1.5">
              <span className="text-sm text-body">{b.label}</span>
              <span className="text-sm font-medium tabular-nums text-ink">{angkaPersen(b.persen)}</span>
              <div className="col-span-2 h-1.5 overflow-hidden rounded-full bg-surface-card" role="progressbar" aria-label={`${b.label} terpakai`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(Math.min(100,b.persen))} aria-valuetext={b.rincian}><div className={`h-full rounded-full ${b.persen>=100 ? 'bg-error' : b.persen>=80 ? 'bg-warning' : 'bg-primary'}`} style={{width:`${Math.min(100,Math.max(b.persen>0 ? 1 : 0,b.persen))}%`}} /></div>
              <span className="col-span-2 text-xs text-muted tabular-nums">{b.rincian}</span>
            </li>)}</ul>}
            {sisaHabis && <p className="mt-3 text-xs text-error">Kuota habis. Pertanyaan baru bisa diajukan lagi setelah kuota direset atau dinaikkan admin.</p>}
            {batas.length>0 && <p className="mt-4 text-xs text-muted">Dipakai bersama semua pengguna cabang. Direset {quotaDateTime(today.quota_window_end || today.reset_at, quotaTimezone)}.</p>}
          </div>
        </section>
        <details className="group border-t border-hairline pt-5">
          <summary className="flex cursor-pointer list-none items-center gap-2 rounded text-sm text-body hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 [&::-webkit-details-marker]:hidden"><ChevronRight size={15} aria-hidden="true" className="shrink-0 text-muted transition-transform group-open:rotate-90" /><span>Rincian biaya dan penghematan <span className="text-muted">(estimasi)</span></span></summary>
          <div className="mt-5 space-y-5 text-xs text-muted sm:pl-6">
            <dl className="grid gap-5 sm:grid-cols-2">
              <div><dt>Estimasi biaya {selectedLabel.toLowerCase()}</dt><dd className="mt-1 text-lg tabular-nums text-ink" title={formatManualCosts(costs) || undefined}>{formatManualCosts(costs,{ringkas:true}) || 'Belum tersedia'}</dd></div>
              <div><dt>Hemat dari input yang dipakai ulang</dt><dd className="mt-1 text-lg tabular-nums text-ink">{hemat || 'Belum dapat dihitung'}</dd><dd className="mt-1">{number(totalKnownCalls)} dari {number(summary.calls)} permintaan punya rincian untuk dibandingkan.</dd></div>
            </dl>
            {knownCosts.length>0 && <div className="overflow-x-auto"><table className="w-full text-xs"><thead className="text-muted"><tr className="border-b border-hairline"><th scope="col" className="py-2 pr-3 text-left font-medium">Mata uang</th><th scope="col" className="px-3 py-2 text-right font-medium">Tanpa tarif cache</th><th scope="col" className="px-3 py-2 text-right font-medium">Dengan tarif cache</th><th scope="col" className="py-2 pl-3 text-right font-medium">Hemat</th></tr></thead><tbody>{knownCosts.map(c=><tr key={c.currency} className="border-b border-hairline-soft tabular-nums text-body"><td className="py-2 pr-3">{c.currency}</td><td className="px-3 py-2 text-right whitespace-nowrap">{amount(c.currency,c.baseline_cache_cost)}</td><td className="px-3 py-2 text-right whitespace-nowrap">{amount(c.currency,c.cache_eligible_cost)}</td><td className="py-2 pl-3 text-right whitespace-nowrap">{amount(c.currency,c.saved_cost)}</td></tr>)}</tbody></table></div>}
            {knownCosts.some(c=>Number(c.extra_cache_cost)>0) && <p className="text-primary-active">Ada tarif cache yang lebih mahal dari input biasa: tambahan {formatManualCosts(knownCosts.filter(c=>Number(c.extra_cache_cost)>0).map(c=>({...c,estimated_cost:c.extra_cache_cost})),{ringkas:true})}, tidak dihitung sebagai penghematan.</p>}
            <dl className="divide-y divide-hairline-soft">{[['Input baru terdata',summary.fresh_input_tokens],['Input cache terdata',summary.cached_input_tokens],['Permintaan tanpa rincian cache',summary.cache_unknown_calls],['Permintaan perhitungan lama',summary.legacy_calls],['Permintaan tanpa tarif cache khusus',summary.cache_fallback_calls]].map(([label,value])=><div key={label} className="flex justify-between gap-4 py-2"><dt>{label}</dt><dd className="tabular-nums text-body">{number(value)}</dd></div>)}</dl>
            <p className="leading-relaxed">Biaya memakai tarif manual dalam USD, bukan tagihan provider. Penghematan dibandingkan tarif input biasa; nilai cache yang tidak diketahui tidak dianggap nol. Semua token, termasuk cache, tetap masuk kuota.{today.usd_cost_unknown_calls>0 ? ` ${number(today.usd_cost_unknown_calls)} permintaan belum punya estimasi USD.` : ''}{costs.some(c=>c.unpriced_calls>0) ? ' Sebagian permintaan belum punya tarif atau rincian pemakaian.' : ''}</p>
          </div>
        </details>
        {period==='all' && summary.first_recorded_at && <p className="text-xs text-muted">Pencatatan pemakaian cabang ini dimulai {new Date(summary.first_recorded_at).toLocaleDateString('id-ID',{day:'numeric',month:'long',year:'numeric',timeZone:'Asia/Jakarta'})}.</p>}
      </div>}
      {view==='history' && <div className="space-y-4"><h3 className="sr-only">Riwayat {selectedLabel.toLowerCase()}</h3><p className="text-xs text-muted">Hanya tanggal yang ada permintaan ke AI, waktu WIB.</p>{!data.daily.length ? <p className="py-12 text-center text-sm text-muted">Belum ada pemakaian {selectedLabel.toLowerCase()}. Coba periode yang lebih panjang.</p> : <div className="overflow-x-auto"><table className="w-full text-xs"><thead className="text-muted"><tr className="border-b border-hairline"><th scope="col" className="px-4 py-3 text-left font-medium">Tanggal</th><th scope="col" className="px-4 py-3 text-right font-medium">Token</th><th scope="col" className="px-4 py-3 text-right font-medium">Perkiraan</th><th scope="col" className="px-4 py-3 text-right font-medium">Estimasi biaya</th></tr></thead><tbody>{data.daily.map(day=><tr key={day.date} className="border-b border-hairline-soft"><td className="p-4 whitespace-nowrap tabular-nums">{new Date(`${day.date}T00:00:00`).toLocaleDateString('id-ID',{day:'numeric',month:'short',year:'numeric'})}</td><td className="p-4 min-w-36 text-right tabular-nums">{number(day.reported_tokens)}<div aria-hidden="true" className="mt-2 h-1 rounded-full bg-surface-soft"><div className="h-full rounded-full bg-primary/60" style={{width:`${Math.max(0,day.reported_tokens/maximum*100)}%`}} /></div></td><td className="p-4 text-right tabular-nums">{day.estimated_tokens ? `≈${number(day.estimated_tokens)}` : '—'}</td><td className="p-4 whitespace-nowrap text-right tabular-nums" title={formatManualCosts(data.daily_costs.filter(c=>c.date===day.date)) || undefined}>{formatManualCosts(data.daily_costs.filter(c=>c.date===day.date),{ringkas:true}) || 'Belum tersedia'}</td></tr>)}</tbody></table></div>}<div className="flex flex-wrap items-center justify-between gap-3"><p className="text-[11px] text-muted tabular-nums">{data.daily.length ? `${offset+1}–${offset+data.daily.length}` : '0'} dari {number(data.history.total_days)} hari</p><div className="flex gap-2"><button type="button" aria-label="Halaman riwayat sebelumnya" title="Halaman riwayat sebelumnya" disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-30))} className="rounded-lg border border-hairline p-2.5 disabled:opacity-30 focus-visible:ring-2 focus-visible:ring-primary/40"><ChevronLeft size={15} aria-hidden="true" /></button><button type="button" aria-label="Halaman riwayat berikutnya" title="Halaman riwayat berikutnya" disabled={!data.history.has_more} onClick={()=>setOffset(offset+30)} className="rounded-lg border border-hairline p-2.5 disabled:opacity-30 focus-visible:ring-2 focus-visible:ring-primary/40"><ChevronRight size={15} aria-hidden="true" /></button></div></div></div>}
    </>}
  </WorkspaceModal>;
}
