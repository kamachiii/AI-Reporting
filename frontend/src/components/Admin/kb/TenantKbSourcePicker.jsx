import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Database, Search, X } from 'lucide-react';

const NAMES={postgresql:'PostgreSQL',mysql:'MySQL',mariadb:'MariaDB',sqlserver:'SQL Server',clickhouse:'ClickHouse'};
const PAGE_SIZE=12;

function PickerDialog({open,tenants,selected,onSelect,onClose}) {
  const [search,setSearch]=useState('');
  const [page,setPage]=useState(1);
  // Dialog bawaan browser hilang seketika saat close(); kelas .dialog-keluar
  // menahannya sebentar supaya animasinya sempat berjalan.
  const [menutup,setMenutup]=useState(false);
  const tutup=()=>{if(menutup)return;setMenutup(true);window.setTimeout(onClose,180);};
  const deferred=useDeferredValue(search);
  const dialog=useRef(null);
  const filtered=useMemo(()=>{
    const q=deferred.trim().toLocaleLowerCase('id-ID');
    return tenants.filter(t=>`${t.branch_code} ${t.db_name_label || ''} ${t.db_engine || ''}`.toLocaleLowerCase('id-ID').includes(q));
  },[tenants,deferred]);
  const pages=Math.max(1,Math.ceil(filtered.length/PAGE_SIZE)),current=Math.min(page,pages);
  useEffect(()=>{
    const node=dialog.current,opener=document.activeElement;
    if(!node) return undefined;
    if(open){
      if(!node.open){node.showModal();node.querySelector('input[type="search"]')?.focus();}
      return undefined;
    }
    if(!node.open) return undefined;
    node.classList.add('dialog-keluar');
    const jeda=window.setTimeout(()=>{
      node.classList.remove('dialog-keluar');
      if(node.open)node.close();
      if(opener?.isConnected)opener.focus({preventScroll:true});
    },180);
    return ()=>window.clearTimeout(jeda);
  },[open]);
  return <dialog ref={dialog} aria-labelledby="kb-source-title" onCancel={e=>{e.preventDefault();tutup();}} onKeyDownCapture={e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();tutup();}}} className={`kb-source-dialog dialog-animasi${menutup ? ' dialog-keluar' : ''}`}>
    <header className="kb-dialog-head"><div><p className="kb-eyebrow">SUMBER PENGETAHUAN</p><h3 id="kb-source-title">Pilih cabang</h3><p>Setiap cabang mempunyai KB dan sumber datanya sendiri.</p></div><button type="button" aria-label="Tutup pemilih cabang" title="Tutup" onClick={tutup} className="kb-icon-button"><X size={18} aria-hidden="true" /></button></header>
    <div className="kb-source-search"><Search size={17} aria-hidden="true" /><label className="sr-only" htmlFor="kb-tenant-search">Cari cabang KB</label><input id="kb-tenant-search" type="search" placeholder="Cari kode cabang, nama database, atau engine…" value={search} onChange={e=>{setSearch(e.target.value);setPage(1);}} /></div>
    <div className="kb-source-list" aria-label="Daftar cabang">
      {filtered.slice((current-1)*PAGE_SIZE,current*PAGE_SIZE).map(t=><button key={t.branch_code} type="button" onClick={()=>onSelect(t.branch_code)} aria-pressed={selected===t.branch_code} className={`kb-source-option ${selected===t.branch_code ? 'is-selected' : ''}`}>
        <span className="kb-source-icon"><Database size={18} strokeWidth={1.6} aria-hidden="true" /></span><span className="min-w-0 flex-1"><span className="kb-source-code">{t.branch_code}</span><span className="kb-source-name">{t.db_name_label || 'Database terdaftar'}</span></span><span className="kb-engine-tag">{NAMES[t.db_engine] || t.db_engine || 'PostgreSQL'}</span>{selected===t.branch_code && <Check size={17} aria-hidden="true" className="text-primary" />}
      </button>)}
      {!filtered.length && <p className="p-8 text-center text-sm text-muted">Tidak ada cabang yang cocok. Coba nama atau kode lain.</p>}
    </div>
    <footer className="kb-source-footer"><span>{filtered.length} cabang</span><div className="flex items-center gap-3"><button type="button" disabled={current===1} onClick={()=>setPage(current-1)}>Sebelumnya</button><span>{current} / {pages}</span><button type="button" disabled={current===pages} onClick={()=>setPage(current+1)}>Berikutnya</button></div></footer>
  </dialog>;
}

export default function TenantKbSourcePicker({tenants,value,disabled,onChange}) {
  const [open,setOpen]=useState(false);
  const selected=tenants.find(t=>t.branch_code===value);
  return <>
    <button type="button" disabled={disabled || !tenants.length} onClick={()=>setOpen(true)} aria-haspopup="dialog" aria-label="Pilih cabang" className="kb-source-trigger">
      <Database size={17} aria-hidden="true" /><span className="min-w-0"><span className="kb-source-trigger-caption">Cabang aktif</span><span className="kb-source-trigger-name">{value || 'Pilih cabang'}<span className="hidden sm:inline"> · {selected?.db_name_label || 'Database'}</span></span></span><ChevronDown size={16} aria-hidden="true" />
    </button>
    {/* Selalu ter-mount: kalau dilepas kondisional, animasi keluarnya dialog
        tidak pernah sempat berjalan. */}
    <PickerDialog open={open} tenants={tenants} selected={value} onClose={()=>setOpen(false)} onSelect={async code=>{if(code===value)return setOpen(false);const hasil=await onChange(code);if(hasil!==false)setOpen(false);return undefined;}} />
  </>;
}
