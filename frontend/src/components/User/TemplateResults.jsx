import { Activity, memo, useState } from 'react';
import AssistantAnswerCard from './AssistantAnswerCard';
import ClarificationCard from './ClarificationCard';
import { templateItemStatus, templateRunSummary } from '../../utils/templateOptions';

const statusText={pending:'Belum dijalankan',running:'Diproses · status terakhir',completed:'Jawaban selesai',partial:'Hasil parsial',clarification:'Perlu klarifikasi',failed:'Gagal'};
const ResultPanel=memo(function ResultPanel({ item, index, branchCode, busy, onConversation }) {
  const status=templateItemStatus(item);
  return <section className="space-y-3"><div className="rounded-xl border border-hairline bg-surface p-4"><h4 className="text-sm font-medium whitespace-pre-line">{index+1}. {item.question}</h4>{item.scope_label && <p className="mt-2 text-[11px] text-muted font-mono tabular-nums">{item.scope_label}</p>}<p className="mt-3 text-[11px] font-medium text-primary-active" aria-live="polite">{statusText[status] || 'Status belum tersedia'}</p></div>
    {item.error && <p className="rounded-lg border border-danger-200 bg-danger-50 p-3 text-sm text-danger-700">{typeof item.error.detail==='string' ? item.error.detail : item.error.detail?.message || item.error.failure?.safe_reason || 'Permintaan gagal.'}</p>}
    {item.answer && (status==='clarification' ? <ClarificationCard answer={item.answer} /> : <AssistantAnswerCard answer={item.answer} question={item.question} branchCode={branchCode} />)}
    {(item.answer?.conversation_id || item.error?.conversation_id) && <button type="button" className="rounded-md text-xs text-primary underline py-2 disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40" disabled={busy} onClick={()=>onConversation(item.answer?.conversation_id || item.error?.conversation_id)}>Lanjutkan di riwayat chat</button>}
  </section>;
});

export default function TemplateResults({ run, branchCode, busy, onConversation, onLocationChange }) {
  const [selected,setSelected]=useState(0);
  const [visited,setVisited]=useState(()=>new Set([0]));
  const summary=templateRunSummary(run);
  return <div className="space-y-4"><div className="flex flex-wrap items-end justify-between gap-2"><div><p className="text-[10px] uppercase tracking-widest text-muted">Hasil eksekusi</p><h3 className="mt-1 font-serif text-xl">{run.name}</h3></div><p className="text-xs text-muted">{summary.completed}/{summary.total} jawaban selesai · {summary.label}</p></div>
    <nav aria-label="Pilih hasil pertanyaan" className="grid grid-cols-5 sm:grid-cols-10 gap-1.5">{run.items.map((item,index)=><button key={index} type="button" aria-label={`Buka hasil pertanyaan ${index+1}`} title={`${index+1}. ${statusText[templateItemStatus(item)] || 'Status belum tersedia'}`} aria-current={selected===index ? 'step' : undefined} onClick={()=>{setSelected(index);setVisited(old=>new Set([...old,index]));onLocationChange(`results:${index}`);}} className={`h-8 rounded-lg border text-xs font-mono tabular-nums focus-visible:ring-2 focus-visible:ring-primary/40 ${selected===index ? 'border-primary bg-primary text-on-primary' : ['failed','partial'].includes(templateItemStatus(item)) ? 'border-primary/30 bg-primary/5 text-primary-active' : 'border-hairline bg-surface text-muted'}`}>{String(index+1).padStart(2,'0')}</button>)}</nav>
    {run.items.map((item,index)=>visited.has(index) && <Activity key={index} mode={selected===index ? 'visible' : 'hidden'}><ResultPanel item={item} index={index} branchCode={branchCode} busy={busy} onConversation={onConversation} /></Activity>)}
  </div>;
}
