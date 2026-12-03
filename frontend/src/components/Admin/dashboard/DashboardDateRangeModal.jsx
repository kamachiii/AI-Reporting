import { useEffect,useId,useRef,useState } from 'react';
import WorkspaceModal from '../../User/WorkspaceModal';
import { dashboardRangeError,initialDashboardRange } from '../../../utils/adminDashboard';

const control='rounded-lg border border-hairline bg-surface px-3 py-2 text-xs focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40';

export default function DashboardDateRangeModal({scope,onClose,onApply}) {
  const [range,setRange]=useState(()=>initialDashboardRange(scope));
  const firstInput=useRef(null),formId=useId(),errorId=useId();
  useEffect(()=>{firstInput.current?.focus();},[]);
  const error=dashboardRangeError(range.date_from,range.date_to);
  return <WorkspaceModal open onClose={onClose} title="Rentang waktu" subtitle="Pilih tanggal mulai dan akhir laporan. Tanggal akhir ikut dihitung dalam WIB." compact narrow
    footer={<div className="flex items-center justify-end gap-2"><button type="button" className={control} onClick={onClose}>Batal</button><button type="submit" form={formId} disabled={!!error} className={`${control} border-primary/30 bg-primary/5 font-medium text-primary-active`}>Terapkan rentang</button></div>}>
    <form id={formId} className="space-y-4" onSubmit={event=>{event.preventDefault();if(!error)onApply(range);}}>
      <div className="grid gap-4 sm:grid-cols-2">{[['date_from','Tanggal mulai dashboard','Tanggal mulai'],['date_to','Tanggal akhir dashboard','Tanggal akhir']].map(([field,label,text])=><label key={field} className="min-w-0 space-y-2 text-xs text-muted"><span className="block">{text}</span><input ref={field==='date_from' ? firstInput : undefined} aria-label={label} aria-describedby={error ? errorId : undefined} type="date" required value={range[field]} min="0001-01-01" max="9998-12-31" onInput={event=>{const value=event.currentTarget.value;setRange(previous=>({...previous,[field]:value}));}} className={`${control} min-w-0 w-full py-3 text-sm font-mono tabular-nums`} /></label>)}</div>
      {error && <p id={errorId} role="alert" className="text-xs text-danger-700">{error}</p>}
      <p className="rounded-lg border border-hairline bg-surface px-3 py-3 text-xs leading-relaxed text-muted">Perusahaan dan cabang tetap mengikuti pilihan aktif. Data baru dimuat setelah rentang diterapkan.</p>
    </form>
  </WorkspaceModal>;
}
