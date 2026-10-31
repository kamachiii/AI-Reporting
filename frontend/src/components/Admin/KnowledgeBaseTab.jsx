import { useCallback, useEffect, useRef, useState } from 'react';
import { BookOpen, Globe, Database, Inbox, ArrowUp } from 'lucide-react';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import TenantKbEditor from './kb/TenantKbEditor';
import TenantKbSourcePicker from './kb/TenantKbSourcePicker';
import './kb/tenantKb.css';
import GlobalKbManager from './kb/GlobalKbManager';
import MemoryTable from './audit/MemoryTable';
import PromosiTable from './kb/PromosiTable';

/**
 * Halaman "Pengetahuan" — satu atap governance (tanpa kata memory/KB
 * di sudut user): aturan & contoh, jawaban tersimpan, antrean promosi.
 */
const SUB_TABS = [
  { id: 'tenant', label: 'KB per Tenant', icon: BookOpen },
  { id: 'global', label: 'KB Global', icon: Globe },
  { id: 'memori', label: 'Jawaban Tersimpan', icon: Database },
  { id: 'antrean', label: 'Antrean Promosi', icon: Inbox },
];

export default function KnowledgeBaseTab({ onNavigationStateChange }) {
  const [subTab, setSubTab] = useState('tenant'); // tenant|global|memori|antrean
  const [tenants, setTenants] = useState([]);
  const [cabang, setCabang] = useState('');
  const [memuat, setMemuat] = useState(true);
  const [tampilAtas, setTampilAtas] = useState(false);
  const [editorBusy,setEditorBusy]=useState(false);
  const editorState=useRef({dirty:false,busy:false,editing:false});
  const clearEditorState=useCallback(()=>{
    const clean={dirty:false,busy:false,editing:false};
    editorState.current=clean;
    setEditorBusy(false);
    onNavigationStateChange?.(clean);
  },[onNavigationStateChange]);
  const stateChanged=useCallback(state=>{
    editorState.current=state;
    setEditorBusy(state.busy);
    onNavigationStateChange?.(state);
  },[onNavigationStateChange]);
  const allowLeave=()=>!editorState.current.busy && (!(editorState.current.dirty || editorState.current.editing) || window.confirm('Ada perubahan KB yang belum disimpan. Tinggalkan rancangan ini?'));
  useEffect(()=>()=>clearEditorState(),[clearEditorState]);
  const selectedTenant=tenants.find(t=>t.branch_code===cabang);

  useEffect(() => {
    let batal = false;
    api.getTenants()
      .then((data) => {
        if (batal) return;
        const list = Array.isArray(data) ? data : (data?.tenants || []);
        setTenants(list);
        if (list.length > 0) setCabang(list[0].branch_code);
      })
      .catch(() => {
        if (!batal) notify.error('Gagal memuat daftar tenant');
      })
      .finally(() => {
        if (!batal) setMemuat(false);
      });
    return () => {
      batal = true;
    };
  }, []);

  useEffect(() => {
    const saatGulir = () => setTampilAtas(window.scrollY > 600);
    window.addEventListener('scroll', saatGulir, { passive: true });
    return () => window.removeEventListener('scroll', saatGulir);
  }, []);

  const keAtas = () => window.scrollTo({ top: 0, behavior: 'smooth' });

  return (
    <div className="space-y-4">
      <div className="kb-topbar">
        <div className="kb-topbar-tabs">
          {SUB_TABS.map((t) => {
            const Icon = t.icon;
            const aktif = subTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => {if(subTab!=='tenant' || allowLeave()){clearEditorState();setSubTab(t.id);}}}
                disabled={editorBusy}
                aria-current={aktif ? 'page' : undefined}
                className="kb-topbar-tab"
              >
                <Icon size={14} aria-hidden="true" />
                {t.label}
              </button>
            );
          })}
        </div>
        {subTab==='tenant' && <TenantKbSourcePicker tenants={tenants} value={cabang} disabled={memuat || editorBusy} onChange={code=>{if(!allowLeave())return false;clearEditorState();setCabang(code);return true;}} />}
      </div>

      {subTab === 'tenant' && (
        <section className="space-y-3">
          {memuat ? (
            <div className="bg-white border border-hairline rounded-xl p-6 text-sm text-muted animate-pulse">
              Memuat daftar tenant…
            </div>
          ) : cabang ? (
            <TenantKbEditor key={cabang} branchCode={cabang} engine={selectedTenant?.db_engine || 'postgresql'} onStateChange={stateChanged} />
          ) : (
            <div className="bg-white border border-hairline rounded-xl p-6 text-sm text-muted flex items-center gap-2">
              <BookOpen size={15} />
              Belum ada tenant terhubung. Hubungkan cabang dahulu di menu Database &amp; Tenant.
            </div>
          )}
        </section>
      )}

      {subTab === 'global' && (
        <section className="space-y-3">
          <h3 className="font-serif text-lg text-ink">KB Global</h3>
          <GlobalKbManager />
        </section>
      )}

      {subTab === 'memori' && (
        <section className="space-y-3">
          <h3 className="font-serif text-lg text-ink">Jawaban Tersimpan</h3>
          <MemoryTable />
        </section>
      )}

      {subTab === 'antrean' && (
        <section className="space-y-3">
          <h3 className="font-serif text-lg text-ink">Antrean Promosi</h3>
          <PromosiTable />
        </section>
      )}

      {tampilAtas && (
        <button
          type="button"
          onClick={keAtas}
          title="Kembali ke atas"
          aria-label="Kembali ke atas"
          className="fixed bottom-6 right-6 z-40 w-10 h-10 rounded-full bg-primary text-on-primary shadow-lg hover:bg-primary-active transition-all flex items-center justify-center cursor-pointer"
        >
          <ArrowUp size={17} />
        </button>
      )}
    </div>
  );
}
