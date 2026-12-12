import { useEffect, useState } from 'react';
import { CalendarDays, ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react';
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
const usd = (v) => formatBiayaRingkas(v, 'USD') ?? 'Belum tersedia';
const cycleLabels = { daily: 'harian', weekly: 'mingguan', monthly: 'bulanan' };
const subscriptionLabels = { active: 'Aktif', grace: 'Masa tenggang', expired: 'Berakhir', suspended: 'Ditangguhkan', scheduled: 'Terjadwal' };
const quotaDateTime = (value, timezone) => value ? new Intl.DateTimeFormat('id-ID', { timeZone: timezone || 'Asia/Jakarta', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) : 'Belum ditentukan';
const navButton = 'rounded-md px-3 py-2 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40';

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
  const sisaHabis=today?.remaining_tokens===0 || (today?.daily_cost_remaining_usd!=null && Number(today.daily_cost_remaining_usd)<=0) || (today?.monthly_cost_remaining_usd!=null && Number(today.monthly_cost_remaining_usd)<=0);
  const hemat=formatManualCosts(knownCosts.map(c=>({...c,estimated_cost:c.saved_cost})),{ringkas:true});
  const maximum=Math.max(1,...(data?.daily || []).map(d => d.reported_tokens || 0));
  const selectedLabel=periods.find(([key])=>key===period)?.[1];
  const cycleLabel=cycleLabels[today?.quota_period] || 'harian';
  const quotaTimezone=today?.quota_timezone || 'Asia/Jakarta';
  return <WorkspaceModal open={open} onClose={onClose} fullHeight contentKey={`${view}:${period}:${offset}`} title="Pemakaian AI" subtitle="Seberapa banyak AI dipakai di cabang ini, dan sisa kuotanya hari ini.">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <nav aria-label="Bagian pemakaian" className="inline-flex gap-1 rounded-lg border border-hairline bg-surface-soft p-1">{tabs.map(([key,label]) => <button key={key} type="button" aria-current={view===key ? 'page' : undefined} onClick={()=>setView(key)} className={`${navButton} ${view===key ? 'bg-surface text-ink shadow-kartu' : 'text-muted hover:text-ink'}`}>{label}</button>)}</nav>
      <button type="button" aria-label="Muat ulang pemakaian" title="Muat ulang pemakaian" disabled={loading} onClick={()=>setVersion(v=>v+1)} className="rounded-lg border border-hairline p-2.5 text-muted hover:bg-surface transition-colors disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40"><RefreshCw size={15} className={loading ? 'animate-spin motion-reduce:animate-none' : ''} aria-hidden="true" /></button>
    </div>
    {loading && <p role="status" className="py-12 text-center text-sm text-muted">Memuat pemakaian…</p>}
    {!loading && state.error && <ResourceError title={state.error} onRetry={()=>setVersion(v=>v+1)} />}
    {today && summary && view==='overview' && <section aria-labelledby="pemakaian-kuota" className="rounded-xl border border-hairline bg-surface p-5 sm:p-6">
      {today.subscription_state && today.subscription_state!=='active' && <p role="status" className={`mb-4 rounded-lg border px-3 py-2 text-xs ${today.subscription_state === 'grace' ? 'border-hairline bg-surface-soft text-body' : 'border-warning/40 bg-warning/10 text-body'}`}>Langganan AI: {subscriptionLabels[today.subscription_state] || today.subscription_state}.{today.subscription_state === 'grace' ? ` Masa tenggang sampai ${quotaDateTime(today.subscription_ends_at, quotaTimezone)} ditambah ${number(today.subscription_grace_days)} hari.` : ''}{['expired','suspended','scheduled'].includes(today.subscription_state) ? ' Pertanyaan baru belum bisa dijawab AI; riwayat tetap bisa dilihat.' : ''}</p>}
      <h3 id="pemakaian-kuota" className="text-sm font-medium text-ink">Kuota {cycleLabel} cabang</h3>
      {today.quota == null ? <>
        <p className="mt-2 font-serif text-3xl lining-nums">Tidak dibatasi</p>
        <p className="mt-1 text-xs text-muted">Admin belum memasang batas token untuk cabang ini.</p>
      </> : <>
        <p className="mt-2 font-serif text-4xl lining-nums tabular-nums">{Math.round(progress)}%<span className="ml-2 font-sans text-sm text-muted">terpakai</span></p>
        <div className="mt-3 h-2 overflow-hidden rounded-full bg-surface-soft" role="progressbar" aria-label={`Kuota token ${cycleLabel} terpakai`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress)} aria-valuetext={`${number(used)} dari ${number(today.quota)} token`}><div className={`h-full rounded-full ${progress>=100 ? 'bg-error' : progress>=80 ? 'bg-warning' : 'bg-primary'}`} style={{width:`${progress}%`}} /></div>
        <p className="mt-2 text-xs text-muted">Sisa {token(today.remaining_tokens)} dari {token(today.quota)} token.</p>
      </>}
      {(today.daily_cost_quota_usd != null || today.monthly_cost_quota_usd != null) && <dl className="mt-4 grid gap-3 border-t border-hairline pt-4 text-xs sm:grid-cols-2">
        {today.daily_cost_quota_usd != null && <div><dt className="text-muted">Batas biaya {cycleLabel}</dt><dd className="mt-1 tabular-nums text-ink">{usd(today.daily_cost_used_usd)} dari {usd(today.daily_cost_quota_usd)}</dd></div>}
        {today.monthly_cost_quota_usd != null && <div><dt className="text-muted">Anggaran biaya bulanan</dt><dd className="mt-1 tabular-nums text-ink">{usd(today.monthly_cost_usd)} dari {usd(today.monthly_cost_quota_usd)}</dd></div>}
      </dl>}
      {sisaHabis && <p className="mt-3 text-xs text-error">Kuota habis. Pertanyaan baru bisa diajukan lagi setelah kuota diperbarui atau dinaikkan admin.</p>}
      {(today.quota != null || today.daily_cost_quota_usd != null || today.monthly_cost_quota_usd != null) && <p className="mt-4 text-[11px] text-muted">Dipakai bersama semua pengguna cabang. Diperbarui {quotaDateTime(today.quota_window_end || today.reset_at, quotaTimezone)}.</p>}
    </section>}
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline pb-4"><div className="grid w-full grid-cols-4 gap-1 sm:w-auto sm:flex sm:flex-wrap sm:items-center sm:gap-2"><CalendarDays size={15} className="hidden sm:block text-muted mr-1" aria-hidden="true" />{periods.map(([key,label]) => <button key={key} type="button" aria-pressed={period===key} onClick={()=>{setPeriod(key);setOffset(0);}} className={`rounded-lg border px-2 sm:px-3 py-2 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${period===key ? 'border-primary/40 bg-primary/5 font-medium text-primary-active' : 'border-transparent text-muted hover:bg-surface-soft'}`}>{label}</button>)}</div><span className="text-[11px] text-muted">Cabang {branchCode} · waktu WIB</span></div>
    {today && summary && <>
      {view==='overview' && <div className="space-y-4">
        <section aria-labelledby="pemakaian-periode" className="rounded-xl border border-hairline bg-surface p-5 sm:p-6">
          <h3 id="pemakaian-periode" className="text-sm font-medium text-ink">Pemakaian {selectedLabel.toLowerCase()}</h3>
          <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
            <div><dt className="text-xs text-muted">Dari pertanyaan Anda</dt><dd className="mt-1 font-serif text-3xl lining-nums tabular-nums">{token(summary.user_reported_tokens)}</dd><dd className="text-[11px] text-muted">token</dd></div>
            <div><dt className="text-xs text-muted">Seluruh cabang</dt><dd className="mt-1 font-serif text-3xl lining-nums tabular-nums">{token(summary.reported_tokens)}</dd><dd className="text-[11px] text-muted">token</dd></div>
            <div><dt className="text-xs text-muted">Permintaan ke AI</dt><dd className="mt-1 font-serif text-3xl lining-nums tabular-nums">{number(summary.calls)}</dd><dd className="text-[11px] text-muted">seluruh cabang</dd></div>
          </dl>
          <p className="mt-4 text-xs leading-relaxed text-muted">Token adalah satuan teks yang dibaca dan ditulis AI. Pertanyaan yang hasilnya besar atau berlanjut memakai lebih banyak token.{(summary.estimated_tokens>0 || !summary.usage_complete) ? ` Sekitar ${token(summary.estimated_tokens)} token masih berupa perkiraan.` : ''}</p>
        </section>
        <details className="group rounded-xl border border-hairline bg-surface">
          <summary className="cursor-pointer rounded-xl px-5 py-4 text-sm font-medium text-ink focus-visible:ring-2 focus-visible:ring-primary/40">Rincian biaya dan penghematan <span className="font-normal text-muted">(estimasi)</span></summary>
          <div className="space-y-4 border-t border-hairline px-5 py-4 text-xs text-muted">
            <dl className="grid gap-4 sm:grid-cols-2">
              <div><dt>Estimasi biaya {selectedLabel.toLowerCase()}</dt><dd className="mt-1 text-lg tabular-nums text-ink" title={formatManualCosts(costs) || undefined}>{formatManualCosts(costs,{ringkas:true}) || 'Belum tersedia'}</dd></div>
              <div><dt>Hemat dari input yang dipakai ulang</dt><dd className="mt-1 text-lg tabular-nums text-ink">{hemat || 'Belum dapat dihitung'}</dd><dd className="mt-1">{number(totalKnownCalls)} dari {number(summary.calls)} permintaan punya rincian untuk dibandingkan.</dd></div>
            </dl>
            {knownCosts.length>0 && <div className="overflow-x-auto rounded-lg border border-hairline"><table className="w-full text-xs"><thead className="bg-surface-soft"><tr><th scope="col" className="p-3 text-left font-medium">Mata uang</th><th scope="col" className="p-3 text-right font-medium">Tanpa tarif cache</th><th scope="col" className="p-3 text-right font-medium">Dengan tarif cache</th><th scope="col" className="p-3 text-right font-medium">Hemat</th></tr></thead><tbody>{knownCosts.map(c=><tr key={c.currency} className="border-t border-hairline tabular-nums text-body"><td className="p-3">{c.currency}</td><td className="p-3 text-right whitespace-nowrap">{amount(c.currency,c.baseline_cache_cost)}</td><td className="p-3 text-right whitespace-nowrap">{amount(c.currency,c.cache_eligible_cost)}</td><td className="p-3 text-right whitespace-nowrap">{amount(c.currency,c.saved_cost)}</td></tr>)}</tbody></table></div>}
            {knownCosts.some(c=>Number(c.extra_cache_cost)>0) && <p className="text-primary-active">Ada tarif cache yang lebih mahal dari input biasa: tambahan {formatManualCosts(knownCosts.filter(c=>Number(c.extra_cache_cost)>0).map(c=>({...c,estimated_cost:c.extra_cache_cost})),{ringkas:true})}, tidak dihitung sebagai penghematan.</p>}
            <dl className="divide-y divide-hairline">{[['Input baru terdata',summary.fresh_input_tokens],['Input cache terdata',summary.cached_input_tokens],['Permintaan tanpa rincian cache',summary.cache_unknown_calls],['Permintaan perhitungan lama',summary.legacy_calls],['Permintaan tanpa tarif cache khusus',summary.cache_fallback_calls]].map(([label,value])=><div key={label} className="flex justify-between gap-4 py-2"><dt>{label}</dt><dd className="tabular-nums text-body">{number(value)}</dd></div>)}</dl>
            <p className="leading-relaxed">Biaya memakai tarif manual dalam USD, bukan tagihan provider. Penghematan dibandingkan tarif input biasa; nilai cache yang tidak diketahui tidak dianggap nol. Semua token, termasuk cache, tetap masuk kuota.{today.usd_cost_unknown_calls>0 ? ` ${number(today.usd_cost_unknown_calls)} permintaan belum punya estimasi USD.` : ''}{costs.some(c=>c.unpriced_calls>0) ? ' Sebagian permintaan belum punya tarif atau rincian pemakaian.' : ''}</p>
          </div>
        </details>
        {period==='all' && summary.first_recorded_at && <p className="text-[11px] text-muted">Pencatatan pemakaian cabang ini dimulai {new Date(summary.first_recorded_at).toLocaleDateString('id-ID',{day:'numeric',month:'long',year:'numeric',timeZone:'Asia/Jakarta'})}.</p>}
      </div>}
      {view==='history' && <div className="space-y-3"><div className="flex items-end justify-between gap-3"><h3 className="font-serif text-xl">Riwayat {selectedLabel.toLowerCase()}</h3><span className="text-[11px] text-muted tabular-nums">{number(data.history.total_days)} hari tercatat</span></div><p className="text-xs text-muted">Hanya tanggal yang ada permintaan ke AI.</p>{!data.daily.length ? <p className="rounded-xl border border-dashed border-hairline p-8 text-center text-sm text-muted">Belum ada pemakaian {selectedLabel.toLowerCase()}. Coba periode yang lebih panjang.</p> : <div className="overflow-x-auto rounded-xl border border-hairline bg-surface"><table className="w-full text-xs"><thead className="bg-surface-soft text-muted"><tr><th scope="col" className="px-4 py-3 text-left font-medium">Tanggal</th><th scope="col" className="px-4 py-3 text-right font-medium">Token</th><th scope="col" className="px-4 py-3 text-right font-medium">Perkiraan</th><th scope="col" className="px-4 py-3 text-right font-medium">Estimasi biaya</th></tr></thead><tbody>{data.daily.map(day=><tr key={day.date} className="border-t border-hairline"><td className="p-4 whitespace-nowrap tabular-nums">{new Date(`${day.date}T00:00:00`).toLocaleDateString('id-ID',{day:'numeric',month:'short',year:'numeric'})}</td><td className="p-4 min-w-36 text-right tabular-nums">{number(day.reported_tokens)}<div aria-hidden="true" className="mt-2 h-1 rounded-full bg-surface-soft"><div className="h-full rounded-full bg-primary/60" style={{width:`${Math.max(0,day.reported_tokens/maximum*100)}%`}} /></div></td><td className="p-4 text-right tabular-nums">{day.estimated_tokens ? `≈${number(day.estimated_tokens)}` : '—'}</td><td className="p-4 whitespace-nowrap text-right tabular-nums" title={formatManualCosts(data.daily_costs.filter(c=>c.date===day.date)) || undefined}>{formatManualCosts(data.daily_costs.filter(c=>c.date===day.date),{ringkas:true}) || 'Belum tersedia'}</td></tr>)}</tbody></table></div>}<div className="flex flex-wrap items-center justify-between gap-3"><p className="text-[11px] text-muted tabular-nums">{data.daily.length ? `${offset+1}–${offset+data.daily.length}` : '0'} dari {number(data.history.total_days)} hari</p><div className="flex gap-2"><button type="button" aria-label="Halaman riwayat sebelumnya" title="Halaman riwayat sebelumnya" disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-30))} className="rounded-lg border border-hairline p-2.5 disabled:opacity-30 focus-visible:ring-2 focus-visible:ring-primary/40"><ChevronLeft size={15} aria-hidden="true" /></button><button type="button" aria-label="Halaman riwayat berikutnya" title="Halaman riwayat berikutnya" disabled={!data.history.has_more} onClick={()=>setOffset(offset+30)} className="rounded-lg border border-hairline p-2.5 disabled:opacity-30 focus-visible:ring-2 focus-visible:ring-primary/40"><ChevronRight size={15} aria-hidden="true" /></button></div></div></div>}
    </>}
  </WorkspaceModal>;
}
