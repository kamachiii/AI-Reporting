import {useId,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {X,ExternalLink,Database} from 'lucide-react';
import {auditControl as control,auditDate,auditTautanLog,auditTautanSql,llmRowView,llmTokenBaris,objek} from '../../../utils/auditLog';
import AuditDialogFrame from './AuditDialogFrame';

const teks=value=>value==null || value==='' ? 'Belum tercatat' : typeof value==='number' ? value.toLocaleString('id-ID') : String(value);
const PROMPT=[['system','Sistem'],['tools','Definisi tool'],['tool_count','Jumlah tool'],['messages','Pesan'],['message_count','Jumlah pesan']];

// Panel samping satu panggilan LLM: semua field jejak dari baris API, plus tautan ke log induk di Aktivitas dan ke SQL log itu.
export default function LlmDetailPanel({row:aktif,onClose}) {
  const titleId=useId(),content=useRef(null);
  // Isi terakhir dipertahankan selama animasi tutup, supaya panel tidak berkedip kosong.
  const [terakhir,setTerakhir]=useState(null);
  if(aktif && aktif!==terakhir) setTerakhir(aktif);
  const row=aktif || terakhir;
  const view=llmRowView(row),trace=objek(row?.trace),prompt=objek(trace.prompt_chars),tokens=llmTokenBaris(view.token);
  const tautan=auditTautanLog(row?.log_id),tautanSql=auditTautanSql(row?.log_id);
  const fields=[
    ['Fase',trace.phase ? `${view.fase}${view.fase!==trace.phase ? ` (${trace.phase})` : ''}` : null],['Hasil (outcome)',view.hasil],
    ['Durasi',view.durasi],['Model aktual',trace.provider_model ?? row?.provider_model],['Alasan selesai (finish_reason)',trace.finish_reason],
    ['Jumlah panggilan tool',trace.tool_call_count],['Token output',trace.output_tokens],['Token reasoning',trace.reasoning_tokens],
    ['Urutan panggilan (index)',trace.index],['Koreksi setelah gerbang',trace.prior_rejection_gate],
  ];
  return <AuditDialogFrame id={aktif ? aktif.id : ''} titleId={titleId} contentRef={content} onClose={onClose}>
    <header className="shrink-0 border-b border-hairline bg-surface px-5 py-4"><div className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="text-[10px] uppercase tracking-widest text-primary">Panggilan LLM</p><h2 id={titleId} className="mt-1 font-serif text-2xl">{view.judul}</h2><time className="mt-2 block font-mono text-[10px] text-muted tabular-nums" dateTime={row?.created_at}>{auditDate(row?.created_at)}</time><p className="mt-2 break-words text-[11px] text-muted">{row?.user_name || 'Pengguna belum tercatat'} · {row?.branch_code || 'Cabang belum tercatat'}</p></div><button type="button" aria-label="Tutup detail panggilan" title="Tutup detail panggilan" className={`${control} shrink-0 px-2.5`} onClick={onClose}><X size={16} aria-hidden="true"/></button></div>
      {(tautan || tautanSql) && <div className="mt-4 flex flex-wrap gap-2">{tautan && <Link to={tautan} className={control}><ExternalLink size={13} aria-hidden="true"/>Buka log #{row.log_id} di Aktivitas</Link>}{tautanSql && <Link to={tautanSql} className={control}><Database size={13} aria-hidden="true"/>Lihat SQL log ini</Link>}</div>}
    </header>
    <div ref={content} className="min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain px-5 py-5">
      {!row ? null : <>
        <dl className="grid grid-cols-2 gap-x-5 gap-y-4 rounded-xl border border-hairline bg-surface p-4">{fields.map(([label,value])=><div key={label} className="min-w-0"><dt className="text-[10px] text-muted">{label}</dt><dd className="mt-1.5 break-words text-xs font-medium">{teks(value)}</dd></div>)}</dl>
        <section className="rounded-xl border border-hairline bg-surface p-4"><h3 className="text-sm font-medium">Token panggilan ini</h3>{tokens.length ? <dl className="mt-4 grid grid-cols-3 gap-x-4 gap-y-4">{tokens.map(([label,value])=><div key={label} className="min-w-0"><dt className="text-[10px] text-muted">{label}</dt><dd className="mt-1.5 break-words font-mono text-sm tabular-nums">{value}</dd></div>)}</dl> : <p className="mt-3 text-xs text-muted">Belum tercatat. Pemakaian token log ini tidak selaras dengan jejak panggilan, jadi tidak dicocokkan.</p>}<p className="mt-4 border-t border-hairline-soft pt-3 text-[11px] leading-relaxed text-muted">Cache merupakan bagian input.</p></section>
        <section className="rounded-xl border border-hairline bg-surface p-4"><h3 className="text-sm font-medium">Ukuran prompt (karakter)</h3>{Object.keys(prompt).length ? <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-4">{PROMPT.filter(([key])=>key in prompt).map(([key,label])=><div key={key} className="min-w-0"><dt className="text-[10px] text-muted">{label}</dt><dd className="mt-1.5 font-mono text-sm tabular-nums">{teks(prompt[key])}</dd></div>)}</dl> : <p className="mt-3 text-xs text-muted">Belum tercatat.</p>}<p className="mt-4 border-t border-hairline-soft pt-3 text-[11px] leading-relaxed text-muted">Hanya ukuran; isi prompt dan jawaban tidak disimpan.</p></section>
        <details className="rounded-xl border border-hairline bg-surface p-4"><summary className="cursor-pointer text-xs font-medium focus-visible:ring-2 focus-visible:ring-primary/40">Jejak asli</summary><pre className="mt-3 max-h-96 overflow-auto font-mono text-[11px] leading-relaxed">{JSON.stringify(trace,null,2)}</pre></details>
      </>}
    </div>
  </AuditDialogFrame>;
}
