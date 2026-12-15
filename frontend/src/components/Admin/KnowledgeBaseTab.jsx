import { useCallback, useEffect, useRef, useState } from 'react';
import { BookOpen, Globe, ArrowUp, Building2 } from 'lucide-react';
import useKnowledgeBase from './useKnowledgeBase';
import TenantKbEditor from './kb/TenantKbEditor';
import TenantKbSourcePicker from './kb/TenantKbSourcePicker';
import './kb/tenantKb.css';
import GlobalKbManager from './kb/GlobalKbManager';
import GlosariumPerusahaan from './kb/GlosariumPerusahaan';
import useKonfirmasi from '../../hooks/useKonfirmasi';
import KerangkaKb from './kb/KerangkaKb';
import ResourceError from './common/ResourceError';

/**
 * Halaman "Pengetahuan" — KB per tenant & KB global.
 *
 * Tab "Jawaban Tersimpan" (SQL memory) dan "Antrean Promosi" dihapus bersama
 * mesin memori lama (migrasi 032): jawaban selalu dihasilkan model dari KB +
 * skema efektif, tidak ada arsip jawaban yang di-replay.
 */
const SUB_TABS = [
  { id: 'tenant', label: 'KB per Tenant', icon: BookOpen },
  { id: 'perusahaan', label: 'Glosarium Perusahaan', icon: Building2 },
  { id: 'global', label: 'KB Global', icon: Globe },
];

export default function KnowledgeBaseTab({ onNavigationStateChange }) {
  const { tanya, dialog } = useKonfirmasi();
  const { muatTenants } = useKnowledgeBase();
  const [subTab, setSubTab] = useState('tenant'); // tenant|global
  const [tenants, setTenants] = useState([]);
  const [cabang, setCabang] = useState('');
  const [memuat, setMemuat] = useState(true);
  // Galat muat dibedakan dari daftar kosong: tanpa ini kegagalan jaringan tampil sebagai "belum ada tenant".
  const [galat, setGalat] = useState(false);
  const [percobaan, setPercobaan] = useState(0);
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
  // Menunggu jawaban modal, bukan dialog bawaan browser. `busy` selalu menolak:
  // membuang rancangan saat penyimpanan berjalan bisa menghapus hasil simpan.
  const allowLeave=async()=>{
    if(editorState.current.busy)return false;
    if(!(editorState.current.dirty || editorState.current.editing))return true;
    return tanya({
      judul:'Rancangan KB belum disimpan',
      pesan:'Perubahan pada basis pengetahuan ini belum disimpan. Tinggalkan rancangan tersebut?',
      teksYa:'Tinggalkan rancangan',
    });
  };
  useEffect(()=>()=>clearEditorState(),[clearEditorState]);
  const selectedTenant=tenants.find(t=>t.branch_code===cabang);

  useEffect(() => {
    let batal = false;
    muatTenants()
      .then((data) => {
        if (batal) return;
        const list = Array.isArray(data) ? data : (data?.tenants || []);
        setGalat(false);
        setTenants(list);
        if (list.length > 0) setCabang(sekarang => (list.some(t => t.branch_code === sekarang) ? sekarang : list[0].branch_code));
      })
      .catch(() => {
        if (!batal) setGalat(true);
      })
      .finally(() => {
        if (!batal) setMemuat(false);
      });
    return () => {
      batal = true;
    };
  }, [percobaan, muatTenants]);

  const muatUlang = () => {
    setMemuat(true);
    setPercobaan(n => n + 1);
  };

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
                onClick={async () => {
                  if (subTab === 'tenant' && !(await allowLeave())) return;
                  clearEditorState();
                  setSubTab(t.id);
                }}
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
        {subTab==='tenant' && <TenantKbSourcePicker tenants={tenants} value={cabang} disabled={memuat || editorBusy} onChange={async code=>{if(!(await allowLeave()))return false;clearEditorState();setCabang(code);return true;}} />}
      </div>

      {subTab === 'tenant' && (
        <section className="space-y-3">
          {memuat ? (
            <KerangkaKb label="Memuat daftar cabang…" />
          ) : galat ? (
            <ResourceError title="Daftar cabang belum berhasil dimuat" onRetry={muatUlang} busy={memuat} />
          ) : cabang ? (
            <TenantKbEditor key={cabang} branchCode={cabang} engine={selectedTenant?.db_engine || 'postgresql'} onStateChange={stateChanged} />
          ) : (
            <div className="bg-surface border border-hairline rounded-xl p-6 text-sm text-muted flex items-center gap-2">
              <BookOpen size={15} />
              Belum ada tenant terhubung. Hubungkan cabang dahulu di menu Database &amp; Tenant.
            </div>
          )}
        </section>
      )}

      {subTab === 'perusahaan' && (
        <GlosariumPerusahaan onStateChange={stateChanged} />
      )}

      {subTab === 'global' && (
        <section className="space-y-3">
          <h3 className="font-serif text-lg text-ink">KB Global</h3>
          <GlobalKbManager />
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
      {dialog}
    </div>
  );
}
