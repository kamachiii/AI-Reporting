import {useCallback,useLayoutEffect,useMemo,useRef} from 'react';
import {useSearchParams} from 'react-router-dom';
import {auditScope,auditParams,auditChange,auditControl as control} from '../../utils/auditLog';
import AuditFilters from './audit/AuditFilters';
import AuditList from './audit/AuditList';
import AuditDetailPanel from './audit/AuditDetailPanel';
import useAuditLogs from './audit/useAuditLogs';

export default function AuditLogTab() {
  const [params,setParams]=useSearchParams();
  const query=params.toString();
  const scope=useMemo(()=>auditScope(new URLSearchParams(query)),[query]);
  const pendingScope=useRef(scope);
  useLayoutEffect(()=>{pendingScope.current=scope;},[scope]);
  const {data,loading,error,options,optionsError,refresh}=useAuditLogs(scope);
  const opener=useRef(null),fallback=useRef(null),previousDetail=useRef(scope.log_id);
  useLayoutEffect(()=>{
    // Router transitions may commit after requestAnimationFrame. Restore only
    // after the dialog was removed, so its native focus scope cannot undo it.
    if(previousDetail.current && !scope.log_id)(opener.current?.isConnected ? opener.current : fallback.current)?.focus({preventScroll:true});
    previousDetail.current=scope.log_id;
  },[scope.log_id]);
  const change=useCallback(update=>{
    const base=pendingScope.current;
    const value=auditChange(base,typeof update==='function' ? update(base) : update),next=auditParams(value);
    if(next.toString()!==auditParams(base).toString()){
      // Preserve a second filter change while the first router transition is
      // pending, rather than reconstructing it from the previous render.
      pendingScope.current=value;setParams(next);
    }
  },[setParams]);
  const close=()=>change({log_id:''});
  const open=useCallback((id,event)=>{opener.current=event.currentTarget;change({log_id:String(id)});},[change]);
  const sort=useCallback((key,direction)=>change(base=>({sort_by:key,sort_dir:direction || (base.sort_by===key && base.sort_dir==='asc' ? 'desc' : 'asc')})),[change]);
  const page=useCallback(value=>change({page:value}),[change]);
  const cached=data?.data.find(row=>String(row.id)===scope.log_id);
  const reset=()=>{const value=auditScope(new URLSearchParams());pendingScope.current=value;setParams(auditParams(value));};
  return <div className="space-y-4">
    <p ref={fallback} tabIndex={-1} className="text-xs leading-relaxed text-muted focus-visible:ring-2 focus-visible:ring-primary/40">Temukan aktivitas, periksa hasil, lalu telusuri SQL dan jejak prosesnya.</p>
    <AuditFilters scope={scope} options={options} optionsError={optionsError} loading={loading} onChange={change} onSearch={q=>change({q})} onRefresh={refresh} onReset={reset}/>
    {error && <div role="alert" className="rounded-lg border border-danger-200 bg-danger-50 px-4 py-3 text-xs text-danger-700"><p>{error}</p>{data && <p className="mt-1">Daftar di bawah adalah hasil pemuatan sebelumnya, belum berhasil diperbarui.</p>}<button type="button" className={`${control} mt-2`} onClick={refresh}>Coba lagi</button></div>}
    {!data && error ? null : <AuditList data={data} loading={loading} scope={scope} onOpen={open} onSort={sort} onPage={page}/>}
    <AuditDetailPanel id={scope.log_id} cached={cached} rows={data?.data || []} onClose={close} onNavigate={id=>change({log_id:String(id)})}/>
  </div>;
}
