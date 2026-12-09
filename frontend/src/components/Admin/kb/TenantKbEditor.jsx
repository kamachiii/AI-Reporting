import { useDeferredValue, useEffect, useMemo, useState } from 'react';
import { BookOpen, Plus, Search, Pencil, Trash2, Check, Code2, Shield, Loader2, Save, ChevronLeft, ChevronRight, Settings2, ChevronDown } from 'lucide-react';
import { notify } from '../../../utils/notification';
import { api } from '../../../services/api';
import { KB_SECTIONS, ACCESS_KEYS, kbEntries, kbChanges, parseKbObject, writeKbEntry, removeKbEntry } from '../../../utils/tenantKb';
import TenantKbEntryDialog from './TenantKbEntryDialog';
import TenantKbConfirm from './TenantKbConfirm';

const PAGE_SIZE=10;
const ENGINE_NAMES={postgresql:'PostgreSQL',mysql:'MySQL',mariadb:'MariaDB',sqlserver:'SQL Server',clickhouse:'ClickHouse'};
const action='inline-flex items-center justify-center gap-2 rounded-lg border border-hairline px-3 py-2 text-sm disabled:opacity-50';
const problemMessages=error=>{
  const detail=error.response?.data?.detail;
  return Array.isArray(detail?.errors) ? detail.errors : [typeof detail==='string' ? detail : error.message || 'Permintaan gagal. Coba kembali.'];
};

export default function TenantKbEditor({branchCode,engine='postgresql',onStateChange}) {
  const [kb,setKb]=useState({}),[saved,setSaved]=useState({});
  const [meta,setMeta]=useState(null),[loading,setLoading]=useState(true),[loadError,setLoadError]=useState(''),[reload,setReload]=useState(0);
  const [busy,setBusy]=useState(''),[errors,setErrors]=useState([]),[valid,setValid]=useState(false),[warnings,setWarnings]=useState([]);
  const [active,setActive]=useState('glossary'),[search,setSearch]=useState(''),[page,setPage]=useState(1),[editing,setEditing]=useState(null);
  const [jsonText,setJsonText]=useState(''),[rawDirty,setRawDirty]=useState(false);
  const [confirmation,setConfirmation]=useState(null);
  const deferredSearch=useDeferredValue(search);
  const changes=useMemo(()=>kbChanges(saved,kb),[saved,kb]);
  const dirty=changes.length>0 || rawDirty;
  const counts=useMemo(()=>Object.fromEntries(KB_SECTIONS.map(s=>[s.key,Object.keys(kb[s.key] || {}).length])),[kb]);
  const section=KB_SECTIONS.find(s=>s.key===active);
  const allEntries=useMemo(()=>section ? kbEntries(kb,section.key) : [],[kb,section]);
  const filtered=useMemo(()=>allEntries.filter(row=>row.search.includes(deferredSearch.trim().toLocaleLowerCase('id-ID'))),[allEntries,deferredSearch]);
  const pageCount=Math.max(1,Math.ceil(filtered.length/PAGE_SIZE)),shownPage=Math.min(page,pageCount);
  const visible=filtered.slice((shownPage-1)*PAGE_SIZE,shownPage*PAGE_SIZE);
  useEffect(()=>{
    const controller=new AbortController();
    api.getTenantKnowledgeBase(branchCode,controller.signal).then(data=>{
      if(controller.signal.aborted)return;
      setKb(data.knowledge_base ?? {});setSaved(data.knowledge_base ?? {});setMeta(data);setLoadError('');
    }).catch(error=>{if(!controller.signal.aborted)setLoadError(problemMessages(error).join(' '));})
      .finally(()=>{if(!controller.signal.aborted)setLoading(false);});
    return ()=>controller.abort();
  },[branchCode,reload]);
  useEffect(()=>{onStateChange?.({dirty,busy:Boolean(busy),editing:Boolean(editing)});},[dirty,busy,editing,onStateChange]);
  useEffect(()=>{
    const handler=e=>{if(dirty || editing || busy){e.preventDefault();e.returnValue='';}};
    // `beforeunload` tetap diperlukan: menutup tab tidak bisa ditahan modal.
    // Navigasi di dalam aplikasi (pindah tab, ganti cabang, logout) ditanyakan
    // lewat modal oleh pemanggil, yang memang bisa membatalkannya.
    window.addEventListener('beforeunload',handler);
    return ()=>window.removeEventListener('beforeunload',handler);
  },[dirty,editing,busy]);
  const replace=next=>{setKb(next);setValid(false);setErrors([]);setWarnings([]);};
  const pindahBagian=key=>{
    setRawDirty(false);setActive(key);setPage(1);setSearch('');
    if(key==='json')setJsonText(JSON.stringify(kb,null,2));
  };
  const navigate=key=>{
    if(!rawDirty)return pindahBagian(key);
    setConfirmation({
      title:'Perubahan JSON belum diterapkan',
      message:'Teks JSON yang Anda sunting belum diterapkan ke rancangan. Pindah bagian dan buang perubahan JSON tersebut?',
      confirmLabel:'Buang perubahan JSON',
      onConfirm:()=>pindahBagian(key),
    });
    return undefined;
  };
  const validate=async(save=false)=>{
    setBusy(save ? 'save' : 'validate');setErrors([]);setValid(false);setWarnings([]);
    try{
      const result=await api.validateTenantKnowledgeBase(branchCode,kb);
      if(!result.ok){setErrors(result.errors || ['Struktur KB belum valid.']);return;}
      setWarnings(result.peringatan || []);
      if(save){
        const response=await api.saveTenantKnowledgeBase(branchCode,kb),normalized=response.knowledge_base || kb;
        setWarnings(response.peringatan || []);
        setKb(normalized);setSaved(normalized);setJsonText(JSON.stringify(normalized,null,2));
        setMeta(previous=>({...previous,sumber:'tersimpan'}));
        notify.success(`KB ${branchCode} berhasil disimpan`);
      }
      setValid(true);
    }catch(error){setErrors(problemMessages(error));}finally{setBusy('');}
  };
  const applyJson=async()=>{
    let parsed;
    try{parsed=parseKbObject(jsonText);}catch(error){setErrors([error.message]);return;}
    setBusy('json');setErrors([]);
    try{
      const result=await api.validateTenantKnowledgeBase(branchCode,parsed);
      if(!result.ok){setErrors(result.errors || ['JSON belum valid.']);return;}
      replace(parsed);setJsonText(JSON.stringify(parsed,null,2));setRawDirty(false);setValid(true);setWarnings(result.peringatan || []);
    }catch(error){setErrors(problemMessages(error));}finally{setBusy('');}
  };
  const reset=()=>setConfirmation({title:'Batalkan perubahan?',message:'Seluruh rancangan cabang ini dikembalikan ke versi terakhir yang dimuat atau disimpan.',confirmLabel:'Batalkan perubahan',destructive:false,onConfirm:()=>{replace(saved);setRawDirty(false);setJsonText(JSON.stringify(saved,null,2));}});
  if(loading)return <div role="status" className="flex items-center gap-3 rounded-xl border border-hairline bg-surface p-8 text-sm text-muted"><Loader2 size={18} className="animate-spin" aria-hidden="true" />Memuat pengetahuan {branchCode}…</div>;
  if(loadError)return <div role="alert" className="rounded-xl border border-error/20 bg-surface p-6"><h3 className="font-medium">KB belum dapat dimuat</h3><p className="my-2 text-sm text-muted">{loadError}</p><button type="button" onClick={()=>{setLoading(true);setReload(v=>v+1);}} className={action}>Coba lagi</button></div>;
  const labels={glossary:'Definisi',knowledge_items:'Dokumen & SQL',catatan_kolom:'Kolom',nilai_map:'Kode',relasi_tabel:'Relasi',contoh_tanya:'Pertanyaan'};
  const total=Object.values(counts).reduce((sum,n)=>sum+n,0);
  const advanced=<details className="kb-advanced"><summary><Settings2 size={14} aria-hidden="true" />Lanjutan<ChevronDown size={13} aria-hidden="true" /></summary><div className="kb-advanced-menu"><button type="button" disabled={rawDirty} onClick={e=>{e.currentTarget.closest('details').open=false;validate();}}><Check size={15} aria-hidden="true" />Validasi rancangan</button>{[['access','Cakupan akses',Shield],['json','JSON lanjutan',Code2]].map(([key,label,Icon])=><button key={key} type="button" onClick={e=>{e.currentTarget.closest('details').open=false;navigate(key);}}><Icon size={15} aria-hidden="true" />{label}</button>)}</div></details>;
  return <section aria-label={`Editor KB ${branchCode}`} className="kb-workspace">
    <header className="kb-workspace-head">
      <div className="min-w-0"><p className="kb-eyebrow">{branchCode} <span aria-hidden="true">/</span> {ENGINE_NAMES[engine] || engine}</p><h3>Pengetahuan cabang</h3><p>{total} entri dalam 6 bagian · Definisi, sumber, dan contoh untuk AI</p></div>
      <div className={`kb-workspace-status ${dirty ? 'is-dirty' : ''}`} role="status">{dirty ? <span className="kb-state-dot" aria-hidden="true" /> : <Check size={14} aria-hidden="true" />}{dirty ? 'Perubahan belum disimpan' : meta?.sumber==='default' ? 'Belum ada KB tersimpan' : 'Sesuai data tersimpan'}</div>
    </header>
    <fieldset disabled={Boolean(busy)} className="min-w-0 disabled:opacity-75">
      <nav aria-label="Bagian KB tenant" className="kb-categories">{KB_SECTIONS.map(item=><button key={item.key} type="button" aria-label={`${item.label} ${counts[item.key]}`} aria-current={active===item.key ? 'page' : undefined} onClick={()=>navigate(item.key)} className="kb-category"><span>{labels[item.key]}</span><span className="kb-category-count">{counts[item.key]}</span></button>)}</nav>
      <div className="kb-panel">
        {section && <>
          <div className="kb-panel-title"><div className="min-w-0"><h4>{section.label}</h4><p>{section.hint}</p></div><button type="button" onClick={()=>setEditing({record:null})} className="kb-button kb-button-primary shrink-0"><Plus size={15} aria-hidden="true" />Tambah entri</button></div>
          <div className="kb-tools">{allEntries.length>0 ? <div className="kb-search"><Search size={16} aria-hidden="true" /><label className="sr-only" htmlFor="kb-search">Cari di {section.label}</label><input id="kb-search" type="search" value={search} onChange={e=>{setSearch(e.target.value);setPage(1);}} placeholder="Cari istilah, sumber, atau isi pengetahuan…" /></div> : <div className="flex-1" />}{advanced}</div>
          {visible.length===0 ? <div className="kb-empty"><span className="kb-empty-icon"><BookOpen size={24} strokeWidth={1.4} aria-hidden="true" /></span><h5>{search ? 'Tidak ada entri yang cocok' : section.empty}</h5><p>{search ? 'Coba nama sumber, istilah, atau bagian isi yang berbeda.' : section.example}</p>{!search && <button type="button" onClick={()=>setEditing({record:null})} className="kb-button"><Plus size={14} aria-hidden="true" />Tambah entri pertama</button>}</div>
          : <div className="kb-list"><div className="kb-list-caption"><span>PENGETAHUAN</span><span>{filtered.length} entri{search ? ' cocok' : ''}</span></div><div className="kb-list-body" role="region" aria-label="Daftar pengetahuan" tabIndex={0}>{visible.map((record,i)=><article key={record.key} className="kb-entry">
            <button type="button" onClick={()=>setEditing({record})} className="kb-entry-main"><span className="kb-entry-index" aria-hidden="true">{String((shownPage-1)*PAGE_SIZE+i+1).padStart(2,'0')}</span><span className="kb-entry-text"><span className="kb-entry-title">{record.title}</span><span className="kb-entry-summary">{record.summary}</span>{active==='knowledge_items' && <span className="kb-entry-tag">{record.entry.kind==='example' ? `Contoh SQL · ${ENGINE_NAMES[record.entry.metadata?.db_engine || 'postgresql'] || record.entry.metadata?.db_engine}` : 'Dokumen / aturan'}{record.entry.metadata?.kb_review?.category==='archived' ? ' · Arsip' : ''}</span>}</span></button>
            <div className="kb-entry-actions"><button type="button" onClick={()=>setEditing({record})} aria-label={`Edit ${record.title}`} title="Edit entri" className="kb-entry-edit"><Pencil size={14} aria-hidden="true" /><span>Edit</span></button><button type="button" onClick={()=>setConfirmation({title:'Hapus pengetahuan ini?',message:`“${record.title}” akan dihapus dari rancangan. Data server berubah setelah Anda menyimpan.`,onConfirm:()=>replace(removeKbEntry(kb,active,record.key))})} aria-label={`Hapus ${record.title}`} title="Hapus entri" className="kb-icon-button hover:text-error"><Trash2 size={14} aria-hidden="true" /></button></div>
          </article>)}</div></div>}
          {filtered.length>0 && <div className="kb-pagination"><span className="font-mono tabular-nums">{(shownPage-1)*PAGE_SIZE+1}–{Math.min(shownPage*PAGE_SIZE,filtered.length)} dari {filtered.length}</span><div className="flex items-center gap-2"><button type="button" title="Halaman sebelumnya" aria-label="Halaman sebelumnya" disabled={shownPage<=1} onClick={()=>setPage(shownPage-1)} className="kb-icon-button disabled:opacity-40"><ChevronLeft size={15} aria-hidden="true" /></button><span className="font-mono tabular-nums">{shownPage} / {pageCount}</span><button type="button" title="Halaman berikutnya" aria-label="Halaman berikutnya" disabled={shownPage>=pageCount} onClick={()=>setPage(shownPage+1)} className="kb-icon-button disabled:opacity-40"><ChevronRight size={15} aria-hidden="true" /></button></div></div>}
        </>}
        {active==='access' && <><div className="kb-panel-title"><div><h4>Cakupan akses tersimpan</h4><p>Ringkasan konfigurasi existing. Pengaturan ini tidak menambah izin database atau mengubah kebijakan role.</p></div>{advanced}</div><div className="my-5 space-y-5">{ACCESS_KEYS.map(key=><section key={key}><h5 className="text-sm font-medium">{{tabel_diizinkan:'Tabel diizinkan',tabel_dilarang:'Tabel dilarang',kolom_dikecualikan:'Kolom dikecualikan'}[key]}</h5><div className="mt-2 max-h-44 overflow-y-auto rounded-lg border border-hairline bg-canvas p-3 text-xs font-mono leading-relaxed">{kb[key]?.length ? kb[key].map((v,i)=><div key={i} className="break-all">{v}</div>) : <span className="font-sans text-muted">Tidak ada entri eksplisit. Akses efektif tetap mengikuti seluruh pengaman server.</span>}</div></section>)}</div></>}
        {active==='json' && <><div className="kb-panel-title"><div><h4>JSON lanjutan</h4><p>Seluruh struktur KB dan metadata. Periksa lalu terapkan ke rancangan sebelum menyimpan.</p></div>{advanced}</div><label htmlFor="kb-json" className="mt-5 block text-xs font-medium">Isi KB lengkap</label><textarea id="kb-json" value={jsonText} onChange={e=>{setJsonText(e.target.value);setRawDirty(true);setValid(false);setErrors([]);}} rows={16} spellCheck={false} className="mt-2 w-full rounded-lg border border-hairline bg-canvas p-4 font-mono text-xs leading-relaxed" /><button type="button" disabled={!rawDirty} onClick={applyJson} className="kb-button my-4">{busy==='json' && <Loader2 size={15} className="animate-spin" aria-hidden="true" />}Periksa & terapkan JSON</button></>}
      </div>
    </fieldset>
    {errors.length>0 && <div role="alert" className="mx-4 mb-4 rounded-lg border border-error/20 bg-error/5 p-4 text-sm text-error sm:mx-6"><p className="font-medium">Belum dapat diterapkan</p><ul className="mt-2 list-inside list-disc space-y-1 break-words">{errors.map((error,i)=><li key={i}>{error}</li>)}</ul></div>}
    {warnings.length>0 && <div role="status" className="mx-4 mb-4 rounded-lg border border-warning/40 bg-warning/10 p-4 text-sm text-body sm:mx-6"><p className="font-medium">Bentrok dengan Katalog Data</p><p className="mt-1 text-xs text-muted">Definisi angka resmi ada di Katalog Data. Entri berikut tetap tersimpan, tetapi tidak dikirim ke AI saat katalog aktif.</p><ul className="mt-2 list-inside list-disc space-y-1 break-words">{warnings.map((warning,i)=><li key={i}>{warning}</li>)}</ul></div>}
    {valid && <p role="status" className="mx-6 mb-4 flex items-start gap-2 text-xs leading-relaxed text-muted"><Check size={15} className="shrink-0 text-success" aria-hidden="true" />Struktur KB valid. Definisi bisnis dan ketepatan contoh SQL tetap perlu bukti sumber.</p>}
    {dirty ? <footer className="kb-savebar"><div className="min-w-0"><p className="kb-savebar-text">{rawDirty ? 'JSON belum diterapkan' : `${changes.length} bagian berubah`}</p><p className="kb-savebar-note">{rawDirty ? 'Periksa & terapkan JSON sebelum menyimpan.' : changes.map(c=>c.label).join(' · ')}</p></div><div className="kb-save-actions flex flex-wrap items-center gap-2"><button type="button" disabled={Boolean(busy)} onClick={reset} className="kb-button">Batalkan perubahan</button><button type="button" disabled={Boolean(busy) || rawDirty} onClick={()=>validate(true)} className="kb-button kb-button-primary">{busy==='save' ? <Loader2 size={15} className="animate-spin" aria-hidden="true" /> : <Save size={15} aria-hidden="true" />}Simpan perubahan</button></div></footer>
      : <footer className="kb-saved-footer"><span>KB ini hanya berlaku untuk cabang {branchCode}.</span><button type="button" disabled={Boolean(busy)} onClick={()=>validate()} className="kb-button">{busy==='validate' ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <Check size={14} aria-hidden="true" />}Validasi</button></footer>}
    {editing && <TenantKbEntryDialog section={section} record={editing.record} branch={branchCode} engine={engine} onClose={()=>setEditing(null)} onApply={values=>replace(writeKbEntry(kb,active,editing.record?.key ?? null,values,{branch:branchCode,id:crypto.randomUUID()}))} />}
    {confirmation && <TenantKbConfirm {...confirmation} onClose={()=>setConfirmation(null)} />}
  </section>;
}
