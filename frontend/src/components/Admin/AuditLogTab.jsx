import {useCallback} from 'react';
import {auditControl as control} from '../../utils/auditLog';
import AuditFilters from './audit/AuditFilters';
import AuditList from './audit/AuditList';
import AuditDetailPanel from './audit/AuditDetailPanel';
import useAuditLogs from './audit/useAuditLogs';
import useAuditScope from './audit/useAuditScope';
import useRestoreFocus from './audit/useRestoreFocus';

export default function AuditLogTab() {
  const {scope,change,reset,sort,page}=useAuditScope();
  const {data,loading,error,options,optionsError,refresh}=useAuditLogs(scope);
  const {fallback,remember}=useRestoreFocus(scope.log_id);
  const close=()=>change({log_id:''});
  const open=useCallback((id,event)=>{remember(event);change({log_id:String(id)});},[change,remember]);
  const cached=data?.data.find(row=>String(row.id)===scope.log_id);
  return <div className="space-y-4">
    <p ref={fallback} tabIndex={-1} className="text-xs leading-relaxed text-muted focus-visible:ring-2 focus-visible:ring-primary/40">Temukan aktivitas, periksa hasil, lalu telusuri SQL dan jejak prosesnya.</p>
    <AuditFilters scope={scope} options={options} optionsError={optionsError} loading={loading} onChange={change} onSearch={q=>change({q})} onRefresh={refresh} onReset={reset}/>
    {error && <div role="alert" className="rounded-lg border border-danger-200 bg-danger-50 px-4 py-3 text-xs text-danger-700"><p>{error}</p>{data && <p className="mt-1">Daftar di bawah adalah hasil pemuatan sebelumnya, belum berhasil diperbarui.</p>}<button type="button" className={`${control} mt-2`} onClick={refresh}>Coba lagi</button></div>}
    {!data && error ? null : <AuditList data={data} loading={loading} scope={scope} onOpen={open} onSort={sort} onPage={page}/>}
    <AuditDetailPanel id={scope.log_id} cached={cached} rows={data?.data || []} onClose={close} onNavigate={id=>change({log_id:String(id)})}/>
  </div>;
}
