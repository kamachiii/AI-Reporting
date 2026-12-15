import { useEffect, useRef, useState } from 'react';
import { ArrowRight, Plus } from 'lucide-react';
import useTemplatePertanyaan from './useTemplatePertanyaan';
import { templateVariables } from '../../utils/aiUsage';
import TemplateEditor from './TemplateEditor';
import TemplateLibrary from './TemplateLibrary';
import TemplateRunHistory from './TemplateRunHistory';
import TemplateResults from './TemplateResults';
import TemplateRunPanel from './TemplateRunPanel';
import WorkspaceModal from './WorkspaceModal';
import useKonfirmasi from '../../hooks/useKonfirmasi';
import { defaultTemplateSettings, templateError, createSubmissionGuard, isianSah, periodeLengkap } from '../../utils/templateOptions';

const primaryAction = 'inline-flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-on-primary hover:bg-primary-active transition-colors disabled:opacity-40 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:ring-offset-2';
const quietAction = 'inline-flex items-center justify-center gap-2 rounded-lg border border-hairline bg-surface px-3 py-2 text-xs font-medium text-body hover:bg-surface-soft transition-colors disabled:opacity-40 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-primary/40';

export default function QuestionTemplates({ open, onClose, branchCode, busy, onBusy, onOpenConversation, onRefreshHistory }) {
  const { tanya, dialog } = useKonfirmasi();
  const templateApi = useTemplatePertanyaan();
  const [catalogVersion,setCatalogVersion] = useState(0);
  const [runs,setRuns] = useState([]);
  const [view,setView] = useState('list');
  const [draft,setDraft] = useState({ name:'', questions:[''], settings:defaultTemplateSettings() });
  const [variables,setVariables] = useState({});
  // Cakupan dihitung otomatis dari isian dan periode. Hasilnya hanya berlaku untuk masukan yang menghasilkannya.
  const [pratinjau,setPratinjau] = useState(null);
  const [hitung,setHitung] = useState(null);
  const [conflicts,setConflicts] = useState([]);
  const [run,setRun] = useState(null);
  const [working,setWorking] = useState(false);
  const [error,setError] = useState('');
  const [saving,setSaving]=useState(false);
  const [starting,setStarting]=useState(false);
  const [editorEpoch,setEditorEpoch]=useState(0);
  const [location,setLocation]=useState('initial');
  const saveGuard=useRef(false);
  const active=useRef(true), stopped=useRef(false), submission=useRef(createSubmissionGuard()), runAbort=useRef(null);
  useEffect(() => { active.current=true; return () => { active.current=false; stopped.current=true; runAbort.current?.abort(); onBusy(false); }; },[onBusy]);
  useEffect(() => {
    if (!open) return;
    let valid=true;
    templateApi.daftarRiwayat(branchCode).then(history=>{if(valid)setRuns(history);}).catch(()=>{if(valid)setError('Riwayat eksekusi belum berhasil dimuat.');});
    return () => { valid=false; };
  },[open,branchCode,templateApi]);
  const refresh=async () => {
    setCatalogVersion(value=>value+1);
    const history=await templateApi.daftarRiwayat(branchCode);
    if (active.current) setRuns(history);
  };
  const withError=async (task) => {
    setError('');
    try { await task(); } catch (e) {
      if (!active.current) return;
      const detail=e.response?.data?.detail;
      setError(templateError(detail));
      setConflicts(detail?.conflicts || []);
    }
  };
  const choose=(template,mode) => {
    const settings={ ...defaultTemplateSettings(), ...template?.settings };
    settings.question_options=(template?.questions || ['']).map((_,i) => settings.question_options?.[i] || {});
    setDraft({ ...template, name:template?.name || '', questions:template?.questions || [''], settings });
    setVariables({}); setPratinjau(null); setConflicts([]); setError(''); setView(mode); setEditorEpoch(v=>v+1); setLocation('initial');
  };
  const change=(next) => { setDraft(next); setConflicts([]); };
  const save=async () => {
    if (saveGuard.current) return;
    saveGuard.current=true; setSaving(true);
    try {
      const payload={name:draft.name,questions:draft.questions,settings:draft.settings};
      await templateApi.simpan(draft.id,payload);
      if (!active.current) return;
      choose(null,'list');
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
        const item=await templateApi.jalankanItem(current.id,index,controller.signal);
        current={ ...current, items:current.items.map((old,i) => i===index ? item : old) };
        if (!active.current) return;
        setRun(current);
        if (item.status === 'failed' && item.http_status === 429) stopped.current=true;
      }
    } finally { if (runAbort.current===controller) runAbort.current=null; if (active.current) { setWorking(false); onBusy(false); await refresh(); onRefreshHistory?.(); } }
  };
  const start=async () => {
    if (!pratinjauSah || !submission.current.enter()) return;
    setStarting(true);
    try {
      const snapshot=await templateApi.buatRun(draft.id,{ ...payload(),preview_fingerprint:pratinjauSah.preview_fingerprint,submission_id:crypto.randomUUID() });
      setRun(snapshot); await execute(snapshot);
    } finally { submission.current.leave(); if (active.current) setStarting(false); }
  };
  const kunciMasukan=JSON.stringify([draft.settings,draft.questions,variables]);
  const hasil=pratinjau?.kunci===kunciMasukan ? pratinjau : null;
  const pratinjauSah=hasil?.data || null;
  const galatRun=hasil?.galat || '';
  const konflikRun=hasil?.konflik || [];
  const previewing=hitung===kunciMasukan;
  const isianLengkap=templateVariables(draft.questions.join('\n')).every(key=>isianSah(key,variables[key]));
  const tanggalLengkap=periodeLengkap(draft.settings.period);
  useEffect(() => {
    if (view!=='run' || !draft.id) return undefined;
    const keys=templateVariables(draft.questions.join('\n'));
    if (!keys.every(key=>isianSah(key,variables[key])) || !periodeLengkap(draft.settings.period)) return undefined;
    let valid=true;
    const kunci=JSON.stringify([draft.settings,draft.questions,variables]);
    const tunda=window.setTimeout(async () => {
      setHitung(kunci);
      try {
        const data=await templateApi.pratinjau(draft.id,{ branch_code:branchCode, variables:Object.fromEntries(keys.map(key => [key,variables[key] || ''])), settings:draft.settings });
        if (valid) setPratinjau({ kunci, data, galat:'', konflik:[] });
      } catch (e) {
        const detail=e.response?.data?.detail;
        if (valid) setPratinjau({ kunci, data:null, galat:templateError(detail), konflik:detail?.conflicts || [] });
      } finally { if (valid) setHitung(null); }
    },350);
    return () => { valid=false; window.clearTimeout(tunda); };
  },[view,draft,variables,branchCode,templateApi]);
  const actionBusy=saving || starting || previewing || working;
  const statusRun=previewing ? 'Menghitung cakupan…' : !isianLengkap ? 'Lengkapi isian dulu' : !tanggalLengkap ? 'Pilih tanggal dulu' : galatRun ? 'Periksa pesan di atas' : pratinjauSah ? 'Siap dijalankan' : '';
  const footer=view==='edit' ? <div className="flex items-center justify-between gap-3">
    <button type="button" className={quietAction} disabled={actionBusy} onClick={()=>choose(null,'list')}>Batal</button>
    <p className="hidden sm:block text-[11px] text-muted">{draft.questions.filter(q=>q.trim()).length}/{draft.questions.length} pertanyaan terisi</p>
    <button type="button" className={primaryAction} disabled={actionBusy || !draft.name.trim() || draft.questions.some(q=>!q.trim())} onClick={()=>withError(save)}>{saving ? 'Menyimpan…' : 'Simpan template'}</button>
  </div> : view==='run' ? <div className="flex items-center justify-between gap-3">
    <button type="button" className={quietAction} disabled={actionBusy} onClick={()=>choose(null,'list')}>Batal</button>
    <p className="hidden sm:block text-xs text-muted" aria-live="polite">{statusRun}</p>
    <button type="button" className={primaryAction} disabled={busy || actionBusy || !pratinjauSah || !!galatRun} onClick={()=>withError(start)}>{starting ? 'Menyiapkan…' : `Jalankan ${draft.questions.length} pertanyaan`}<ArrowRight size={14} aria-hidden="true" /></button>
  </div> : view==='results' ? <div className="flex flex-wrap items-center justify-between gap-3"><button type="button" className={quietAction} onClick={onClose}>Tutup</button>{!working && run?.items.some(item=>item.status==='pending') && <button type="button" className={primaryAction} disabled={busy} onClick={()=>withError(()=>execute(run))}>Lanjutkan yang belum dijalankan</button>}</div> : null;
  const daftarTab=view==='list' || view==='history';
  return <><WorkspaceModal open={open} onClose={onClose} footer={footer} compact={view==='edit' || view==='run'} fullHeight={view==='edit'} contentKey={`${view}:${editorEpoch}:${location}`} title="Template pertanyaan"
    tabs={daftarTab ? {label:'Bagian template',items:[['list','Daftar template'],['history','Riwayat eksekusi']],aktif:view,disabled:actionBusy,onPilih:kunci=>{setView(kunci);setError('');}} : undefined}
    kembali={daftarTab ? undefined : {label:'Daftar template',disabled:view!=='results' && actionBusy,onClick:()=>{setError('');choose(null,'list');}}}
    aksi={daftarTab && <button type="button" className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-medium text-primary-active hover:bg-primary/8 transition-colors disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40" disabled={actionBusy} onClick={() => choose(null,'edit')}><Plus size={16} aria-hidden="true" />Buat template</button>}>
    {working && <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-primary/20 bg-primary/5 p-3"><span className="text-xs" aria-live="polite">Sedang menjalankan template. Modal boleh ditutup.</span><button type="button" className={quietAction} onClick={() => { stopped.current=true; }}>Hentikan setelah pertanyaan ini</button></div>}
    {error && view!=='run' && <p role="alert" className="text-sm text-danger-700">{error}</p>}
    {view==='list' && <TemplateLibrary onLocationChange={setLocation} open={open} version={catalogVersion} busy={busy} actionBusy={actionBusy} onCreate={()=>choose(null,'edit')} onRun={template=>choose(template,'run')} onEdit={template=>choose(template,'edit')} onDelete={template=>withError(async()=>{const ya=await tanya({judul:'Hapus template',pesan:`“${template.name}” akan dihapus dari daftar template cabang ini. Hasil eksekusi yang sudah tersimpan tidak ikut terhapus.`,teksYa:'Hapus template'});if(ya){await templateApi.hapus(template.id);await refresh();}})} />}
    {view==='edit' && <TemplateEditor key={editorEpoch} draft={draft} onChange={change} conflicts={conflicts} disabled={actionBusy} onLocationChange={setLocation} />}
    {view==='run' && <TemplateRunPanel key={editorEpoch} draft={draft} onChange={change} variables={variables} onVariablesChange={setVariables} preview={pratinjauSah} previewing={previewing} galat={error || galatRun} konflik={konflikRun} disabled={starting || working} />}
    {view==='history' && <TemplateRunHistory runs={runs} onOpen={id=>withError(async()=>{setRun(await templateApi.ambilRun(id));setView('results');setLocation('initial');})} />}
    {view==='results' && run && <TemplateResults key={run.id} run={run} branchCode={branchCode} busy={working || busy} onConversation={id=>{onClose();onOpenConversation(id);}} />}
  </WorkspaceModal>{dialog}</>;
}
