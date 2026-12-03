import {CheckCircle2,AlertCircle,Clock,ShieldAlert,CircleDashed} from 'lucide-react';
import {auditStatus,auditStates} from '../../../utils/auditLog';

const styles={success:'border-accent-teal/20 bg-accent-teal/5 text-accent-teal',partial:'border-caution-600/20 bg-caution-50 text-caution-800',error:'border-danger-700/15 bg-danger-50 text-danger-700',rejected:'border-primary/20 bg-primary/5 text-primary-active',other:'border-hairline bg-canvas text-muted'};
const icons={success:CheckCircle2,partial:Clock,error:AlertCircle,rejected:ShieldAlert,other:CircleDashed};
export default function AuditStatus({log}) {
  const status=auditStatus(log),Icon=icons[status];
  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border px-2 py-1 text-[10px] font-medium ${styles[status]}`}><Icon size={12} aria-hidden="true"/>{auditStates.find(([key])=>key===status)[1]}</span>;
}
