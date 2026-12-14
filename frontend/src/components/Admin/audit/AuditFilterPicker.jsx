import {useEffect,useId,useRef,useState} from 'react';
import {Search,X} from 'lucide-react';
import {auditFilterOptions} from '../../../utils/auditLog';

/** Inline multi-select choices stay inside the dialog and retain keyboard access. */
export default function AuditFilterPicker({kind,label,values,value,onChange,labelOf}) {
  const id=useId(),search=useRef(null),choices=useRef(null);
  const [query,setQuery]=useState('');
  const selected=Array.isArray(value) ? value : value ? [value] : [];
  const items=auditFilterOptions(kind,values,selected,query,labelOf);
  const total=auditFilterOptions(kind,values,selected,'',labelOf).length;
  const allVisibleSelected=items.length>0 && items.every(item=>selected.includes(item.value));
  useEffect(()=>{search.current?.focus({preventScroll:true});},[]);
  const toggle=value=>onChange(selected.includes(value) ? selected.filter(item=>item!==value) : [...selected,value]);
  return <section className="min-w-0 overflow-hidden rounded-xl border border-hairline bg-surface" aria-label={`Pilihan ${label.toLowerCase()}`}>
      <div className="p-3 pb-2">
        <label className="flex min-w-0 items-center gap-2 rounded-lg border border-hairline bg-canvas px-3 focus-within:ring-2 focus-within:ring-primary/30">
          <Search size={14} className="shrink-0 text-muted" aria-hidden="true"/>
          <input ref={search} aria-label={`Cari ${label.toLowerCase()} log`} placeholder={`Cari ${label.toLowerCase()}…`} value={query}
            onChange={event=>setQuery(event.target.value)}
            onKeyDown={event=>{if(event.key==='ArrowDown'){event.preventDefault();(choices.current?.querySelector('input:checked') || choices.current?.querySelector('input'))?.focus();}}}
            className="min-w-0 flex-1 bg-transparent py-2.5 text-xs focus-visible:outline-none focus-visible:ring-0"/>
          {query && <button type="button" aria-label={`Bersihkan pencarian ${label.toLowerCase()}`} title={`Bersihkan pencarian ${label.toLowerCase()}`} onClick={()=>{setQuery('');search.current?.focus();}} className="rounded p-1 text-muted focus-visible:ring-2 focus-visible:ring-primary/40"><X size={13} aria-hidden="true"/></button>}
        </label>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <p role="status" aria-live="polite" className="text-[10px] text-muted"><span className="font-mono tabular-nums">{selected.length} dipilih</span> · {items.length}{query ? ` dari ${total}` : ''} pilihan{values===undefined ? ' · Pilihan audit belum dimuat' : ''}</p>
          <div className="flex flex-wrap gap-1">
            <button type="button" disabled={!items.length || allVisibleSelected} onClick={()=>onChange([...new Set([...selected,...items.map(item=>item.value)])])} className="min-h-11 rounded px-2 text-[10px] font-medium text-primary-active hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-40">Pilih hasil</button>
            <button type="button" disabled={!selected.length} onClick={()=>onChange([])} className="min-h-11 rounded px-2 text-[10px] font-medium text-muted hover:bg-canvas focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-40">Hapus semua pilihan</button>
          </div>
        </div>
      </div>
      <div ref={choices} role="group" aria-label={`${label} log`} className="max-h-36 overflow-y-auto overscroll-contain px-2 pb-2 sm:max-h-40">
        {items.map(item=><label key={item.value} title={item.value} className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-xs transition-colors hover:bg-canvas focus-within:ring-2 focus-within:ring-primary/40 ${selected.includes(item.value) ? 'bg-primary/5 text-primary-active' : 'text-body'}`}>
          <input type="checkbox" name={id} value={item.value} checked={selected.includes(item.value)} onChange={()=>toggle(item.value)} className="h-4 w-4 shrink-0 accent-primary"/>
          <span className="min-w-0 break-words [overflow-wrap:anywhere]">{item.label}</span>
        </label>)}
        {!items.length && <p className="px-3 py-5 text-xs leading-relaxed text-muted">{query ? `Tidak ada ${label.toLowerCase()} yang cocok. Coba kata pencarian lain.` : `Belum ada opsi ${label.toLowerCase()} yang tersedia.`}</p>}
      </div>
  </section>;
}
