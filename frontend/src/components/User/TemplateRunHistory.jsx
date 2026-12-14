import { useState } from 'react';
import { Search } from 'lucide-react';
import { templateRunSummary } from '../../utils/templateOptions';

const dateText=value=>new Date(value).toLocaleString('id-ID',{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Jakarta'});

export default function TemplateRunHistory({ runs, onOpen }) {
  const [search,setSearch]=useState('');
  const [filter,setFilter]=useState('all');
  const entries=runs.map(run=>({run,summary:templateRunSummary(run)}));
  const shown=entries.filter(({run,summary})=>run.name.toLowerCase().includes(search.toLowerCase()) &&
    (filter==='all' || filter==='success' && summary.category==='success' || filter==='attention' && ['attention','failed'].includes(summary.category) || filter==='waiting' && ['active','waiting'].includes(summary.category)));
  return <div className="space-y-5">
    <h3 className="sr-only">Riwayat laporan Anda</h3>
    <div className="flex flex-wrap items-center gap-3">
      <label className="relative min-w-0 flex-1 basis-52"><Search size={15} className="absolute left-3 top-3 text-muted" aria-hidden="true" /><input aria-label="Cari eksekusi template" className="w-full rounded-lg border border-hairline bg-surface py-2.5 pl-9 pr-3 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Cari di riwayat terbaru…" /></label>
      <div role="group" aria-label="Saring status" className="flex flex-wrap gap-1">{[['all','Semua'],['success','Selesai'],['attention','Perlu perhatian'],['waiting','Belum selesai']].map(([key,label])=><button key={key} type="button" aria-pressed={filter===key} onClick={()=>setFilter(key)} className={`rounded-full px-3 py-1.5 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${filter===key ? 'bg-ink font-medium text-canvas' : 'text-muted hover:bg-surface-card hover:text-ink'}`}>{label}</button>)}</div>
    </div>
    {!shown.length && <div className="py-14 text-center"><p className="font-serif text-xl">{runs.length ? 'Tidak ada eksekusi yang cocok' : 'Belum ada riwayat eksekusi'}</p><p className="mt-2 text-xs text-muted">{runs.length ? 'Coba nama atau filter lain.' : 'Jalankan sebuah template untuk menyimpan hasilnya di sini.'}</p></div>}
    {shown.length>0 && <ul className="divide-y divide-hairline border-y border-hairline">{shown.map(({run,summary})=>{
      const labels=run.scope_labels || [];
      const ratio=summary.total>0 ? Math.min(100,summary.completed/summary.total*100) : 0;
      const perhatian=['failed','attention'].includes(summary.category);
      return <li key={run.id}><article className="grid gap-x-6 gap-y-3 py-5 sm:grid-cols-[minmax(0,1fr)_auto]">
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1"><h4 className="text-[15px] font-medium text-ink break-words">{run.name}</h4><span className={`inline-flex items-center gap-1.5 text-xs ${summary.category==='success' ? 'text-body' : perhatian ? 'font-medium text-primary-active' : 'text-muted'}`}><span className={`h-1.5 w-1.5 rounded-full ${summary.category==='success' ? 'bg-accent-teal' : perhatian ? 'bg-primary' : 'bg-muted-soft'}`} aria-hidden="true" />{summary.label}</span></div>
          <p className="mt-1 text-xs text-muted tabular-nums">{dateText(run.created_at)} WIB{labels.length ? <> · {labels[0]}{labels.length>1 && ` (+${labels.length-1} cakupan)`}</> : null}</p>
          {summary.total!=null && <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-body">
            {summary.total>0 && <div className="h-1.5 w-24 overflow-hidden rounded-full bg-surface-card" aria-hidden="true"><div className={`h-full rounded-full ${perhatian ? 'bg-primary' : 'bg-accent-teal'}`} style={{width:`${ratio}%`}} /></div>}
            <span className="tabular-nums" aria-label={`${summary.completed} dari ${summary.total} jawaban selesai`}>{summary.completed} dari {summary.total} jawaban selesai</span>
            {[[summary.partial,'parsial'],[summary.failed,'gagal'],[summary.clarification,'perlu klarifikasi'],[summary.pending,'belum dijalankan'],[summary.running,'tercatat diproses']].filter(([n])=>n>0).map(([n,teks])=><span key={teks} className="text-muted tabular-nums">· {n} {teks}</span>)}
          </div>}
        </div>
        <div className="flex items-start sm:pt-0.5"><button type="button" onClick={()=>onOpen(run.id)} className="inline-flex items-center gap-1.5 rounded-lg border border-hairline px-3.5 py-2 text-xs font-medium text-body hover:bg-surface-card hover:text-ink transition-colors focus-visible:ring-2 focus-visible:ring-primary/40">Buka laporan</button></div>
      </article></li>;
    })}</ul>}
    <p className="text-xs text-muted">{runs.length} eksekusi terbaru ditampilkan (paling banyak 20). Membuka laporan tidak menjalankan ulang pertanyaan.</p>
  </div>;
}
