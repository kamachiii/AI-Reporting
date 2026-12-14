import {useId,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {X,ExternalLink} from 'lucide-react';
import {adminRowView,auditControl as control,auditDate} from '../../../utils/auditLog';
import AuditDialogFrame from './AuditDialogFrame';
import AuditStatus from './AuditStatus';

const teks=value=>value==null || value==='' ? 'Belum tercatat' : String(value);

// Panel samping ringkas satu tindakan admin. Semua nilai (objek, pesan galat) dirender sebagai teks, tidak pernah sebagai HTML.
export default function AdminDetailPanel({row:aktif,onClose}) {
  const titleId=useId(),content=useRef(null);
  // Isi terakhir dipertahankan selama animasi tutup, supaya panel tidak berkedip kosong.
  const [terakhir,setTerakhir]=useState(null);
  if(aktif && aktif!==terakhir) setTerakhir(aktif);
  const row=aktif || terakhir;
  const view=adminRowView(row);
  const fields=[['Aksi (kode)',view.aksiMentah],['Objek',view.objek],['Aktor',view.aktor],['Cabang',view.cabang]];
  return <AuditDialogFrame id={aktif ? aktif.id : ''} titleId={titleId} contentRef={content} onClose={onClose}>
    <header className="shrink-0 border-b border-hairline bg-surface px-5 py-4"><div className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="text-[10px] uppercase tracking-widest text-primary">Tindakan Admin</p><h2 id={titleId} className="mt-1 break-words font-serif text-2xl">{view.aksi}</h2><div className="mt-2 flex flex-wrap items-center gap-2">{row && <AuditStatus log={row}/>}<time className="font-mono text-[10px] text-muted tabular-nums" dateTime={row?.created_at}>{auditDate(row?.created_at)}</time></div></div><button type="button" aria-label="Tutup detail tindakan admin" title="Tutup detail tindakan admin" className={`${control} shrink-0 px-2.5`} onClick={onClose}><X size={16} aria-hidden="true"/></button></div>
      {(view.tujuan || view.tautanLog) && <div className="mt-4 flex flex-wrap gap-2">{view.tujuan && <Link to={view.tujuan} className={control}><ExternalLink size={13} aria-hidden="true"/>Buka {view.tujuanLabel}</Link>}{view.tautanLog && <Link to={view.tautanLog} className={control}><ExternalLink size={13} aria-hidden="true"/>Buka log #{row.id} di Aktivitas</Link>}</div>}
    </header>
    <div ref={content} className="min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain px-5 py-5">
      {!row ? null : <div key={row.id} className="space-y-5">
        <dl className="grid grid-cols-2 gap-x-5 gap-y-4 rounded-xl border border-hairline bg-surface p-4">{fields.map(([label,value])=><div key={label} className="min-w-0"><dt className="text-[10px] text-muted">{label}</dt><dd className="mt-1.5 break-words text-xs font-medium">{teks(value)}</dd></div>)}</dl>
        <section className="rounded-xl border border-hairline bg-surface p-4"><h3 className="text-sm font-medium">Pesan galat</h3>{view.error ? <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed">{view.error}</pre> : <p className="mt-3 text-xs text-muted">Tidak ada pesan galat.</p>}</section>
        <p className="text-[11px] leading-relaxed text-muted">Hanya tindakan yang dicatat sebagai log admin. Perubahan sebelum dan sesudah tidak disimpan.</p>
      </div>}
    </div>
  </AuditDialogFrame>;
}
