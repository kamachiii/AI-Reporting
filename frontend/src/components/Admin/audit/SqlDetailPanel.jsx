import {useId,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {X,ExternalLink,Cpu} from 'lucide-react';
import {auditControl as control,auditDate,auditTautanLlm,auditTautanLog,gerbangLabel,sqlFinalBeda,sqlJudul,sqlRowView,sqlTeksBukti,objek} from '../../../utils/auditLog';
import AuditDialogFrame from './AuditDialogFrame';
import SqlBlock from './SqlBlock';
import SqlHasil from './SqlHasil';

const teks=value=>value==null || value==='' ? 'Belum tercatat' : String(value);
const Bukti=({judul,nilai,catatan})=>{
  const isi=sqlTeksBukti(nilai);
  return <section className="rounded-xl border border-hairline bg-surface p-4"><h3 className="text-sm font-medium">{judul}</h3>{isi ? <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed">{isi}</pre> : <p className="mt-3 text-xs text-muted">Belum tercatat.</p>}{catatan && <p className="mt-3 border-t border-hairline-soft pt-3 text-[11px] leading-relaxed text-muted">{catatan}</p>}</section>;
};

// Panel samping satu percobaan SQL: SQL utuh (dan final_sql bila beda), alasan, bukti kegagalan/EXPLAIN, serta tautan ke log induk.
// Semua nilai dirender sebagai teks; panel ini tidak menjalankan query.
export default function SqlDetailPanel({row:aktif,onClose}) {
  const titleId=useId(),content=useRef(null);
  // Isi terakhir dipertahankan selama animasi tutup, supaya panel tidak berkedip kosong.
  const [terakhir,setTerakhir]=useState(null);
  if(aktif && aktif!==terakhir) setTerakhir(aktif);
  const row=aktif || terakhir;
  const view=sqlRowView(row),attempt=objek(row?.attempt),final=sqlFinalBeda(row);
  const tautan=auditTautanLog(row?.log_id),tautanLlm=auditTautanLlm(row?.log_id);
  const fields=[
    ['Hasil',view.hasil.label],['Gerbang',row?.gate ? `${gerbangLabel(row.gate)}${gerbangLabel(row.gate)!==row.gate ? ` (${row.gate})` : ''}` : row?.hasil==='lolos' ? 'Tidak ada (lolos)' : null],
    ['Peran hasil (result_role)',attempt.result_role],['Tanda',view.tanda.join(', ') || 'Tidak ada'],
  ];
  return <AuditDialogFrame id={aktif ? aktif.id : ''} titleId={titleId} contentRef={content} onClose={onClose}>
    <header className="shrink-0 border-b border-hairline bg-surface px-5 py-4"><div className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="text-[10px] uppercase tracking-widest text-primary">Query SQL</p><h2 id={titleId} className="mt-1 font-serif text-2xl">{sqlJudul(row)}</h2><div className="mt-2 flex flex-wrap items-center gap-2"><SqlHasil row={row}/><time className="font-mono text-[10px] text-muted tabular-nums" dateTime={row?.created_at}>{auditDate(row?.created_at)}</time></div><p className="mt-2 break-words text-[11px] text-muted">{row?.user_name || 'Pengguna belum tercatat'} · {row?.branch_code || 'Cabang belum tercatat'}</p></div><button type="button" aria-label="Tutup detail query SQL" title="Tutup detail query SQL" className={`${control} shrink-0 px-2.5`} onClick={onClose}><X size={16} aria-hidden="true"/></button></div>
      {(tautan || tautanLlm) && <div className="mt-4 flex flex-wrap gap-2">{tautan && <Link to={tautan} className={control}><ExternalLink size={13} aria-hidden="true"/>Buka log #{row.log_id} di Aktivitas</Link>}{tautanLlm && <Link to={tautanLlm} className={control}><Cpu size={13} aria-hidden="true"/>Panggilan LLM log #{row.log_id}</Link>}</div>}
    </header>
    <div ref={content} className="min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain px-5 py-5">
      {!row ? null : <div key={row.id} className="space-y-5">
        {view.sql ? <SqlBlock title="SQL yang diajukan" sql={row.sql}/> : <p className="text-xs text-muted">SQL belum tercatat.</p>}
        {final && <SqlBlock title="SQL akhir (final_sql)" sql={final}/>}
        <dl className="grid grid-cols-2 gap-x-5 gap-y-4 rounded-xl border border-hairline bg-surface p-4">{fields.map(([label,value])=><div key={label} className="min-w-0"><dt className="text-[10px] text-muted">{label}</dt><dd className="mt-1.5 break-words text-xs font-medium">{teks(value)}</dd></div>)}</dl>
        <section className="rounded-xl border border-hairline bg-surface p-4"><h3 className="text-sm font-medium">Alasan (reason)</h3>{view.alasan ? <p className="mt-3 whitespace-pre-wrap break-words text-xs leading-relaxed">{view.alasan}</p> : <p className="mt-3 text-xs text-muted">Belum tercatat.</p>}</section>
        <Bukti judul="Kegagalan (failure)" nilai={attempt.failure}/>
        <Bukti judul="Estimasi EXPLAIN" nilai={attempt.explain} catatan="Estimasi planner dari verifier, bukan hasil eksekusi."/>
        {row.tunggal===true && <p className="text-[11px] leading-relaxed text-muted">Log ini tidak memiliki daftar percobaan SQL terperinci (log lama atau log multi-bagian); yang tampil adalah SQL akhir log, dan hasilnya diturunkan dari status log.</p>}
        <p className="text-[11px] text-muted">Panel ini tidak menjalankan query. Membungkus baris hanya mengubah tampilan; SQL yang disalin tetap asli. Durasi per percobaan tidak dicatat.</p>
      </div>}
    </div>
  </AuditDialogFrame>;
}
