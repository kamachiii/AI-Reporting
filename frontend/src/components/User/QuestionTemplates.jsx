import { useEffect, useRef, useState } from 'react';
import { ArrowRight, Clock3, LayoutTemplate, Plus } from 'lucide-react';
import { api } from '../../services/api';
import { templateVariables } from '../../utils/aiUsage';
import TemplateEditor from './TemplateEditor';
import TemplateLibrary from './TemplateLibrary';
import TemplateRunHistory from './TemplateRunHistory';
import TemplateResults from './TemplateResults';
import WorkspaceModal from './WorkspaceModal';
import useKonfirmasi from '../../hooks/useKonfirmasi';
import { defaultTemplateSettings, templateError, createSubmissionGuard } from '../../utils/templateOptions';

const primaryAction = 'inline-flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-on-primary hover:bg-primary-active transition-colors disabled:opacity-40 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:ring-offset-2';
const quietAction = 'inline-flex items-center justify-center gap-2 rounded-lg border border-hairline bg-surface px-3 py-2 text-xs font-medium text-body hover:bg-surface-soft transition-colors disabled:opacity-40 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-primary/40';

export default function QuestionTemplates({ open, onClose, branchCode, busy, onBusy, onOpenConversation, onRefreshHistory }) {
  const { tanya, dialog } = useKonfirmasi();
  const [catalogVersion,setCatalogVersion] = useState(0);
  const [runs,setRuns] = useState([]);
  const [view,setView] = useState('list');
  const [draft,setDraft] = useState({ name:'', questions:[''], settings:defaultTemplateSettings() });
  const [variables,setVariables] = useState({});
  const [preview,setPreview] = useState(null);
  const [conflicts,setConflicts] = useState([]);
  const [run,setRun] = useState(null);
  const [working,setWorking] = useState(false);
  const [error,setError] = useState('');
  const [saving,setSaving]=useState(false);
  const [starting,setStarting]=useState(false);
  const [previewing,setPreviewing]=useState(false);
  const [editorEpoch,setEditorEpoch]=useState(0);
  const [location,setLocation]=useState('initial');
  const saveGuard=useRef(false);
  const active=useRef(true), stopped=useRef(false), submission=useRef(createSubmissionGuard()), runAbort=useRef(null);
  useEffect(() => { active.current=true; return () => { active.current=false; stopped.current=true; runAbort.current?.abort(); onBusy(false); }; },[onBusy]);
  useEffect(() => {
    if (!open) return;
    let valid=true;
    api.listTemplateRuns(branchCode).then(history=>{if(valid)setRuns(history);}).catch(()=>{if(valid)setError('Riwayat eksekusi belum berhasil dimuat.');});
    return () => { valid=false; };
  },[open,branchCode]);
  const refresh=async () => {
    setCatalogVersion(value=>value+1);
    const history=await api.listTemplateRuns(branchCode);
    if (active.current) setRuns(history);
  };
  const withError=async (task) => {
    setError('');
    try { await task(); } catch (e) {
      if (!active.current) return;
      const detail=e.response?.data?.detail;
      setError(templateError(detail));
      setConflicts(detail?.conflicts || []); setPreview(null);
    }
  };
  const choose=(template,mode) => {
    const settings={ ...defaultTemplateSettings(), ...template?.settings };
    settings.question_options=(template?.questions || ['']).map((_,i) => settings.question_options?.[i] || {});
    setDraft({ ...template, name:template?.name || '', questions:template?.questions || [''], settings });
    setVariables({}); setPreview(null); setConflicts([]); setError(''); setView(mode); setEditorEpoch(v=>v+1); setLocation('initial');
  };
  const change=(next) => { setDraft(next); setPreview(null); setConflicts([]); };
  const save=async () => {
    if (saveGuard.current) return;
    saveGuard.current=true; setSaving(true);
    try {
      const payload={name:draft.name,questions:draft.questions,settings:draft.settings};
      const saved=draft.id ? await api.updateQuestionTemplate(draft.id,payload) : await api.createQuestionTemplate(payload);
      if (!active.current) return;
      choose(saved,'run');
      try {await refresh();} catch {if (active.current) setError('Template sudah disimpan; daftar belum berhasil dimuat ulang.');}
    } finally {saveGuard.current=false;if (active.current) setSaving(false);}
  };
  const payload=() => ({ branch_code:branchCode, variables:Object.fromEntries(templateVariables(draft.questions.join('\n')).map((key) => [key,variables[key] || ''])), settings:draft.settings });
  const execute=async (snapshot) => {
    setWorking(true); onBusy(true); stopped.current=false; setView('results');
    const controller=new AbortController(); runAbort.current=controller;
    let current=snapshot;
    try {
      for (let index=0;index<current.items.length && !stopped.current;index++) {
        if (current.items[index].status !== 'pending') continue;
        current={ ...current, items:current.items.map((item,i) => i===index ? { ...item,status:'running' } : item) }; setRun(current);
        const item=await api.executeTemplateItem(current.id,index,controller.signal);
        current={ ...current, items:current.items.map((old,i) => i===index ? item : old) };
        if (!active.current) return;
        setRun(current);
        if (item.status === 'failed' && item.http_status === 429) stopped.current=true;
      }
    } finally { if (runAbort.current===controller) runAbort.current=null; if (active.current) { setWorking(false); onBusy(false); await refresh(); onRefreshHistory?.(); } }
  };
  const start=async () => {
    if (!submission.current.enter()) return;
    setStarting(true);
    try {
      const snapshot=await api.createTemplateRun(draft.id,{ ...payload(),preview_fingerprint:preview.preview_fingerprint,submission_id:crypto.randomUUID() });
      setRun(snapshot); await execute(snapshot);
    } finally { submission.current.leave(); if (active.current) setStarting(false); }
  };
  const preparePreview=async()=>{
    setPreviewing(true);
    try {
      const next=await api.previewTemplate(draft.id,payload());
      if (active.current) {setPreview(next);setEditorEpoch(v=>v+1);setLocation('questions:0');}
    } finally {if (active.current) setPreviewing(false);}
  };
  const actionBusy=saving || starting || previewing || working;
  const footer=(view==='edit' || view==='run') ? <div className="flex items-center justify-between gap-3">
    <button type="button" className={quietAction} disabled={actionBusy} onClick={()=>choose(null,'list')}>Batal</button>
    <p className="hidden sm:block text-[11px] text-muted">{draft.questions.filter(q=>q.trim()).length}/{draft.questions.length} pertanyaan terisi</p>
    {view==='edit' ? <button type="button" className={primaryAction} disabled={actionBusy || !draft.name.trim() || draft.questions.some(q=>!q.trim())} onClick={()=>withError(save)}>{saving ? 'Menyimpan…' : 'Simpan template'}</button> : <button type="button" className={primaryAction} disabled={busy || actionBusy} onClick={()=>withError(preview ? start : preparePreview)}>{starting ? 'Menyiapkan…' : previewing ? 'Memeriksa…' : preview ? `Jalankan ${draft.questions.length} pertanyaan` : 'Pratinjau cakupan'}<ArrowRight size={14} aria-hidden="true" /></button>}
  </div> : view==='results' ? <div className="flex flex-wrap items-center justify-between gap-3"><button type="button" className={quietAction} onClick={onClose}>Tutup</button>{!working && run?.items.some(item=>item.status==='pending') && <button type="button" className={primaryAction} disabled={busy} onClick={()=>withError(()=>execute(run))}>Lanjutkan yang belum dijalankan</button>}</div> : null;
  return <><WorkspaceModal open={open} onClose={onClose} footer={footer} compact={view==='edit' || view==='run'} fullHeight={view==='edit' || view==='run'} contentKey={`${view}:${editorEpoch}:${location}`} title="Template pertanyaan" subtitle="Susun pertanyaan, tentukan periode, dan buka kembali hasil eksekusinya.">
    <div className="flex items-center justify-between gap-3 flex-wrap">
      <nav aria-label="Bagian template" className="inline-flex gap-1 rounded-lg border border-hairline bg-surface-soft p-1">
        <button type="button" aria-current={view==='list' ? 'page' : undefined} className={`inline-flex items-center gap-2 rounded-md px-3 py-2 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${view==='list' ? 'bg-surface text-ink shadow-kartu' : 'text-muted hover:text-ink'}`} disabled={actionBusy} onClick={() => { setView('list'); setError(''); }}><LayoutTemplate size={14} aria-hidden="true" />Daftar template</button>
        <button type="button" aria-current={view==='history' ? 'page' : undefined} className={`inline-flex items-center gap-2 rounded-md px-3 py-2 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${view==='history' ? 'bg-surface text-ink shadow-kartu' : 'text-muted hover:text-ink'}`} disabled={actionBusy} onClick={() => setView('history')}><Clock3 size={14} aria-hidden="true" />Riwayat eksekusi</button>
      </nav>
      {(view==='list' || view==='history') && <button type="button" className={primaryAction} disabled={actionBusy} onClick={() => choose(null,'edit')}><Plus size={16} aria-hidden="true" />Buat template</button>}
    </div>
    {working && <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-primary/20 bg-primary/5 p-3"><span className="text-xs" aria-live="polite">Sedang menjalankan template. Modal boleh ditutup.</span><button type="button" className={quietAction} onClick={() => { stopped.current=true; }}>Hentikan setelah pertanyaan ini</button></div>}
    {error && <p role="alert" className="text-sm text-danger-700">{error}</p>}
    {view==='list' && <TemplateLibrary onLocationChange={setLocation} open={open} version={catalogVersion} busy={busy} actionBusy={actionBusy} onCreate={()=>choose(null,'edit')} onRun={template=>choose(template,'run')} onEdit={template=>choose(template,'edit')} onDelete={template=>withError(async()=>{const ya=await tanya({judul:'Hapus template',pesan:`“${template.name}” akan dihapus dari daftar template cabang ini. Hasil eksekusi yang sudah tersimpan tidak ikut terhapus.`,teksYa:'Hapus template'});if(ya){await api.deleteQuestionTemplate(template.id);await refresh();}})} />}
    {(view==='edit' || view==='run') && <TemplateEditor key={editorEpoch} mode={view} draft={draft} onChange={change} conflicts={conflicts} preview={preview} variables={variables} onVariablesChange={next=>{setVariables(next);setPreview(null);}} disabled={actionBusy} onLocationChange={setLocation} />}
    {view==='history' && <TemplateRunHistory runs={runs} onOpen={id=>withError(async()=>{setRun(await api.getTemplateRun(id));setView('results');setLocation('initial');})} />}
    {view==='results' && run && <TemplateResults key={run.id} run={run} branchCode={branchCode} busy={working || busy} onLocationChange={setLocation} onConversation={id=>{onClose();onOpenConversation(id);}} />}
  </WorkspaceModal>{dialog}</>;
}
