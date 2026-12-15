import {useMemo} from 'react';
import {api} from '../../../services/api';
import {adminFacets,adminRowView,auditDate} from '../../../utils/auditLog';
import AuditFilters from './AuditFilters';
import AuditStatus from './AuditStatus';
import LogTurunanList from './LogTurunanList';
import AdminDetailPanel from './AdminDetailPanel';
import {Kosong} from './SqlHasil';
import useLogTurunan from './useLogTurunan';
import useAuditScope from './useAuditScope';
import useBarisTerpilih from './useBarisTerpilih';
import GalatDaftar from './GalatDaftar';

// Backend hanya mengurutkan Tindakan Admin menurut waktu.
const URUTAN=[['created_at:desc','Terbaru'],['created_at:asc','Terlama']];

// Kolom pertama berisi pembuka baris; render menerima baris API apa adanya.
const KOLOM=[
  {key:'waktu',label:'Waktu WIB',sortKey:'created_at',render:row=><><p className="font-mono text-[11px] tabular-nums"><time dateTime={row.created_at}>{auditDate(row.created_at)}</time></p><p className="mt-1.5 font-mono text-[10px] text-muted">Log #{row.id}</p></>},
  {key:'aktor',label:'Aktor',render:row=><span className="break-words font-medium">{adminRowView(row).aktor || <Kosong/>}</span>},
  {key:'aksi',label:'Aksi',render:row=>{const view=adminRowView(row);return <><p className="break-words font-medium">{view.aksi}</p>{view.aksiMentah && view.aksiMentah!==view.aksi && <p className="mt-1 break-words font-mono text-[10px] text-muted">{view.aksiMentah}</p>}</>;}},
  {key:'objek',label:'Objek',render:row=><span className="block max-w-[18rem] break-words font-mono text-[11px]">{adminRowView(row).objek || <Kosong teks="Tidak ada objek"/>}</span>},
  {key:'cabang',label:'Cabang',render:row=><span className="break-words font-mono text-[11px]">{adminRowView(row).cabang || <Kosong/>}</span>},
  {key:'hasil',label:'Hasil',render:row=><AuditStatus log={row}/>},
];
const kartu=row=>{
  const view=adminRowView(row);
  return <><div className="flex items-center justify-between gap-2"><AuditStatus log={row}/><span className="font-mono text-[10px] text-muted">Log #{row.id}</span></div><p className="mt-3 break-words text-[13px] font-medium">{view.aksi}</p>{view.objek && <p className="mt-1 break-words font-mono text-[11px]">{view.objek}</p>}<p className="mt-2 break-words text-[11px] text-muted">{view.aktor || 'Aktor belum tercatat'} · {view.cabang || 'Cabang belum tercatat'}</p><time className="mt-2 block font-mono text-[10px] text-muted tabular-nums" dateTime={row.created_at}>{auditDate(row.created_at)}</time></>;
};

export default function AdminLogTab() {
  const {scope,change,sort,page}=useAuditScope('admin');
  const {data,loading,error,options,optionsError,refresh}=useLogTurunan(api.getAuditLogsAdmin,scope);
  const facets=useMemo(()=>adminFacets(),[]);
  // Baris terpilih hanya hidup selama cakupan daftarnya sama; id baris dipegang di state, tidak di URL.
  const {selectedId,fallback,open,close}=useBarisTerpilih(scope);
  const row=data?.data.find(item=>item.id===selectedId) || null;
  return <div className="space-y-4">
    <p ref={fallback} tabIndex={-1} className="text-xs leading-relaxed text-muted focus-visible:ring-2 focus-visible:ring-primary/40">Setiap baris adalah satu tindakan admin yang dicatat (buat, ubah, hapus, uji). Filter Aksi hanya menawarkan aksi yang dikenal; aksi lama di luar daftar dicari lewat kotak pencarian.</p>
    <AuditFilters scope={scope} options={options} optionsError={optionsError} loading={loading} facets={facets} sumberTampil={false} judulFilter="Filter tindakan admin" onChange={change} onSearch={q=>change({q})} onRefresh={refresh}/>
    {error && <GalatDaftar error={error} data={data} onRetry={refresh}/>}
    {!data && error ? null : <LogTurunanList data={data} loading={loading} scope={scope} judul="Tindakan Admin" satuan="tindakan" kolom={KOLOM} kartu={kartu} urutan={URUTAN} selectedId={selectedId} onOpen={open} onSort={sort} onPage={page}/>}
    <AdminDetailPanel row={row} onClose={close}/>
  </div>;
}
