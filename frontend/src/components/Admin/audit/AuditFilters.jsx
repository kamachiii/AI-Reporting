import {useId,useRef,useState} from 'react';
import {Search,SlidersHorizontal,Building2,ChevronDown,X,RotateCcw,CalendarDays} from 'lucide-react';
import WorkspaceModal from '../../User/WorkspaceModal';
import BranchScopeModal from '../dashboard/BranchScopeModal';
import DashboardDateRangeModal from '../dashboard/DashboardDateRangeModal';
import AuditFilterPicker from './AuditFilterPicker';
import {dashboardPeriods,dashboardRangeLabel} from '../../../utils/adminDashboard';
import {auditAppliedCount,auditCategoryLabel,auditControl as control,auditStates,auditFilterChips,auditSumber} from '../../../utils/auditLog';
import {kelasPil} from '../../../utils/adminUi';
import TombolMuatUlang from '../common/TombolMuatUlang';

function toggleValue(values,value) {
  return values.includes(value) ? values.filter(item=>item!==value) : [...values,value];
}

function AdvancedFilter({scope,options,onApply,onClose}) {
  const [draft,setDraft]=useState({result_statuses:scope.result_statuses,statuses:scope.statuses,categories:scope.categories,providers:scope.providers});
  const [picker,setPicker]=useState('');
  const pickerId=useId();
  const pickers=[['categories','Kategori',options?.categories],['providers','Provider AI',options?.providers]];
  const activePicker=pickers.find(([key])=>key===picker);
  const statuses=[...auditStates,...draft.statuses.map(value=>[`legacy:${value}`,`Status asli: ${value}`])];
  const toggleStatus=value=>setDraft(previous=>value.startsWith('legacy:')
    ? {...previous,result_statuses:[],statuses:toggleValue(previous.statuses,value.slice(7))}
    : {...previous,statuses:[],result_statuses:toggleValue(previous.result_statuses,value)});
  const resetDraft=()=>setDraft({result_statuses:[],statuses:[],categories:[],providers:[]});
  const pickerSummary=(key,values)=>values.length===0
    ? key==='categories' ? 'Semua kategori' : 'Semua provider'
    : values.length===1 ? key==='categories' ? auditCategoryLabel(values[0]) : values[0]
    : `${values.length} dipilih`;
  return <WorkspaceModal open onClose={onClose} title="Filter aktivitas" subtitle="Dalam satu kelompok, pilihan cocokkan salah satu. Kelompok berbeda saling mempersempit hasil." compact narrow contentClassName="px-5 py-4 sm:px-8 space-y-4"
    footer={<div className="flex flex-wrap items-center justify-between gap-3"><button type="button" className="rounded px-1 py-2 text-xs text-muted hover:text-body focus-visible:ring-2 focus-visible:ring-primary/40" onClick={resetDraft}>Reset pilihan</button><div className="flex gap-2"><button type="button" className={control} onClick={onClose}>Batal</button><button type="button" className={`${control} border-primary/30 bg-primary/5 text-primary-active`} onClick={()=>onApply(draft)}>Terapkan filter</button></div></div>}>
    <fieldset><legend className="mb-1 text-xs font-medium text-body">Status hasil</legend><p className="mb-3 text-[10px] leading-relaxed text-muted">Pilih satu atau beberapa status. Tanpa pilihan berarti semua status.</p><div className="grid grid-cols-2 gap-2 sm:grid-cols-3" aria-label="Status hasil log">
      {statuses.map(([key,label])=>{
        const legacy=key.startsWith('legacy:');
        const checked=legacy ? draft.statuses.includes(key.slice(7)) : draft.result_statuses.includes(key);
        return <label key={key} className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-2 text-[11px] transition-colors focus-within:ring-2 focus-within:ring-primary/40 ${checked ? 'border-primary/40 bg-primary/5 text-primary-active' : 'border-hairline bg-surface text-body hover:bg-canvas'}`}><input type="checkbox" value={key} checked={checked} onChange={()=>toggleStatus(key)} className="h-4 w-4 shrink-0 accent-primary"/><span className="min-w-0 break-words">{label}</span></label>;
      })}
    </div></fieldset>
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2">{pickers.map(([key,label])=>{const values=draft[key];return <button key={key} type="button" aria-label={`Pilih ${label.toLowerCase()} log`} aria-expanded={picker===key} aria-controls={picker===key ? pickerId : undefined} onClick={()=>setPicker(previous=>previous===key ? '' : key)} className={`flex min-w-0 items-center justify-between gap-2 rounded-xl border px-3 py-3 text-left transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${picker===key ? 'border-primary/40 bg-primary/5' : 'border-hairline bg-surface hover:bg-canvas'}`}><span className="min-w-0"><span className="block text-[11px] text-muted">{label}</span><span className="mt-1 block truncate text-xs font-medium text-body" title={values.join(', ') || undefined}>{pickerSummary(key,values)}</span></span><ChevronDown size={14} aria-hidden="true" className={`shrink-0 text-muted transition-transform ${picker===key ? 'rotate-180' : ''}`}/></button>;})}</div>
      {activePicker && <div id={pickerId}><AuditFilterPicker key={picker} kind={activePicker[0]==='categories' ? 'category' : 'provider'} label={activePicker[1]} values={activePicker[2]} value={draft[activePicker[0]]} onChange={value=>setDraft(previous=>({...previous,[activePicker[0]]:value}))}/></div>}
    </div>
  </WorkspaceModal>;
}

const sumberLabels={pengguna:'Pengguna',uji:'Uji',semua:'Semua'};

export default function AuditFilters({scope,options,optionsError,loading,onChange,onSearch,onRefresh,onReset,sumberTampil=true}) {
  const [modal,setModal]=useState('');
  const [search,setSearch]=useState({scope:scope.q,value:scope.q});
  const query=search.scope===scope.q ? search.value : scope.q;
  const opener=useRef(null),filterButton=useRef(null);
  const open=(name,event)=>{opener.current=event.currentTarget;setModal(name);};
  const close=()=>{setModal('');requestAnimationFrame(()=>{if(opener.current?.isConnected)opener.current.focus({preventScroll:true});});};
  const company=options?.company_options?.find(item=>item.code===scope.company_code);
  const branchCount=scope.branch_codes.length+(scope.branch_code && !scope.branch_codes.includes(scope.branch_code) ? 1 : 0);
  const count=auditAppliedCount(scope);
  const chips=auditFilterChips(scope);
  const dates=scope.legacy_range && (!scope.date_from || !scope.date_to) ? `${scope.date_from ? `Sejak ${scope.date_from}` : `Sampai ${scope.date_to}`}` : dashboardRangeLabel(scope.date_from,scope.date_to);
  const period=scope.period==='custom' ? dates : dashboardPeriods.find(([key])=>key===scope.period)?.[1];
  const sumberAktif=sumberTampil && scope.sumber!=='pengguna';
  const filtered=scope.q || count || sumberAktif || branchCount || scope.company_code || scope.period!=='all';
  return <section aria-label="Filter log aktivitas" className="rounded-xl border border-hairline bg-surface">
    <div className="flex flex-wrap items-center gap-2 p-3">
      <form className="flex min-w-0 flex-1 basis-64 items-center gap-2" onSubmit={event=>{event.preventDefault();onSearch(query.trim());}}>
        <label className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-hairline bg-canvas px-3 focus-within:ring-2 focus-within:ring-primary/20"><Search size={15} aria-hidden="true" className="shrink-0 text-muted"/><input aria-label="Cari log aktivitas" placeholder="Cari pertanyaan, pengguna, atau model…" value={query} onChange={event=>setSearch({scope:scope.q,value:event.target.value})} className="min-w-0 w-full bg-transparent py-2.5 text-xs focus-visible:outline-none"/>{query && <button type="button" aria-label="Bersihkan pencarian" title="Bersihkan pencarian" onClick={()=>{setSearch({scope:'',value:''});onSearch('');}} className="rounded p-1 text-muted focus-visible:ring-2 focus-visible:ring-primary/40"><X size={13} aria-hidden="true"/></button>}</label>
        <button type="submit" className={control}>Cari</button>
      </form>
      <button type="button" onClick={event=>open('branches',event)} disabled={!options} aria-label="Pilih perusahaan dan cabang log" className={`${control} max-w-52`}><Building2 size={14} aria-hidden="true"/><span className="truncate">{company?.name || scope.company_code || 'Perusahaan & cabang'}</span>{branchCount>0 && <span className="rounded bg-primary/10 px-1.5 font-mono text-primary">{branchCount}</span>}<ChevronDown size={12} aria-hidden="true"/></button>
      <button ref={filterButton} type="button" onClick={event=>open('advanced',event)} className={control}><SlidersHorizontal size={14} aria-hidden="true"/>Filter{count>0 && <span className="rounded bg-primary/10 px-1.5 font-mono text-primary">{count}</span>}</button>
      <TombolMuatUlang ringkas onClick={onRefresh} sibuk={loading} label="Muat ulang log" />
    </div>
    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline-soft px-3 py-2">
      <nav aria-label="Periode log" className="flex flex-wrap items-center gap-1">{dashboardPeriods.map(([key,label])=><button key={key} type="button" aria-pressed={scope.period===key} onClick={event=>key==='custom' ? open('dates',event) : onChange({period:key})} className={kelasPil(scope.period===key)}>{key==='custom' && <CalendarDays size={12} aria-hidden="true" className="mr-1 inline"/>}{label}</button>)}</nav>
      {sumberTampil && <div role="group" aria-label="Sumber log" title={scope.categories.length ? 'Diabaikan selama kategori dipilih' : undefined} className="flex flex-wrap items-center gap-1"><span className="px-1 text-[11px] text-muted">Sumber</span>{auditSumber.map(key=><button key={key} type="button" aria-pressed={scope.sumber===key} onClick={()=>onChange({sumber:key})} className={kelasPil(scope.sumber===key)}>{sumberLabels[key]}</button>)}</div>}
      {filtered && <button type="button" onClick={()=>{setSearch({scope:'',value:''});onReset();}} className="inline-flex items-center gap-1 rounded px-2 py-1.5 text-[11px] text-muted focus-visible:ring-2 focus-visible:ring-primary/40"><RotateCcw size={12} aria-hidden="true"/>Reset</button>}
    </div>
    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline-soft bg-canvas/40 px-3 py-2.5"><p className="text-[11px] leading-relaxed text-muted">{period} · {company?.name || scope.company_code || 'Semua perusahaan'} · {branchCount ? `${branchCount} cabang` : 'Seluruh cabang'} · WIB {loading && <span role="status">· Memuat…</span>}</p>{chips.length>0 && <div className="flex max-w-full flex-wrap gap-1.5" aria-label="Filter tambahan aktif">{chips.map(chip=><button type="button" key={chip.key} title={`Hapus ${chip.label}`} aria-label={`Hapus ${chip.label}`} onClick={()=>{onChange(chip.clear);filterButton.current?.focus({preventScroll:true});}} className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-primary/20 bg-surface px-2 py-1 text-[10px] text-body transition-colors hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-primary/40"><span className="min-w-0 break-words">{chip.label}</span><X size={11} className="shrink-0 text-muted" aria-hidden="true"/></button>)}</div>}</div>
    {optionsError && <p role="alert" className="px-3 pb-3 text-xs text-danger-700">{optionsError} <button type="button" onClick={onRefresh} className="underline">Coba lagi</button></p>}
    {modal==='branches' && <BranchScopeModal value={scope} options={options?.branch_options || []} companies={options?.company_options || []} eyebrow="Cakupan log" onClose={close} onConfirm={value=>{close();onChange({...value,branch_code:''});}}/>}
    {modal==='dates' && <DashboardDateRangeModal scope={scope} onClose={close} onApply={value=>{close();onChange({...value,period:'custom'});}}/>}
    {modal==='advanced' && <AdvancedFilter scope={scope} options={options} onClose={close} onApply={value=>{close();onChange(value);}}/>}
  </section>;
}
