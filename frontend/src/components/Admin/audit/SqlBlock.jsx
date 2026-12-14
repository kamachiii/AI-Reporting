import {useState} from 'react';
import {Copy,WrapText} from 'lucide-react';
import {salinTeks} from '../../../utils/salinTeks';
import {auditControl as control} from '../../../utils/auditLog';

// Blok SQL bersama (detail Aktivitas dan Query SQL): bungkus baris hanya mengubah tampilan, salin selalu menyalin `sql` utuh.
export default function SqlBlock({sql,title}) {
  const [wrapped,setWrapped]=useState(true);
  return <section className="overflow-hidden rounded-xl border border-hairline bg-surface"><header className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline-soft bg-canvas/40 px-4 py-3"><div><h3 className="text-xs font-semibold">{title}</h3><p className="mt-1 text-[10px] text-muted">SQL asli dari catatan audit</p></div><div className="flex gap-1.5"><button type="button" aria-label="Bungkus baris SQL" title="Bungkus baris SQL" aria-pressed={wrapped} onClick={()=>setWrapped(value=>!value)} className={`${control} px-2.5 ${wrapped ? 'border-primary/25 bg-primary/5 text-primary-active' : ''}`}><WrapText size={14} aria-hidden="true"/></button><button type="button" className={control} onClick={()=>salinTeks(sql,'SQL')}><Copy size={13} aria-hidden="true"/>Salin SQL</button></div></header><pre tabIndex={0} aria-label={`Isi ${title}`} className={`max-w-full overflow-x-auto p-4 font-mono text-xs leading-7 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 ${wrapped ? 'whitespace-pre-wrap break-words' : 'whitespace-pre'}`}>{sql}</pre></section>;
}
