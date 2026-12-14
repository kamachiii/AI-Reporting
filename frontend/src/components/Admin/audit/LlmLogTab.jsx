import {useCallback,useLayoutEffect,useMemo,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {api} from '../../../services/api';
import {auditControl as control,auditDate,auditListKey,auditTautanLog,llmFacets,llmRowView,llmTokenBaris} from '../../../utils/auditLog';
import AuditFilters from './AuditFilters';
import LogTurunanList from './LogTurunanList';
import LlmDetailPanel from './LlmDetailPanel';
import useLogTurunan from './useLogTurunan';
import useAuditScope from './useAuditScope';

const URUTAN=[['created_at:desc','Terbaru'],['created_at:asc','Terlama'],['durasi:desc','Durasi terlama'],['durasi:asc','Durasi tercepat']];
const HASIL_STYLE={response:'border-accent-teal/20 bg-accent-teal/5 text-accent-teal',empty:'border-caution-600/20 bg-caution-50 text-caution-800',error:'border-danger-700/15 bg-danger-50 text-danger-700'};
const Kosong=()=><span className="font-normal text-muted" title="Belum tercatat"><span aria-hidden="true">—</span><span className="sr-only">Belum tercatat</span></span>;
const Hasil=({row,view})=>view.hasil ? <span className={`inline-flex items-center whitespace-nowrap rounded-md border px-2 py-1 text-[10px] font-medium ${HASIL_STYLE[row.hasil] || 'border-hairline bg-canvas text-muted'}`}>{view.hasil}</span> : <Kosong/>;
const Token=({view})=>{
  const baris=llmTokenBaris(view.token);
  return baris.length ? <dl className="space-y-0.5 font-mono text-[10px] tabular-nums">{baris.map(([label,nilai])=><div key={label} className="flex gap-1.5"><dt className="w-10 text-muted">{label}</dt><dd className={nilai==='Belum tercatat' ? 'font-sans text-muted' : ''}>{nilai}</dd></div>)}</dl> : <span className="text-[11px] text-muted">Belum tercatat</span>;
};
const pengguna=row=>row.user_name || <Kosong/>;

// Kolom pertama berisi pembuka baris; render menerima baris API apa adanya.
const KOLOM=[
  {key:'waktu',label:'Waktu WIB',sortKey:'created_at',render:row=><><p className="font-mono text-[11px] tabular-nums"><time dateTime={row.created_at}>{auditDate(row.created_at)}</time></p><p className="mt-1.5 font-mono text-[10px] text-muted">{llmRowView(row).judul}</p></>},
  {key:'pengguna',label:'Pengguna / cabang',render:row=><><p className="break-words font-medium">{pengguna(row)}</p><p className="mt-1 font-mono text-[10px] text-muted">{row.branch_code || <Kosong/>}</p></>},
  {key:'model',label:'Model',render:row=><span className="break-words font-mono text-[11px]">{row.provider_model || <Kosong/>}</span>},
  {key:'fase',label:'Fase',render:row=>llmRowView(row).fase || <Kosong/>},
  {key:'hasil',label:'Hasil',render:row=><Hasil row={row} view={llmRowView(row)}/>},
  {key:'durasi',label:'Durasi',sortKey:'durasi',render:row=><span className="whitespace-nowrap font-mono text-[11px] tabular-nums">{llmRowView(row).durasi || <Kosong/>}</span>},
  {key:'token',label:'Token',render:row=><Token view={llmRowView(row)}/>},
];
const kartu=row=>{
  const view=llmRowView(row);
  return <><div className="flex items-center justify-between gap-2"><Hasil row={row} view={view}/><span className="font-mono text-[10px] text-muted">{view.judul}</span></div><p className="mt-3 break-words font-mono text-[11px]">{row.provider_model || 'Model belum tercatat'} · {view.fase || 'Fase belum tercatat'}</p><p className="mt-2 break-words text-[11px] text-muted">{row.user_name || 'Pengguna belum tercatat'} · {row.branch_code || 'Cabang belum tercatat'}</p><div className="mt-2 flex flex-wrap justify-between gap-2 font-mono text-[10px] text-muted tabular-nums"><time dateTime={row.created_at}>{auditDate(row.created_at)}</time><span>{view.durasi || 'Durasi belum tercatat'}</span></div></>;
};

export default function LlmLogTab() {
  const {scope,change,reset,sort,page}=useAuditScope();
  const {data,loading,error,options,optionsError,refresh}=useLogTurunan(api.getAuditLogsLlm,scope);
  const facets=useMemo(()=>llmFacets(options),[options]);
  // Baris terpilih hanya hidup selama cakupan daftarnya sama; id baris ("log:indeks") bukan id log, jadi tidak masuk URL.
  const listKey=auditListKey(scope),[pilih,setPilih]=useState({key:'',id:''});
  const selectedId=pilih.key===listKey ? pilih.id : '';
  const row=data?.data.find(item=>item.id===selectedId) || null;
  const opener=useRef(null),fallback=useRef(null),sebelumnya=useRef(selectedId);
  useLayoutEffect(()=>{
    // Pulihkan fokus hanya setelah dialog dilepas, agar fokus asli dialog tidak membatalkannya.
    if(sebelumnya.current && !selectedId)(opener.current?.isConnected ? opener.current : fallback.current)?.focus({preventScroll:true});
    sebelumnya.current=selectedId;
  },[selectedId]);
  const open=useCallback((id,event)=>{opener.current=event.currentTarget;setPilih({key:listKey,id});},[listKey]);
  const close=()=>setPilih({key:listKey,id:''});
  const induk=auditTautanLog(scope.induk);
  return <div className="space-y-4">
    <p ref={fallback} tabIndex={-1} className="text-xs leading-relaxed text-muted focus-visible:ring-2 focus-visible:ring-primary/40">Setiap baris adalah satu panggilan ke model AI. Isi prompt dan jawaban tidak disimpan; hanya fase, hasil, durasi, dan token.</p>
    <AuditFilters scope={scope} options={options} optionsError={optionsError} loading={loading} facets={facets} judulFilter="Filter panggilan LLM" onChange={change} onSearch={q=>change({q})} onRefresh={refresh} onReset={reset}/>
    {scope.induk && <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/20 bg-primary/5 px-4 py-3 text-xs"><p>Menampilkan panggilan untuk log #{scope.induk}. Sumber dan filter kategori diabaikan.</p><div className="flex flex-wrap gap-2">{induk && <Link to={induk} className={control}>Buka log di Aktivitas</Link>}<button type="button" className={control} onClick={()=>change({induk:''})}>Tampilkan semua panggilan</button></div></div>}
    {error && <div role="alert" className="rounded-lg border border-danger-200 bg-danger-50 px-4 py-3 text-xs text-danger-700"><p>{error}</p>{data && <p className="mt-1">Daftar di bawah adalah hasil pemuatan sebelumnya, belum berhasil diperbarui.</p>}<button type="button" className={`${control} mt-2`} onClick={refresh}>Coba lagi</button></div>}
    {!data && error ? null : <LogTurunanList data={data} loading={loading} scope={scope} judul="Panggilan LLM" satuan="panggilan" kolom={KOLOM} kartu={kartu} urutan={URUTAN} selectedId={selectedId} onOpen={open} onSort={sort} onPage={page}/>}
    <LlmDetailPanel row={row} onClose={close}/>
  </div>;
}
