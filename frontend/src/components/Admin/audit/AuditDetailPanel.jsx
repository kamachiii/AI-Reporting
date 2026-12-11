import {useEffect,useId,useRef,useState} from 'react';
import {X,Maximize2,Minimize2,Copy,Link2,ChevronLeft,ChevronRight,AlertTriangle,WrapText} from 'lucide-react';
import {api} from '../../../services/api';
import {notify} from '../../../utils/notification';
import {diagnoseAuditError} from '../../../utils/auditDiagnosis';
import {formatDurationMs} from '../../../utils/formatDuration';
import {formatManualCosts} from '../../../utils/aiUsage';
import {auditControl as control,auditMetadata,auditDate,auditCategoryLabel,auditTrace,auditUsage,auditStatus,auditRawJson,auditTimingRows} from '../../../utils/auditLog';
import AuditStatus from './AuditStatus';
import {auditRequest} from '../../../utils/auditRequest';

const tabs=[['summary','Ringkasan'],['sql','SQL'],['process','Proses'],['usage','Pemakaian']];
const number=value=>value==null ? 'Belum tercatat' : value.toLocaleString('id-ID');
const copy=async(value,label)=>{try{await navigator.clipboard.writeText(value);notify.success(`${label} disalin.`);}catch{notify.error(`${label} belum berhasil disalin.`);}};

function Summary({log,metadata}) {
  const diagnosis=diagnoseAuditError(log.error_message,log);
  return <div className="space-y-5">
    {diagnosis && <section className="rounded-xl border border-caution-700/20 bg-caution-50/60 p-4"><h3 className="flex items-start gap-2 text-sm font-semibold text-caution-900"><AlertTriangle size={16} aria-hidden="true" className="mt-0.5 shrink-0"/>{diagnosis.type}</h3><p className="mt-2 text-xs leading-relaxed text-body">{diagnosis.recommendation}</p>{diagnosis.tabs.length>0 && <ul className="mt-3 space-y-3 text-xs">{diagnosis.tabs.map(item=><li key={item.id} className="border-t border-caution-700/10 pt-3"><p className="font-semibold">{item.title}</p><p className="mt-1 leading-relaxed">{item.description}</p>{item.reasons.length>0 && <p className="mt-1 break-words text-muted">{item.reasons.join('; ')}</p>}{item.timingSummary && <p className="mt-1 text-muted">{item.timingSummary}</p>}</li>)}</ul>}{diagnosis.auditNote && <p className="mt-3 text-[11px] leading-relaxed text-muted">{diagnosis.auditNote}</p>}</section>}
    <section className="rounded-xl border border-hairline bg-surface p-5"><h3 className="text-[10px] font-medium uppercase tracking-widest text-primary">Pertanyaan pengguna</h3><p className="mt-3 whitespace-pre-wrap break-words text-[15px] leading-relaxed text-body">{log.prompt_text || 'Belum tercatat'}</p></section>
    <dl className="grid grid-cols-2 gap-x-5 gap-y-4 rounded-xl border border-hairline bg-surface p-4">{[
      ['Pengguna',log.user_name || (log.user_id ? `#${log.user_id}` : null)],['Cabang',log.branch_code],
      ['Provider',log.ai_provider || metadata.provider],['Model',log.ai_model || metadata.model],
      ['Kategori',auditCategoryLabel(log.log_category || metadata.category || metadata.mode)],['Durasi',formatDurationMs(log.execution_time_ms)],
      ...((jalur=>jalur ? [['Jalur SQL',jalur==='katalog' ? 'Katalog (tanya_katalog)' : 'Di luar katalog']] : [])(log.jalur_jawaban || metadata.jalur_jawaban))
    ].map(([label,value])=><div key={label} className="min-w-0"><dt className="text-[10px] text-muted">{label}</dt><dd className="mt-1.5 break-words text-xs font-medium">{value || 'Belum tercatat'}</dd></div>)}</dl>
    {log.error_message && <details className="rounded-lg border border-hairline bg-surface p-3"><summary className="cursor-pointer text-xs font-medium focus-visible:ring-2 focus-visible:ring-primary/40">Pesan kesalahan asli</summary><pre className="mt-3 whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed">{log.error_message}</pre></details>}
    {auditStatus(log)==='success' && <p className="text-[11px] leading-relaxed text-muted">Status sukses menandakan operasi selesai, bukan pengesahan ketepatan jawaban.</p>}
  </div>;
}

function SqlBlock({sql,title}) {
  const [wrapped,setWrapped]=useState(true);
  return <section className="overflow-hidden rounded-xl border border-hairline bg-surface"><header className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline-soft bg-canvas/40 px-4 py-3"><div><h3 className="text-xs font-semibold">{title}</h3><p className="mt-1 text-[10px] text-muted">SQL asli dari catatan audit</p></div><div className="flex gap-1.5"><button type="button" aria-label="Bungkus baris SQL" title="Bungkus baris SQL" aria-pressed={wrapped} onClick={()=>setWrapped(value=>!value)} className={`${control} px-2.5 ${wrapped ? 'border-primary/25 bg-primary/5 text-primary-active' : ''}`}><WrapText size={14} aria-hidden="true"/></button><button type="button" className={control} onClick={()=>copy(sql,'SQL')}><Copy size={13} aria-hidden="true"/>Salin SQL</button></div></header><pre tabIndex={0} aria-label={`Isi ${title}`} className={`max-w-full overflow-x-auto p-4 font-mono text-xs leading-7 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 ${wrapped ? 'whitespace-pre-wrap break-words' : 'whitespace-pre'}`}>{sql}</pre></section>;
}

function UsageEvidence({metadata,title}) {
  const usage=auditUsage(metadata);
  return <section className="rounded-xl border border-hairline bg-surface p-4"><h3 className="text-sm font-medium">{title}</h3>{!usage ? <p className="mt-3 text-xs text-muted">Belum tercatat. Log ini tidak mempunyai bukti pemakaian yang terhubung.</p> : <>
    <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-4">{[['Input',usage.input],['Output',usage.output],['Total token provider',usage.total],['Input cache',usage.cached],['Panggilan AI',usage.calls]].map(([label,value])=><div key={label} className="min-w-0"><dt className="text-[10px] text-muted">{label}</dt><dd className="mt-1.5 break-words font-mono text-sm tabular-nums">{number(value)}</dd></div>)}</dl>
    <p className="mt-4 border-t border-hairline-soft pt-3 text-[11px] leading-relaxed text-muted">Cache merupakan bagian input. {usage.complete ? 'Rincian token tersedia dari metadata audit.' : 'Kelengkapan pemakaian belum dapat dipastikan.'}{usage.cacheUnknown>0 && ` ${number(usage.cacheUnknown)} panggilan belum memiliki rincian cache.`}</p>
    <div className="mt-4"><p className="text-[10px] text-muted">Estimasi biaya tarif manual</p><p className="mt-1 break-words font-mono text-sm">{formatManualCosts(usage.costs) || 'Belum tercatat'}</p>{usage.costs.length>0 && !usage.costComplete && <p className="mt-1 text-[11px] text-muted">Estimasi masih sebagian.</p>}<p className="mt-2 text-[11px] text-muted">Tagihan aktual provider belum tersedia.</p></div>
  </>}</section>;
}

function ProcessEvidence({metadata,raw}) {
  const timings=metadata.stage_timing ? [['Permintaan',metadata.stage_timing]] : [];
  for(const [key,value] of Object.entries(auditMetadata(metadata.tab_stage_timing))) if(value && typeof value==='object')timings.push([`Bagian ${key}`,value]);
  const phases={initial:'Panggilan awal',sql_repair:'Perbaikan SQL',after_tool:'Setelah penggunaan tool'};
  return <div className="space-y-5">
    {!timings.length && <p className="text-xs text-muted">Durasi per tahap belum tercatat.</p>}
    {timings.map(([label,timing])=><section key={label} className="rounded-xl border border-hairline bg-surface p-5">
      <div className="flex items-center justify-between gap-3"><h3 className="text-sm font-semibold">{label}</h3><span className="font-mono text-xs text-muted tabular-nums">{formatDurationMs(timing.total_ms) || 'Total belum tercatat'}</span></div>
      <dl className="mt-5 space-y-4">{auditTimingRows(timing).map(row=><div key={row.key}><div className="flex justify-between gap-3 text-xs"><dt className="text-muted">{row.label}</dt><dd className="font-mono tabular-nums">{row.duration}</dd></div>{row.percent!==null && <div aria-hidden="true" className="mt-2 h-1.5 overflow-hidden rounded-full bg-canvas"><div className={`h-full rounded-full ${row.key==='llm_ms' ? 'bg-primary/75' : 'bg-accent-teal/60'}`} style={{width:`${row.percent}%`}}/></div>}</div>)}</dl>
      <p className="mt-4 text-[10px] leading-relaxed text-muted">Setiap bar membandingkan satu tahap dengan total tercatat. Tahap dapat bertumpang tindih; durasinya tidak dijumlahkan.</p>
      {Array.isArray(timing.llm_call_trace) && timing.llm_call_trace.length>0 && <div className="mt-5 border-t border-hairline-soft pt-4"><h4 className="text-[10px] uppercase tracking-widest text-muted">Panggilan AI</h4><ol className="mt-3 space-y-3">{timing.llm_call_trace.map((call,index)=><li key={index} className="flex items-start gap-3 text-xs"><span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-hairline bg-canvas font-mono text-[10px] text-muted">{call.index ?? index+1}</span><div className="min-w-0 flex-1"><div className="flex flex-wrap justify-between gap-2"><span className="font-medium">{phases[call.phase] || call.phase || 'Tahap belum tercatat'}</span><span className="font-mono tabular-nums">{formatDurationMs(call.duration_ms) || 'Belum tercatat'}</span></div>{call.prior_rejection_gate && <p className="mt-1 break-words text-[11px] text-muted">Koreksi setelah {call.prior_rejection_gate}</p>}</div></li>)}</ol></div>}
    </section>)}
    <details className="rounded-xl border border-hairline bg-surface p-4"><summary className="cursor-pointer text-xs font-medium focus-visible:ring-2 focus-visible:ring-primary/40">Jejak proses terbaca</summary><pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed">{JSON.stringify(auditTrace(metadata),null,2)}</pre></details>
    <details className="rounded-xl border border-hairline bg-surface p-4"><summary className="cursor-pointer text-xs font-medium focus-visible:ring-2 focus-visible:ring-primary/40">JSON asli</summary><pre className="mt-3 max-h-96 overflow-auto font-mono text-[11px] leading-relaxed">{auditRawJson(raw)}</pre></details>
  </div>;
}

export default function AuditDetailPanel({id,cached,rows,onClose,onNavigate}) {
  const dialog=useRef(null),content=useRef(null),titleId=useId(),tabId=useId();
  const [expanded,setExpanded]=useState(false),[choice,setChoice]=useState({id:'',tab:'summary',visited:['summary']}),[version,setVersion]=useState(0);
  const [state,setState]=useState({key:null,data:null,error:''});
  const key=`${id}|${version}`,tab=choice.id===id ? choice.tab : 'summary';
  const visited=choice.id===id ? choice.visited || [choice.tab] : ['summary'];
  const log=cached || (state.key===key ? state.data : null),loading=!log && state.key!==key;
  const metadata=auditMetadata(log?.ai_json_filter);
  useEffect(()=>{
    if(!id || cached) return;
    const request=auditRequest(signal=>api.getAuditLog(id,signal),data=>{
      if(String(data?.id)!==id) throw new Error('Invalid log detail');
      setState({key,data,error:''});
    },error=>setState({key,data:null,error:error?.response?.status===404 ? 'Log tidak ditemukan.' : 'Detail belum berhasil dimuat. Coba lagi.'}));
    return request.cancel;
  },[id,cached,key]);
  // Panel samping ini memakai <dialog> bawaan browser, dan dialog itu hilang
  // seketika saat close(). Saat `id` dikosongkan, kelas .dialog-keluar dipasang
  // lebih dulu dan penutupan sebenarnya ditunda selama durasi animasinya.
  useEffect(()=>{
    const element=dialog.current;
    if(!element) return undefined;
    if(id){
      element.classList.remove('dialog-keluar');
      if(!element.open) element.showModal();
      if(content.current) content.current.scrollTop=0;
      return undefined;
    }
    if(!element.open) return undefined;
    element.classList.add('dialog-keluar');
    const jeda=window.setTimeout(()=>{
      element.classList.remove('dialog-keluar');
      if(element.open) element.close();
    },180);
    return ()=>window.clearTimeout(jeda);
  },[id]);
  const index=rows.findIndex(item=>String(item.id)===id);
  const selectTab=value=>{setChoice(previous=>({id,tab:value,visited:[...new Set([...(previous.id===id ? previous.visited || [previous.tab] : ['summary']),value])]}));if(content.current)content.current.scrollTop=0;};
  return <dialog ref={dialog} aria-labelledby={titleId} onCancel={event=>{event.preventDefault();onClose();}} onClick={event=>{
    if(event.target!==dialog.current)return;
    const rect=dialog.current.getBoundingClientRect();if(event.clientX<rect.left || event.clientX>rect.right || event.clientY<rect.top || event.clientY>rect.bottom)onClose();
  }} className={`dialog-animasi fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-screen max-w-none overflow-hidden border-0 border-l border-hairline bg-canvas p-0 text-ink shadow-xl open:flex open:flex-col backdrop:bg-ink/15 ${expanded ? '' : 'lg:w-[min(560px,45vw)]'}`}>
    <header className="shrink-0 border-b border-hairline bg-surface px-5 py-4"><div className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="text-[10px] uppercase tracking-widest text-primary">Jejak aktivitas</p><h2 id={titleId} className="mt-1 font-serif text-2xl">Log #{id}</h2><div className="mt-2 flex flex-wrap items-center gap-2">{log && <AuditStatus log={log}/>}<time className="font-mono text-[10px] text-muted tabular-nums" dateTime={log?.created_at}>{log ? auditDate(log.created_at) : loading ? 'Memuat detail…' : 'Waktu belum tercatat'}</time></div>{log && <p className="mt-2 break-words text-[11px] text-muted">{log.user_name || (log.user_id ? `#${log.user_id}` : 'Pengguna belum tercatat')} · {log.branch_code || 'Cabang belum tercatat'}</p>}</div><div className="flex shrink-0 gap-1"><button type="button" aria-label={expanded ? 'Kecilkan detail log' : 'Perluas detail log'} title={expanded ? 'Kecilkan' : 'Perluas'} className={`${control} hidden px-2.5 lg:inline-flex`} onClick={()=>setExpanded(value=>!value)}>{expanded ? <Minimize2 size={15} aria-hidden="true"/> : <Maximize2 size={15} aria-hidden="true"/>}</button><button type="button" aria-label="Tutup detail log" title="Tutup detail log" className={`${control} px-2.5`} onClick={onClose}><X size={16} aria-hidden="true"/></button></div></div>
    <div className="mt-4 flex items-center justify-between gap-2"><button type="button" className={control} onClick={()=>copy(window.location.href,'Tautan log')}><Link2 size={13} aria-hidden="true"/>Salin tautan</button><div className="flex gap-1"><button type="button" aria-label="Log sebelumnya" title="Log sebelumnya pada halaman ini" disabled={index<=0} className={`${control} px-2.5`} onClick={()=>onNavigate(rows[index-1].id)}><ChevronLeft size={14} aria-hidden="true"/></button><button type="button" aria-label="Log berikutnya" title="Log berikutnya pada halaman ini" disabled={index<0 || index>=rows.length-1} className={`${control} px-2.5`} onClick={()=>onNavigate(rows[index+1].id)}><ChevronRight size={14} aria-hidden="true"/></button></div></div>
    </header>
    <nav role="tablist" aria-label="Bagian detail log" className="flex shrink-0 border-b border-hairline bg-surface px-3">{tabs.map(([value,label],index)=><button key={value} id={`${tabId}-${value}`} type="button" role="tab" aria-selected={tab===value} aria-controls={`${tabId}-panel-${value}`} tabIndex={tab===value ? 0 : -1} onClick={()=>selectTab(value)} onKeyDown={event=>{
      const target=event.key==='ArrowRight' ? (index+1)%tabs.length : event.key==='ArrowLeft' ? (index+tabs.length-1)%tabs.length : event.key==='Home' ? 0 : event.key==='End' ? tabs.length-1 : null;
      if(target!==null){event.preventDefault();selectTab(tabs[target][0]);event.currentTarget.parentElement.querySelectorAll('[role="tab"]')[target].focus();}
    }} className={`flex-1 border-b-2 px-1 py-3 text-xs focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 ${tab===value ? 'border-primary text-primary-active' : 'border-transparent text-muted'}`}>{label}</button>)}</nav>
    <div ref={content} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-5">
      {loading && <p role="status" className="text-xs text-muted">Memuat detail log…</p>}
      {!log && state.key===key && state.error && <div role="alert" className="rounded-xl border border-danger-200 bg-danger-50 p-4 text-xs text-danger-700"><p>{state.error}</p><button type="button" className={`${control} mt-3`} onClick={()=>setVersion(value=>value+1)}>Coba lagi</button></div>}
      {log && <>
        <section role="tabpanel" id={`${tabId}-panel-summary`} aria-labelledby={`${tabId}-summary`} hidden={tab!=='summary'}><Summary log={log} metadata={metadata}/></section>
        {visited.includes('sql') && <section role="tabpanel" id={`${tabId}-panel-sql`} aria-labelledby={`${tabId}-sql`} hidden={tab!=='sql'} className="space-y-5">
          {log.generated_sql ? <SqlBlock title="SQL yang dihasilkan" sql={log.generated_sql}/> : <p className="text-xs text-muted">SQL belum tercatat. Respons percakapan dapat selesai tanpa query.</p>}
          {Object.entries(auditMetadata(metadata.tabs_sql)).map(([domain,sql])=>typeof sql==='string' ? <SqlBlock key={domain} title={`SQL bagian ${domain}`} sql={sql}/> : <p key={domain} className="text-xs text-muted">SQL bagian {domain} belum tercatat.</p>)}
          <p className="text-[11px] text-muted">Panel ini tidak menjalankan query. Membungkus baris hanya mengubah tampilan; SQL yang disalin tetap asli.</p>
        </section>}
        {visited.includes('process') && <section role="tabpanel" id={`${tabId}-panel-process`} aria-labelledby={`${tabId}-process`} hidden={tab!=='process'}><ProcessEvidence metadata={metadata} raw={log.ai_json_filter}/></section>}
        {visited.includes('usage') && <section role="tabpanel" id={`${tabId}-panel-usage`} aria-labelledby={`${tabId}-usage`} hidden={tab!=='usage'} className="space-y-4"><UsageEvidence metadata={metadata} title="Pemakaian permintaan"/>{Object.entries(auditMetadata(metadata.tab_stage_timing)).map(([domain,timing])=><UsageEvidence key={domain} title={`Bagian ${domain}`} metadata={{stage_timing:timing}}/>)}</section>}
      </>}
    </div>
  </dialog>;
}
