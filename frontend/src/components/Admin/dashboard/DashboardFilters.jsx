import { useRef,useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowUpRight,Building2,CalendarDays,ChevronDown } from 'lucide-react';
import { dashboardPeriods,dashboardRangeLabel } from '../../../utils/adminDashboard';
import BranchScopeModal from './BranchScopeModal';
import DashboardDateRangeModal from './DashboardDateRangeModal';
import {kelasPil} from '../../../utils/adminUi';
import TombolMuatUlang from '../common/TombolMuatUlang';

const control='inline-flex h-9 min-w-0 items-center justify-center gap-2 rounded-lg border border-hairline bg-surface px-3 text-xs transition-colors hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40';

export default function DashboardFilters({scope,options,companies,onApply,logUrl,loading,onRefresh,updatedAt,cakupan}) {
  const [modal,setModal]=useState(null);
  const branchOpener=useRef(null),dateOpener=useRef(null);
  const companyName=companies.find(row=>row.code===scope.company_code)?.name || scope.company_code;
  const count=scope.branch_codes.length || (scope.branch_code ? 1 : 0);
  // Tanpa pilihan cabang, admin cabang tetap hanya melihat wilayahnya, bukan seluruh cabang.
  const semuaCabang=cakupan?.wilayah ? `Wilayah ${cakupan.wilayah.join(', ')}` : 'Seluruh cabang';
  const period=scope.period==='custom' ? dashboardRangeLabel(scope.date_from,scope.date_to) : dashboardPeriods.find(([key])=>key===scope.period)?.[1];
  // Admin perusahaan/cabang tidak bisa membuka Log Aktivitas (tab itu khusus
  // admin sistem), jadi tautannya tidak ditampilkan untuk mereka.
  const bolehLog=!cakupan;
  const closeModal=()=>{const opener=modal==='branches' ? branchOpener : dateOpener;setModal(null);requestAnimationFrame(()=>opener.current?.focus());};
  return <section className="rounded-xl border border-hairline bg-surface" aria-label="Filter dashboard">
    <div className="flex flex-wrap items-center justify-between gap-3 px-3 py-3">
      <nav aria-label="Periode dashboard" className="flex min-w-0 flex-wrap gap-1">{dashboardPeriods.map(([value,label])=>value==='custom' ?
        <button key={value} ref={dateOpener} type="button" aria-label="Rentang lain" aria-haspopup="dialog" aria-pressed={scope.period==='custom'} disabled={loading} onClick={()=>setModal('dates')} title={scope.period==='custom' ? period : 'Pilih tanggal mulai dan akhir'} className={`${kelasPil(scope.period==='custom')} max-w-60`}><CalendarDays size={14} className="shrink-0" aria-hidden="true" /><span className="truncate">{scope.period==='custom' ? period : label}</span><ChevronDown size={12} className="shrink-0" aria-hidden="true" /></button> :
        <button key={value} type="button" aria-pressed={scope.period===value} disabled={loading} onClick={()=>{if(scope.period!==value)onApply({period:value});}} className={kelasPil(scope.period===value)}>{label}</button>)}</nav>
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <button ref={branchOpener} type="button" aria-label="Pilih perusahaan dan cabang" aria-haspopup="dialog" disabled={loading} onClick={()=>setModal('branches')} title={`${companyName || 'Semua perusahaan'} · ${count ? `${count} cabang dipilih` : semuaCabang}`} className={`${control} max-w-[11rem] sm:max-w-64`}><Building2 size={14} className="shrink-0 text-primary" aria-hidden="true" /><span className="truncate"><span className="sm:hidden">Cabang</span><span className="hidden sm:inline">{companyName || 'Perusahaan & cabang'}</span></span>{count>0 && <span className="shrink-0 rounded bg-primary/10 px-1.5 py-0.5 font-mono text-[10px] text-primary-active tabular-nums">{count}</span>}<ChevronDown size={12} className="shrink-0 text-muted" aria-hidden="true" /></button>
        {bolehLog && (loading ? <button type="button" disabled className={control}>Buka Log<ArrowUpRight size={13} aria-hidden="true" /></button> : <Link to={logUrl} className={control}>Buka Log<ArrowUpRight size={13} aria-hidden="true" /></Link>)}
        <TombolMuatUlang ringkas onClick={onRefresh} sibuk={loading} label="Muat ulang dashboard" />
      </div>
    </div>
    <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t border-hairline-soft px-3 py-2 text-[10px] text-muted"><p className="min-w-0 break-words">{period} · {companyName || 'Semua perusahaan'} · {count ? `${count} cabang` : semuaCabang} · WIB{loading && <span role="status"> · Memuat…</span>}</p>{updatedAt && <time dateTime={updatedAt} className="shrink-0 font-mono tabular-nums"><span className="hidden sm:inline">Diperbarui </span>{new Intl.DateTimeFormat('id-ID',{timeZone:'Asia/Jakarta',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).format(new Date(updatedAt))}</time>}</div>
    {modal==='branches' && <BranchScopeModal value={scope} options={options} companies={companies} onClose={closeModal} onConfirm={value=>{closeModal();onApply({...value,branch_code:''});}} />}
    {modal==='dates' && <DashboardDateRangeModal scope={scope} onClose={closeModal} onApply={value=>{closeModal();onApply({...value,period:'custom'});}} />}
  </section>;
}
