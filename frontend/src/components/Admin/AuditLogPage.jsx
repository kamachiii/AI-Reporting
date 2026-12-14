import {Link,useSearchParams} from 'react-router-dom';
import {JENIS_LOG,jenisLog,auditLogUrl,auditCarryParams} from '../../utils/auditLog';
import {kelasTab} from '../../utils/adminUi';
import AuditLogTab from './AuditLogTab';
import LlmLogTab from './audit/LlmLogTab';

const PETUNJUK={sql:'Daftar query SQL menyusul.',admin:'Daftar tindakan admin menyusul.'};

// Cangkang halaman Log: subnavigasi per jenis, lalu tampilan jenis yang dipilih.
// `jenis` adalah sisa path setelah /admin/audit-log; tak dikenal berarti Aktivitas.
export default function AuditLogPage({jenis}) {
  const [params]=useSearchParams();
  const aktif=jenisLog(jenis);
  const carried=auditCarryParams(params);
  return <div className="space-y-4">
    <nav aria-label="Jenis log" className="flex flex-wrap items-center gap-1 border-b border-hairline">
      {JENIS_LOG.map(([key,label])=><Link key={key} to={auditLogUrl(key,carried)} aria-current={aktif===key ? 'page' : undefined} className={kelasTab(aktif===key)}>{label}</Link>)}
    </nav>
    {aktif==='aktivitas' ? <AuditLogTab/> : aktif==='llm' ? <LlmLogTab/> : <p className="text-xs text-muted">{PETUNJUK[aktif]}</p>}
  </div>;
}
