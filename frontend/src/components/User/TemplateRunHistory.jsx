import { useState } from 'react';
import { ArrowRight, CalendarDays, Search } from 'lucide-react';
import { templateRunSummary } from '../../utils/templateOptions';

const dateText=value=>new Date(value).toLocaleString('id-ID',{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Jakarta'});

export default function TemplateRunHistory({ runs, onOpen }) {
  const [search,setSearch]=useState('');
  const [filter,setFilter]=useState('all');
  const entries=runs.map(run=>({run,summary:templateRunSummary(run)}));
  const shown=entries.filter(({run,summary})=>run.name.toLowerCase().includes(search.toLowerCase()) &&
    (filter==='all' || filter==='success' && summary.category==='success' || filter==='attention' && ['attention','failed'].includes(summary.category) || filter==='waiting' && ['active','waiting'].includes(summary.category)));
  return <div className="space-y-4">
    <div className="flex flex-wrap items-end justify-between gap-3"><div><h3 className="font-serif text-2xl">Riwayat laporan Anda</h3><p className="mt-1.5 text-xs text-muted">Status dan cakupan disimpan saat eksekusi. Membuka hasil tidak menjalankan ulang pertanyaan.</p></div><p className="text-[11px] text-muted font-mono tabular-nums">{runs.length} eksekusi terbaru</p></div>
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-hairline bg-surface p-3">
      <div className="flex flex-wrap gap-1">{[['all','Semua'],['success','Selesai'],['attention','Perlu perhatian'],['waiting','Belum selesai']].map(([key,label])=><button key={key} type="button" aria-pressed={filter===key} onClick={()=>setFilter(key)} className={`rounded-md px-2.5 py-2 text-[11px] font-medium focus-visible:ring-2 focus-visible:ring-primary/40 ${filter===key ? 'bg-primary/8 text-primary-active' : 'text-muted hover:bg-surface-soft'}`}>{label}</button>)}</div>
      <label className="relative min-w-0 flex-1 sm:flex-none sm:w-60"><Search size={14} className="absolute left-2.5 top-2.5 text-muted" aria-hidden="true" /><input aria-label="Cari eksekusi template" className="w-full rounded-lg border border-hairline py-2 pl-8 pr-3 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Cari di riwayat terbaru…" /></label>
    </div>
    {!shown.length && <div className="rounded-xl border border-dashed border-hairline bg-surface p-10 text-center"><p className="font-serif text-xl">{runs.length ? 'Tidak ada eksekusi yang cocok' : 'Belum ada riwayat eksekusi'}</p><p className="mt-2 text-xs text-muted">{runs.length ? 'Coba nama atau filter lain.' : 'Jalankan sebuah template untuk menyimpan hasilnya di sini.'}</p></div>}
    <div className="space-y-3">{shown.map(({run,summary})=>{
      const labels=run.scope_labels || [];
      const ratio=summary.total>0 ? Math.min(100,summary.completed/summary.total*100) : 0;
      return <article key={run.id} className="grid sm:grid-cols-[1fr_auto] gap-4 rounded-xl border border-hairline bg-surface p-4 sm:p-5">
        <div className="min-w-0 space-y-3"><div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0"><h4 className="text-sm font-semibold break-words">{run.name}</h4><p className="mt-1.5 text-[10px] text-muted font-mono tabular-nums">{dateText(run.created_at)} WIB · #{run.id}</p></div><span className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${summary.category==='success' ? 'text-ink' : ['failed','attention'].includes(summary.category) ? 'text-primary-active' : 'text-muted'}`}><span className={`h-1.5 w-1.5 rounded-full ${summary.category==='success' ? 'bg-accent-teal' : ['failed','attention'].includes(summary.category) ? 'bg-primary' : 'bg-muted-soft'}`} aria-hidden="true" />{summary.label}</span></div>
          {summary.total!=null && <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted"><span className="font-mono tabular-nums">{summary.completed}/{summary.total} jawaban selesai</span>{summary.partial>0 && <span>{summary.partial} parsial</span>}{summary.failed>0 && <span>{summary.failed} gagal</span>}{summary.clarification>0 && <span>{summary.clarification} perlu klarifikasi</span>}{summary.pending>0 && <span>{summary.pending} belum dijalankan</span>}{summary.running>0 && <span>{summary.running} tercatat diproses</span>}</div>}
          {summary.total>0 && <div className="h-1 w-full max-w-xs rounded-full bg-surface-soft" aria-label={`${summary.completed} dari ${summary.total} jawaban selesai`}><div className="h-full rounded-full bg-primary/60" style={{width:`${ratio}%`}} /></div>}
          <div className="flex items-start gap-2 border-t border-hairline-soft pt-3 text-[10px] text-muted"><CalendarDays size={13} className="mt-0.5 shrink-0" aria-hidden="true" /><div className="space-y-1 font-mono tabular-nums">{labels.length ? <>{labels.slice(0,2).map(label=><p key={label}>{label}</p>)}{labels.length>2 && <p>+{labels.length-2} cakupan lainnya</p>}</> : <p className="font-sans">Cakupan belum tercatat pada riwayat lama.</p>}</div></div>
        </div><button type="button" onClick={()=>onOpen(run.id)} className="inline-flex items-center justify-center gap-2 self-center rounded-lg border border-hairline px-3 py-2 text-xs font-medium text-primary hover:bg-primary/5 transition-colors focus-visible:ring-2 focus-visible:ring-primary/40">Buka laporan<ArrowRight size={14} aria-hidden="true" /></button>
      </article>;
    })}</div><p className="text-[10px] text-muted">Menampilkan hingga 20 eksekusi terbaru. Status “Diproses” adalah status terakhir yang tersimpan.</p>
  </div>;
}
