import {useCallback} from 'react';
import AuditFilters from './audit/AuditFilters';
import AuditList from './audit/AuditList';
import AuditDetailPanel from './audit/AuditDetailPanel';
import useAuditLogs from './audit/useAuditLogs';
import useAuditScope from './audit/useAuditScope';
import useRestoreFocus from './audit/useRestoreFocus';
import GalatDaftar from './audit/GalatDaftar';

export default function AuditLogTab() {
  const {scope,change,sort,page}=useAuditScope();
  const {data,loading,error,options,optionsError,refresh}=useAuditLogs(scope);
  const {fallback,remember}=useRestoreFocus(scope.log_id);
  const close=()=>change({log_id:''});
  const open=useCallback((id,event)=>{remember(event);change({log_id:String(id)});},[change,remember]);
  const cached=data?.data.find(row=>String(row.id)===scope.log_id);
  return <div className="space-y-4">
    <p ref={fallback} tabIndex={-1} className="text-xs leading-relaxed text-muted focus-visible:ring-2 focus-visible:ring-primary/40">Temukan aktivitas, periksa hasil, lalu telusuri SQL dan jejak prosesnya.</p>
    <AuditFilters scope={scope} options={options} optionsError={optionsError} loading={loading} onChange={change} onSearch={q=>change({q})} onRefresh={refresh}/>
    {error && <GalatDaftar error={error} data={data} onRetry={refresh}/>}
    {!data && error ? null : <AuditList data={data} loading={loading} scope={scope} onOpen={open} onSort={sort} onPage={page}/>}
    <AuditDetailPanel id={scope.log_id} cached={cached} rows={data?.data || []} onClose={close} onNavigate={id=>change({log_id:String(id)})}/>
  </div>;
}
