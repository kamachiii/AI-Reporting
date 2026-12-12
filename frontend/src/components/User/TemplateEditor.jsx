import { useState } from 'react';
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Plus, Trash2 } from 'lucide-react';
import TemplatePeriodControls from './TemplatePeriodControls';
import { moveTemplateQuestion, templateControl } from '../../utils/templateOptions';
import { templateVariables } from '../../utils/aiUsage';

const action='inline-flex items-center gap-1.5 rounded-lg border border-hairline bg-surface px-3 py-2 text-xs text-body hover:bg-surface-soft transition-colors disabled:opacity-30 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-primary/40';

export default function TemplateEditor({ draft, mode, onChange, conflicts, preview, variables, onVariablesChange, disabled, onLocationChange }) {
  const keys=templateVariables(draft.questions.join('\n'));
  // Template baru dimulai dari pertanyaannya; pengaturan dibuka lebih dulu hanya saat ada isian untuk dijalankan.
  const [section,setSection]=useState(!preview && mode==='run' && keys.length ? 'settings' : 'questions');
  const [selected,setSelected]=useState(0);
  const index=Math.min(selected,draft.questions.length-1);
  const question=draft.questions[index];
  const options=draft.settings.question_options[index] || {};
  const conflict=conflicts.find(item=>item.index===index);
  const edit=mode==='edit';
  const select=(next)=>{setSelected(next);onLocationChange(`questions:${next}`);};
  const switchSection=(next)=>{setSection(next);onLocationChange(`${next}:${index}`);};
  const setOption=(next)=>onChange({...draft,settings:{...draft.settings,question_options:draft.questions.map((_,i)=>i===index ? next : draft.settings.question_options[i] || {})}});
  const add=()=>{onChange({...draft,questions:[...draft.questions,''],settings:{...draft.settings,question_options:[...draft.settings.question_options,{}]}});setSelected(draft.questions.length);setSection('questions');onLocationChange(`questions:${draft.questions.length}`);};
  return <div className="space-y-4">
    {edit && <label className="block text-xs font-medium text-body">Nama template<input aria-label="Nama template" disabled={disabled} className={`${templateControl} mt-2 w-full`} placeholder="Contoh: Laporan operasional berkala" value={draft.name} maxLength={100} onChange={e=>onChange({...draft,name:e.target.value})} /></label>}
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline pb-3">
      <nav aria-label="Bagian editor template" className="flex gap-1">
        {[['questions','Pertanyaan'],['settings','Pengaturan bersama']].map(([key,label])=><button key={key} type="button" aria-current={section===key ? 'page' : undefined} disabled={disabled} onClick={()=>switchSection(key)} className={`rounded-lg px-3 py-2 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${section===key ? 'bg-primary/8 text-primary-active' : 'text-muted hover:bg-surface-soft'}`}>{label}</button>)}
      </nav>{!edit && <p className="min-w-0 max-w-80 truncate text-xs text-muted" title={draft.name}>{draft.name}</p>}
    </div>
    {section==='settings' ? <div className="grid md:grid-cols-[1fr_16rem] gap-5 items-start">
      <div className="min-w-0 space-y-4">
        <TemplatePeriodControls label="Bersama" period={draft.settings.period} grain={draft.settings.grain} disabled={disabled} onPeriod={period=>onChange({...draft,settings:{...draft.settings,period}})} onGrain={grain=>onChange({...draft,settings:{...draft.settings,grain}})} />
        {!edit && keys.length>0 && <section className="rounded-xl border border-hairline bg-surface p-4 space-y-3"><h3 className="text-sm font-medium">Isian template</h3>{keys.map(key=><label key={key} className="block text-xs text-muted">{key}<input aria-label={`Isian ${key}`} disabled={disabled} className={`${templateControl} mt-1.5 w-full`} maxLength={500} value={variables[key] || ''} onChange={e=>onVariablesChange({...variables,[key]:e.target.value})} /></label>)}</section>}
      </div>
      <aside className="rounded-xl border border-hairline bg-surface-soft/50 p-5 space-y-4 text-xs text-muted leading-relaxed"><div><h3 className="font-medium text-ink mb-1.5">Untuk laporan berkala</h3><p>Pilih Rentang berkala. Tanggal terbaru dihitung ulang setiap kali dijalankan.</p></div><div className="border-t border-hairline pt-3"><h3 className="font-medium text-ink mb-1.5">Untuk laporan historis</h3><p>Pilih Tanggal tetap. Eksekusi ulang memakai tanggal yang sama.</p></div><div className="border-t border-hairline pt-3"><h3 className="font-medium text-ink mb-1.5">Pengelompokan hasil</h3><p>Contoh: data dua bulan terakhir dapat ditampilkan per hari atau per bulan, dengan rentang data yang sama.</p></div><button type="button" className={action} disabled={disabled} onClick={()=>switchSection('questions')}>Atur pertanyaan<ChevronRight size={13} aria-hidden="true" /></button></aside>
    </div> : <>
      <div className="flex items-center justify-between gap-3"><p className="text-xs text-muted">Pilih pertanyaan untuk {edit ? 'diedit' : 'ditinjau'}.</p>{edit && <button type="button" className={action} disabled={disabled || draft.questions.length>=20} onClick={add}><Plus size={14} aria-hidden="true" />Tambah<span className="font-mono tabular-nums">({draft.questions.length}/20)</span></button>}</div>
      <nav aria-label="Navigasi pertanyaan" className="grid grid-cols-5 sm:grid-cols-10 gap-1.5">{draft.questions.map((text,i)=>{
        const hasConflict=conflicts.some(c=>c.index===i);
        return <button key={i} type="button" aria-label={`Buka pertanyaan ${i+1}`} title={`Pertanyaan ${i+1}${hasConflict ? ' · konflik cakupan' : !text.trim() ? ' · belum diisi' : ''}`} aria-current={index===i ? 'step' : undefined} disabled={disabled} onClick={()=>select(i)} className={`relative h-8 rounded-lg border text-xs font-mono tabular-nums transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${hasConflict ? 'border-danger-300 text-danger-700 bg-danger-50' : index===i ? 'border-primary bg-primary text-on-primary' : 'border-hairline bg-surface text-muted hover:border-primary/40'}`}><span>{String(i+1).padStart(2,'0')}</span>{!text.trim() && <span className="absolute right-1.5 top-1.5 h-1 w-1 rounded-full bg-accent-amber" aria-hidden="true" />}</button>;
      })}</nav>
      <section className="overflow-hidden rounded-xl border border-hairline bg-surface">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline bg-canvas/50 px-4 py-3"><h3 className="text-sm font-medium">Pertanyaan <span className="font-mono tabular-nums text-primary">{index+1}</span><span className="ml-2 text-xs font-normal text-muted">dari {draft.questions.length}</span></h3><div className="flex items-center gap-1">
          {edit && <>{[[-1,'ke atas',ArrowUp],[1,'ke bawah',ArrowDown]].map(([direction,label,Icon])=><button key={direction} type="button" aria-label={`Pindahkan pertanyaan ${index+1} ${label}`} title={`Pindahkan ${label}`} disabled={disabled || index+direction<0 || index+direction>=draft.questions.length} className="rounded-md p-1.5 text-muted hover:bg-surface-soft disabled:opacity-25 focus-visible:ring-2 focus-visible:ring-primary/40" onClick={()=>{onChange(moveTemplateQuestion(draft,index,direction));select(index+direction);}}><Icon size={14} aria-hidden="true" /></button>)}<button type="button" aria-label={`Hapus pertanyaan ${index+1}`} title="Hapus pertanyaan" disabled={disabled || draft.questions.length===1} className="ml-1 rounded-md p-1.5 text-muted hover:text-danger-700 disabled:opacity-25 focus-visible:ring-2 focus-visible:ring-primary/40" onClick={()=>{onChange({...draft,questions:draft.questions.filter((_,i)=>i!==index),settings:{...draft.settings,question_options:draft.settings.question_options.filter((_,i)=>i!==index)}});select(Math.min(index,draft.questions.length-2));}}><Trash2 size={14} aria-hidden="true" /></button><span className="mx-2 h-4 w-px bg-hairline" /></>}
          {[[-1,'sebelumnya',ChevronLeft],[1,'berikutnya',ChevronRight]].map(([direction,label,Icon])=><button key={label} type="button" aria-label={`Pertanyaan ${label}`} title={`Pertanyaan ${label}`} disabled={disabled || index+direction<0 || index+direction>=draft.questions.length} className="rounded-md p-1.5 text-muted hover:bg-surface-soft disabled:opacity-25 focus-visible:ring-2 focus-visible:ring-primary/40" onClick={()=>select(index+direction)}><Icon size={16} aria-hidden="true" /></button>)}
        </div></header>
        <div className="p-4 sm:p-5 space-y-3">
          {edit ? <><label className="block text-[11px] text-muted">Apa yang ingin Anda ketahui?<textarea aria-label={`Teks pertanyaan ${index+1}`} disabled={disabled} className="mt-2 w-full resize-y rounded-lg border border-hairline bg-canvas/50 px-4 py-3 text-sm leading-6 text-ink min-h-28 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40" rows={4} maxLength={2000} value={question} placeholder="Contoh: bandingkan penjualan per model dan sertakan jumlah unit." onChange={e=>onChange({...draft,questions:draft.questions.map((old,i)=>i===index ? e.target.value : old)})} /></label><div className="flex justify-between gap-3 text-[10px] text-muted"><span>Boleh multiline. Tahun tidak wajib.</span><span className="font-mono tabular-nums">{question.length}/2.000</span></div></> : <p className="whitespace-pre-line text-sm leading-relaxed">{question}</p>}
          <TemplatePeriodControls key={index} label={`Pertanyaan ${index+1}`} inherit disabled={disabled} period={options.period} grain={options.grain} onPeriod={period=>setOption({...options,period})} onGrain={grain=>setOption({...options,grain})} />
          {conflict && <div className="rounded-lg border border-caution-200 bg-caution-50 p-3 space-y-2 text-xs text-caution-900"><p>{conflict.message}</p>{conflict.can_replace && <label className="flex gap-2"><input type="checkbox" disabled={disabled} checked={!!options.replace_explicit} onChange={e=>setOption({...options,replace_explicit:e.target.checked})} />Gunakan pilihan form menggantikan periode/pengelompokan yang bertentangan.</label>}</div>}
          {preview?.items[index] && <div className="rounded-lg border border-primary/20 bg-primary/5 p-3"><p className="text-[10px] font-medium uppercase tracking-wide text-primary">Cakupan eksekusi</p><p className="mt-1.5 text-xs font-mono tabular-nums">{preview.items[index].scope_label}</p></div>}
        </div>
      </section>
      <p className="text-[11px] text-muted">{edit ? 'Isi draft dipertahankan saat berpindah langkah. Gunakan Simpan untuk menyimpannya. Titik kuning menandai pertanyaan yang belum diisi.' : 'Pilihan form berlaku untuk eksekusi ini. Gunakan Edit template untuk menyimpan setelan berkala setiap kali dijalankan.'}</p>
    </>}
  </div>;
}
