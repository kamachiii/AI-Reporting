import { Activity, memo, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { ChevronDown, Printer } from 'lucide-react';
import toast from 'react-hot-toast';
import AssistantAnswerCard from './AssistantAnswerCard';
import ClarificationCard from './ClarificationCard';
import { templateItemStatus, templateRunSummary } from '../../utils/templateOptions';
import { namaBerkasLaporan } from '../../utils/namaBerkasLaporan';
import { cetakLaporan } from './cetakLaporan';

const statusText={pending:'Belum dijalankan',running:'Diproses',completed:'Jawaban selesai',partial:'Hasil parsial',clarification:'Perlu klarifikasi',failed:'Gagal'};
const waktu=value=>value ? new Date(value).toLocaleString('id-ID',{day:'numeric',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Jakarta'}) : '';

// Satu pertanyaan di dalam laporan. Isinya tetap terpasang saat dilipat (Activity) supaya grafik dan statusnya tidak hilang.
const BagianHasil=memo(function BagianHasil({ item, index, branchCode, busy, terbuka, onToggle, onConversation }) {
  const status=templateItemStatus(item);
  const perhatian=['failed','partial','clarification'].includes(status);
  const idisi=`hasil-${index}`;
  return <section data-blok aria-labelledby={`${idisi}-judul`} className="border-t border-hairline pt-6">
    <button type="button" aria-expanded={terbuka} aria-controls={idisi} onClick={()=>onToggle(index)} className="cetak-judul flex w-full items-start gap-3 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40">
      <span className="w-5 shrink-0 pt-0.5 text-right text-base tabular-nums text-muted-soft">{index+1}</span>
      <span className="min-w-0 flex-1">
        <span id={`${idisi}-judul`} className="block whitespace-pre-line break-words text-base font-medium leading-snug text-ink">{item.question}</span>
        {item.scope_label && <span className="mt-1 block text-xs text-muted">{item.scope_label}</span>}
      </span>
      {status!=='completed' && <span aria-live="polite" className={`mt-0.5 inline-flex shrink-0 items-center gap-1.5 text-xs ${perhatian ? 'font-medium text-primary-active' : 'text-muted'}`}><span className={`h-1.5 w-1.5 rounded-full ${perhatian ? 'bg-primary' : 'bg-muted-soft'}`} aria-hidden="true" />{statusText[status] || 'Status belum tersedia'}</span>}
      <ChevronDown size={16} aria-hidden="true" className={`cetak-sembunyi mt-1 shrink-0 text-muted transition-transform motion-reduce:transition-none ${terbuka ? '' : '-rotate-90'}`} />
    </button>
    <Activity mode={terbuka ? 'visible' : 'hidden'}>
      <div id={idisi} className="mt-4 space-y-3 sm:pl-8">
        {item.error && <p className="rounded-lg border border-danger-200 bg-danger-50 p-3 text-sm text-danger-700">{typeof item.error.detail==='string' ? item.error.detail : item.error.detail?.message || item.error.failure?.safe_reason || 'Permintaan gagal.'}</p>}
        {item.answer && (status==='clarification' ? <ClarificationCard answer={item.answer} /> : <AssistantAnswerCard answer={item.answer} question={item.question} branchCode={branchCode} />)}
        {!item.answer && !item.error && ['pending','running'].includes(status) && <p className="text-sm text-muted">{status==='running' ? 'Sedang diproses…' : 'Belum dijalankan.'}</p>}
        {(item.answer?.conversation_id || item.error?.conversation_id) && <button type="button" className="cetak-sembunyi rounded-md py-1.5 text-sm text-primary-active underline underline-offset-2 disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40" disabled={busy} onClick={()=>onConversation(item.answer?.conversation_id || item.error?.conversation_id)}>Buka di percakapan</button>}
      </div>
    </Activity>
  </section>;
});

// Hasil dibaca sebagai satu laporan: semua pertanyaan tersusun ke bawah, bukan satu per satu lewat tab.
export default function TemplateResults({ run, branchCode, busy, onConversation }) {
  const summary=templateRunSummary(run);
  const selesai=summary.category==='success';
  const area=useRef(null);
  const [tertutup,setTertutup]=useState(()=>new Set());
  const [mencetak,setMencetak]=useState(false);
  const toggle=index=>setTertutup(lama=>{const baru=new Set(lama);if(!baru.delete(index))baru.add(index);return baru;});
  const adaJawaban=run.items.some(item=>item.answer);
  const cetak=async()=>{
    if (mencetak) return;
    setMencetak(true);
    const semula=tertutup;
    // Bagian yang dilipat ikut dicetak: buka semuanya dulu, lalu kembalikan lipatannya.
    flushSync(()=>setTertutup(new Set()));
    try { await cetakLaporan(area.current,namaBerkasLaporan({nama:run.name,cabang:branchCode,tanggal:run.created_at})); }
    catch { toast.error('Laporan gagal disiapkan untuk dicetak.'); }
    finally { setTertutup(semula); setMencetak(false); }
  };
  return <div ref={area} className="mx-auto max-w-3xl space-y-7">
    <header className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <h3 className="font-serif text-3xl leading-tight text-balance">{run.name}</h3>
        <p className="mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-sm text-muted">
          <span className={`inline-flex items-center gap-1.5 ${selesai ? 'text-body' : 'font-medium text-primary-active'}`}><span className={`h-1.5 w-1.5 rounded-full ${selesai ? 'bg-accent-teal' : 'bg-primary'}`} aria-hidden="true" />{summary.label}</span>
          {summary.total!=null && <><span aria-hidden="true">·</span><span className="tabular-nums">{summary.completed} dari {summary.total} jawaban selesai</span></>}
          {run.created_at && <><span aria-hidden="true">·</span><span className="tabular-nums">{waktu(run.created_at)} WIB</span></>}
        </p>
        <p className="mt-1 hidden text-sm text-muted print:block">Cabang {branchCode}</p>
      </div>
      <button type="button" onClick={cetak} disabled={!adaJawaban || mencetak} title="Buka dialog cetak, lalu pilih Simpan sebagai PDF" className="cetak-sembunyi inline-flex shrink-0 items-center gap-2 rounded-lg border border-hairline bg-surface px-3.5 py-2 text-sm text-body transition-colors hover:border-primary/40 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40"><Printer size={15} aria-hidden="true" />{mencetak ? 'Menyiapkan…' : 'Cetak / simpan PDF'}</button>
    </header>
    <div className="space-y-6">{run.items.map((item,index)=><BagianHasil key={index} item={item} index={index} branchCode={branchCode} busy={busy} terbuka={!tertutup.has(index)} onToggle={toggle} onConversation={onConversation} />)}</div>
  </div>;
}
