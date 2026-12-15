import {useCallback,useMemo,useState} from 'react';
import {Link} from 'react-router-dom';
import {api} from '../../../services/api';
import {auditControl as control,auditPeriodeBawaan,auditDate,auditListKey,auditTautanLlm,auditTautanLog,sqlFacets,sqlJudul,sqlPratinjau,sqlRowView} from '../../../utils/auditLog';
import AuditFilters from './AuditFilters';
import LogTurunanList from './LogTurunanList';
import SqlDetailPanel from './SqlDetailPanel';
import SqlHasil,{Kosong} from './SqlHasil';
import useLogTurunan from './useLogTurunan';
import useAuditScope from './useAuditScope';
import useRestoreFocus from './useRestoreFocus';

// Backend hanya mengurutkan Query SQL menurut waktu; tidak ada durasi per percobaan.
const URUTAN=[['created_at:desc','Terbaru'],['created_at:asc','Terlama']];
const Tanda=({view})=>!view.tanda.length ? null : <span className="mt-1.5 flex flex-wrap gap-1">{view.tanda.map(item=><span key={item} className="rounded-md border border-hairline bg-canvas px-1.5 py-0.5 text-[10px] text-muted">{item}</span>)}</span>;
// Daftar hanya menampilkan pratinjau satu baris; teks utuh (dan tombol salin) ada di detail.
const Pratinjau=({row})=>{const teks=sqlPratinjau(row.sql);return teks ? <span className="block max-w-[26rem] truncate font-mono text-[11px]">{teks}</span> : <Kosong teks="SQL belum tercatat"/>;};
const Gerbang=({row,view})=>view.gerbang || (row.hasil==='lolos' || row.tunggal===true ? <Kosong teks="Tidak ada gerbang"/> : <Kosong/>);

// Kolom pertama berisi pembuka baris; render menerima baris API apa adanya.
const KOLOM=[
  {key:'waktu',label:'Waktu WIB',sortKey:'created_at',render:row=><><p className="font-mono text-[11px] tabular-nums"><time dateTime={row.created_at}>{auditDate(row.created_at)}</time></p><p className="mt-1.5 font-mono text-[10px] text-muted">{sqlJudul(row)}</p></>},
  {key:'pengguna',label:'Pengguna / cabang',render:row=><><p className="break-words font-medium">{row.user_name || <Kosong/>}</p><p className="mt-1 font-mono text-[10px] text-muted">{row.branch_code || <Kosong/>}</p></>},
  {key:'sql',label:'SQL',render:row=><><Pratinjau row={row}/><Tanda view={sqlRowView(row)}/></>},
  {key:'hasil',label:'Hasil',render:row=><SqlHasil row={row}/>},
  {key:'gerbang',label:'Gerbang',render:row=><span className="break-words"><Gerbang row={row} view={sqlRowView(row)}/></span>},
];
const kartu=row=>{
  const view=sqlRowView(row);
  return <><div className="flex items-center justify-between gap-2"><SqlHasil row={row}/><span className="font-mono text-[10px] text-muted">{sqlJudul(row)}</span></div><div className="mt-3"><Pratinjau row={row}/></div><Tanda view={view}/><p className="mt-2 break-words text-[11px] text-muted">{view.gerbang ? `Gerbang: ${view.gerbang} · ` : ''}{row.user_name || 'Pengguna belum tercatat'} · {row.branch_code || 'Cabang belum tercatat'}</p><time className="mt-2 block font-mono text-[10px] text-muted tabular-nums" dateTime={row.created_at}>{auditDate(row.created_at)}</time></>;
};

export default function SqlLogTab() {
  const {scope,change,reset,sort,page}=useAuditScope('sql');
  const {data,loading,error,options,optionsError,refresh}=useLogTurunan(api.getAuditLogsSql,scope);
  const facets=useMemo(()=>sqlFacets(),[]);
  // Baris terpilih hanya hidup selama cakupan daftarnya sama; id baris ("log:indeks") bukan id log, jadi tidak masuk URL.
  const listKey=auditListKey(scope),[pilih,setPilih]=useState({key:'',id:''});
  const selectedId=pilih.key===listKey ? pilih.id : '';
  const row=data?.data.find(item=>item.id===selectedId) || null;
  const {fallback,remember}=useRestoreFocus(selectedId);
  const open=useCallback((id,event)=>{remember(event);setPilih({key:listKey,id});},[listKey,remember]);
  const close=()=>setPilih({key:listKey,id:''});
  const induk=auditTautanLog(scope.induk),indukLlm=auditTautanLlm(scope.induk);
  return <div className="space-y-4">
    <p ref={fallback} tabIndex={-1} className="text-xs leading-relaxed text-muted focus-visible:ring-2 focus-visible:ring-primary/40">Setiap baris adalah satu percobaan query SQL yang dicatat agen, termasuk yang ditolak gerbang atau gagal dieksekusi. Daftar ini tidak menjalankan query; SQL utuh ada di detail.</p>
    <AuditFilters scope={scope} periodeBawaan={auditPeriodeBawaan('sql')} options={options} optionsError={optionsError} loading={loading} facets={facets} judulFilter="Filter query SQL" onChange={change} onSearch={q=>change({q})} onRefresh={refresh} onReset={reset}/>
    {scope.induk && <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/20 bg-primary/5 px-4 py-3 text-xs"><p>Menampilkan query SQL untuk log #{scope.induk}. Sumber dan filter kategori diabaikan.</p><div className="flex flex-wrap gap-2">{induk && <Link to={induk} className={control}>Buka log di Aktivitas</Link>}{indukLlm && <Link to={indukLlm} className={control}>Panggilan LLM log ini</Link>}<button type="button" className={control} onClick={()=>change({induk:''})}>Tampilkan semua query</button></div></div>}
    {error && <div role="alert" className="rounded-lg border border-danger-200 bg-danger-50 px-4 py-3 text-xs text-danger-700"><p>{error}</p>{data && <p className="mt-1">Daftar di bawah adalah hasil pemuatan sebelumnya, belum berhasil diperbarui.</p>}<button type="button" className={`${control} mt-2`} onClick={refresh}>Coba lagi</button></div>}
    {!data && error ? null : <LogTurunanList data={data} loading={loading} scope={scope} judul="Query SQL" satuan="query" kolom={KOLOM} kartu={kartu} urutan={URUTAN} selectedId={selectedId} onOpen={open} onSort={sort} onPage={page}/>}
    <SqlDetailPanel row={row} onClose={close}/>
  </div>;
}
