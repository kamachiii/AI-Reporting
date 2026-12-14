import {memo} from 'react';
import {ArrowUpDown,ArrowUp,ArrowDown,ArrowUpRight,SearchX} from 'lucide-react';
import {auditControl as control} from '../../../utils/auditLog';
import {activateAuditRow} from '../../../utils/auditRowInteraction';

// Daftar generik log turunan. `kolom`: [{key,label,sortKey?,render(row)}]; kolom pertama berisi tombol
// pembuka baris. `kartu(row)` mengisi tampilan sempit. `urutan`: [['kolom:arah','Label']] untuk pilihan urutan.
function LogTurunanList({data,loading,scope,judul,satuan,kolom,kartu,urutan,selectedId,onOpen,onSort,onPage}) {
  const rows=data?.data || [],total=data?.total || 0,page=data?.page || scope.page;
  const pages=Math.max(1,Math.ceil(total/20));
  const order=`${scope.sort_by}:${scope.sort_dir}`;
  const sort=(key,label)=>{
    const Icon=scope.sort_by!==key ? ArrowUpDown : scope.sort_dir==='asc' ? ArrowUp : ArrowDown;
    return <button type="button" onClick={()=>onSort(key)} className="-mx-2 -my-1.5 inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 transition-colors hover:bg-primary/10 hover:text-primary-active focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40">{label}<Icon size={12} aria-hidden="true"/></button>;
  };
  const ariaSort=key=>scope.sort_by===key ? scope.sort_dir==='asc' ? 'ascending' : 'descending' : 'none';
  return <section aria-label={`Daftar ${judul.toLowerCase()}`} aria-busy={loading} className="overflow-hidden rounded-xl border border-hairline bg-surface">
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline-soft px-4 py-4 sm:px-5"><div><p className="text-sm font-semibold">{judul} <span className="ml-2 rounded-md bg-canvas px-2 py-1 font-mono text-xs font-normal text-muted tabular-nums">{data ? total.toLocaleString('id-ID') : '…'}</span></p><p className="mt-1.5 text-[11px] text-muted">20 {satuan} per halaman · klik baris untuk melihat detail</p></div><p className="hidden text-[11px] text-muted lg:block">{scope.sort_by==='created_at' && scope.sort_dir==='desc' ? 'Terbaru terlebih dahulu' : 'Urutan khusus'}</p><select aria-label={`Urutan ${judul.toLowerCase()}`} value={order} onChange={event=>{const [key,direction]=event.target.value.split(':');onSort(key,direction);}} className={`${control} max-w-full px-2 py-1.5 text-[11px] lg:hidden`}>{urutan.map(([value,label])=><option key={value} value={value}>{label}</option>)}{!urutan.some(([value])=>value===order) && <option value={order}>Urutan dari tautan</option>}</select></header>
    {!data ? <div role="status" className="space-y-3 p-4"><p className="sr-only">Memuat daftar {judul.toLowerCase()}…</p>{Array.from({length:6},(_,i)=><div key={i} className="h-16 rounded-lg bg-canvas"/>)}</div> : !rows.length ? <div className="px-5 py-12 text-center"><SearchX size={22} className="mx-auto text-muted" aria-hidden="true"/><h3 className="mt-3 text-sm font-medium">{total ? 'Tidak ada baris pada halaman ini' : `Tidak ada ${satuan} yang cocok`}</h3><p className="mt-2 text-xs text-muted">{total ? 'Kembali ke halaman awal untuk melihat hasil.' : 'Ubah pencarian atau cakupan filter.'}</p>{page>1 && <button type="button" className={`${control} mt-4`} onClick={()=>onPage(1)}>Ke halaman awal</button>}</div> : <>
      <div className="relative hidden overflow-x-auto lg:block"><table className="w-full text-left text-xs"><thead className="border-b border-hairline bg-canvas/70 text-[10px] text-muted"><tr>
        {kolom.map(col=><th key={col.key} scope="col" className="px-4 py-3 font-medium" aria-sort={col.sortKey ? ariaSort(col.sortKey) : undefined}>{col.sortKey ? sort(col.sortKey,col.label) : col.label}</th>)}
      </tr></thead><tbody>{rows.map(row=><tr key={row.id} onClick={event=>activateAuditRow(event,window.getSelection())} className={`cursor-pointer border-b border-hairline-soft transition-colors hover:bg-canvas focus-within:bg-canvas ${row.id===selectedId ? 'bg-primary/5' : ''}`}>
        {kolom.map((col,index)=><td key={col.key} className="px-4 py-4">{index===0 ? <button type="button" data-audit-open aria-label={`Buka ${satuan} ${row.id}`} onClick={event=>onOpen(row.id,event)} className="flex w-full items-start gap-3 rounded bg-none text-left focus-visible:ring-2 focus-visible:ring-primary/40"><div className="min-w-0 flex-1">{col.render(row)}</div><ArrowUpRight size={14} aria-hidden="true" className="mt-0.5 shrink-0 text-muted"/></button> : col.render(row)}</td>)}
      </tr>)}</tbody></table></div>
      <div className="divide-y divide-hairline-soft lg:hidden">{rows.map(row=><button type="button" aria-label={`Buka ${satuan} ${row.id}`} key={row.id} onClick={event=>onOpen(row.id,event)} className={`block w-full bg-none px-4 py-4 text-left focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 ${row.id===selectedId ? 'bg-primary/5' : ''}`}>{kartu(row)}</button>)}</div>
    </>}
    {data && total>0 && <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline-soft px-4 py-3 text-[11px] text-muted"><span>{rows.length ? `${(page-1)*20+1}–${Math.min(page*20,total)} dari ${total.toLocaleString('id-ID')}` : `0 baris · ${total.toLocaleString('id-ID')} hasil`}</span><div className="flex items-center gap-2"><button type="button" className={control} disabled={loading || page<=1} onClick={()=>onPage(page-1)}>Sebelumnya</button><span className="font-mono tabular-nums">{page} / {pages}</span><button type="button" className={control} disabled={loading || page>=pages} onClick={()=>onPage(page+1)}>Berikutnya</button></div></footer>}
  </section>;
}
export default memo(LogTurunanList);
