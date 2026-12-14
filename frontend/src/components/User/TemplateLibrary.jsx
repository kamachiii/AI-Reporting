import { FileText, Pencil, Play, Plus, Search, Trash2, X, ChevronLeft, ChevronRight } from 'lucide-react';
import { bagiIsian, templatePeriodLabel, templateQuestionPreview } from '../../utils/templateOptions';

const button='inline-flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-primary/40';
const grains={day:'Per hari',month:'Per bulan',year:'Per tahun'};
import useTemplateCatalog from './useTemplateCatalog';
import { KerangkaDaftarTemplate } from './KerangkaUser';

const tanggalId = new Intl.DateTimeFormat('id-ID', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
function rentangTanggal(awal, akhir) {
  const ubah = (iso) => { const d = new Date(`${iso}T00:00:00Z`); return Number.isNaN(d.getTime()) ? iso : tanggalId.format(d); };
  return `${ubah(awal)} – ${ubah(akhir)}`;
}

export default function TemplateLibrary({ open, version, busy, actionBusy, onCreate, onRun, onEdit, onDelete, onLocationChange }) {
  const catalog=useTemplateCatalog(open,version);
  const {loading,error,data,query}=catalog;
  const shown=data?.data || [];
  const total=data?.total || 0;
  const search=query.q,sort=query.sort;
  const setSearch=value=>{catalog.search(value);onLocationChange?.(`catalog-search:${value}`);};
  const setSort=value=>{catalog.sort(value);onLocationChange?.(`catalog-sort:${value}`);};
  const setPage=value=>{catalog.page(value);onLocationChange?.(`catalog-page:${value}`);};
  return <section className="space-y-5" aria-label="Daftar template tersimpan">
    <div className="flex flex-wrap items-center gap-3">
      <label className="relative min-w-0 flex-1 basis-52"><Search size={15} className="absolute left-3 top-3 text-muted" aria-hidden="true" /><input maxLength={200} type="search" aria-label="Cari template berdasarkan judul atau pertanyaan" value={search} onChange={event=>setSearch(event.target.value)} placeholder="Cari judul atau isi pertanyaan…" className="w-full [&::-webkit-search-cancel-button]:appearance-none rounded-lg border border-hairline bg-surface py-2.5 pl-9 pr-10 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40" />{search && <button type="button" aria-label="Hapus pencarian template" title="Hapus pencarian template" onClick={()=>setSearch('')} className="absolute right-1.5 top-1.5 rounded-md p-1.5 text-muted hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40"><X size={14} aria-hidden="true" /></button>}</label>
      <label className="flex items-center gap-2 text-xs text-muted">Urutkan<select aria-label="Urutkan template" value={sort} onChange={event=>setSort(event.target.value)} className="rounded-lg border border-hairline bg-surface px-2.5 py-2.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"><option value="updated">Terakhir diperbarui</option><option value="name">Nama A–Z</option></select></label><p role="status" className="ml-auto text-xs tabular-nums text-muted">{loading ? 'Memuat…' : error ? 'Jumlah belum tersedia' : `${total} template${search.trim() ? ' cocok' : ''}`}</p>
    </div>
    {error && <div role="alert" className="rounded-lg border border-danger-200 bg-danger-50 p-4 text-xs text-danger-700"><p>{error}</p><button type="button" className={`${button} mt-3 border-hairline bg-surface`} onClick={catalog.reload}>Muat ulang</button></div>}
    {loading && !shown.length && <KerangkaDaftarTemplate />}
    {!loading && !error && !search.trim() && !total && <div className="rounded-xl border border-dashed border-hairline bg-surface px-6 py-10 text-center"><FileText size={24} className="mx-auto text-primary" aria-hidden="true" /><h4 className="mt-4 font-serif text-2xl">Belum ada template</h4><p className="mx-auto mt-2 max-w-sm text-xs leading-relaxed text-muted">Simpan pertanyaan yang sering Anda gunakan. Periode dapat mengikuti pertanyaan atau diatur untuk setiap eksekusi.</p><button type="button" disabled={actionBusy} className={`${button} mt-5 border-primary/25 bg-primary/5 text-primary-active hover:bg-primary/10`} onClick={onCreate}><Plus size={14} aria-hidden="true" />Buat template pertama</button></div>}
    {!loading && !error && search.trim() && !total && <div className="rounded-xl border border-dashed border-hairline bg-surface px-6 py-10 text-center"><h4 className="font-serif text-2xl">Template tidak ditemukan</h4><p className="mt-2 text-xs text-muted">Tidak ada judul atau pertanyaan yang cocok dengan “{search}”.</p><button type="button" className={`${button} mt-4 border-hairline bg-surface text-body hover:bg-surface-soft`} onClick={()=>setSearch('')}>Tampilkan semua template</button></div>}
    {data && data.total_pages>1 && <nav aria-label="Halaman daftar template" className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-3 text-xs text-muted"><p className="tabular-nums">Menampilkan {(data.page-1)*data.per_page+1}–{Math.min(data.page*data.per_page,total)} dari {total}</p><div className="flex items-center gap-2"><button type="button" aria-label="Halaman template sebelumnya" title="Halaman sebelumnya" className={`${button} border-hairline bg-surface`} disabled={loading || data.page<=1} onClick={()=>setPage(data.page-1)}><ChevronLeft size={14} aria-hidden="true" /></button><span className="tabular-nums">{data.page} / {data.total_pages}</span><button type="button" aria-label="Halaman template berikutnya" title="Halaman berikutnya" className={`${button} border-hairline bg-surface`} disabled={loading || data.page>=data.total_pages} onClick={()=>setPage(data.page+1)}><ChevronRight size={14} aria-hidden="true" /></button></div></nav>}
    {shown.length>0 && <ul className="divide-y divide-hairline border-y border-hairline">{shown.map(template=>{
      const preview=templateQuestionPreview(template,search);
      const exceptions=(template.settings?.question_options || []).filter(option=>option.period || option.grain && option.grain!=='question').length;
      const grain=grains[template.settings?.grain];
      const periode=template.settings?.period?.kind==='custom' ? rentangTanggal(template.settings.period.start,template.settings.period.end) : templatePeriodLabel(template.settings?.period).toLowerCase();
      return <li key={template.id}><article aria-label={`Template ${template.name}`} className="grid gap-x-6 gap-y-3 py-5 sm:grid-cols-[minmax(0,1fr)_auto]">
        <div className="min-w-0">
          <h4 className="text-[15px] font-medium leading-snug text-ink text-pretty break-words">{template.name}</h4>
          <p className="mt-1 text-xs text-muted"><span className="tabular-nums">{template.questions.length}</span> pertanyaan · periode <span className="tabular-nums">{periode}</span>{grain && <> · {grain.toLowerCase()}</>}{exceptions>0 && <> · {exceptions} dengan pengaturan khusus</>}</p>
          <ol className="mt-3 space-y-1.5">{preview.map(question=><li key={question.index} className="flex gap-2.5 text-sm leading-relaxed text-body"><span className="w-3 shrink-0 text-right text-xs leading-6 tabular-nums text-muted-soft">{question.index+1}</span><p className="min-w-0 line-clamp-2 whitespace-pre-line break-words">{bagiIsian(question.text).map((b,i)=>b.isian ? <span key={i} className="rounded bg-primary/10 px-1 text-primary-active" title="Diisi saat template dijalankan">{b.isian}</span> : b.teks)}</p></li>)}{template.questions.length>preview.length && <li className="pl-5 text-xs text-muted">+{template.questions.length-preview.length} pertanyaan lainnya</li>}</ol>
        </div>
        <div className="flex items-start gap-1 sm:pt-0.5">
          <button type="button" className="inline-flex items-center gap-1.5 rounded-lg border border-primary/30 px-3.5 py-2 text-xs font-medium text-primary-active hover:bg-primary/8 transition-colors disabled:opacity-40 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:ring-offset-2" disabled={busy || actionBusy} onClick={()=>onRun(template)} aria-label={`Jalankan template ${template.name}`}><Play size={12} aria-hidden="true" className="fill-current" />Jalankan</button>
          <button type="button" className="rounded-lg p-2 text-muted hover:bg-surface-card hover:text-ink transition-colors disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40" disabled={actionBusy} onClick={()=>onEdit(template)} aria-label={`Edit template ${template.name}`} title="Edit template"><Pencil size={15} aria-hidden="true" /></button>
          <button type="button" aria-label={`Hapus template ${template.name}`} title="Hapus template" className="rounded-lg p-2 text-muted transition-colors hover:bg-danger-50 hover:text-danger-700 disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40" disabled={actionBusy} onClick={()=>onDelete(template)}><Trash2 size={15} aria-hidden="true" /></button>
        </div>
      </article></li>;
    })}</ul>}

  </section>;
}
