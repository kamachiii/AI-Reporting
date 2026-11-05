import { useCallback, useEffect, useRef, useState } from 'react';
import { useBlocker, useNavigate, useParams } from 'react-router-dom';
import { Users, Database, Bot, FileText, LogOut, Building2, BookOpen, LayoutDashboard, Gauge, CircleAlert } from 'lucide-react';

import CompanyBranchesTab from './CompanyBranchesTab';
import TenantsTab from './TenantsTab';
import KnowledgeBaseTab from './KnowledgeBaseTab';
import AIConfigTab from './AIConfigTab';
import UsersTab from './UsersTab';
import AuditLogTab from './AuditLogTab';
import AdminDashboard from './AdminDashboard';
import AIQuotasPage from './AIQuotasPage';
import ErrorCenterTab from './ErrorCenterTab';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import { shouldBlockKbNavigation } from '../../utils/adminNavigationGuard';

// Tab resmi + slug URL-nya (+ deskripsi singkat untuk header & title dokumen)
const TABS = [
  { id: 'dashboard', path: 'dashboard', label: 'Dashboard', desc: 'Aktivitas, pemakaian AI, biaya, dan kuota cabang', icon: LayoutDashboard },
  { id: 'company', path: 'perusahaan-cabang', label: 'Perusahaan & Cabang', desc: 'Kelola perusahaan dan cabang/dealer', icon: Building2 },
  { id: 'tenants', path: 'database-tenant', label: 'Database & Tenant', desc: 'Registry database & relasi cabang', icon: Database },
  { id: 'kb', path: 'basis-pengetahuan', label: 'Knowledge Base', desc: 'Glosarium & contoh SQL per cabang dan global', icon: BookOpen },
  { id: 'ai', path: 'ai-config', label: 'Penyedia & Model AI', desc: 'Koneksi provider & pemilihan model AI', icon: Bot },
  { id: 'ai-quotas', path: 'kuota-ai', label: 'Kuota & Langganan AI', desc: 'Pemakaian, batas kuota, dan masa langganan AI per cabang', icon: Gauge },
  { id: 'users', path: 'pengguna', label: 'Pengguna & Izin', desc: 'Akun, role, dan akses cabang', icon: Users },
  { id: 'audit', path: 'audit-log', label: 'Log Aktivitas', desc: 'Riwayat permintaan dan tindakan admin', icon: FileText },
  { id: 'errors', path: 'error-alert', label: 'Error & Alert', desc: 'Kegagalan aplikasi yang perlu ditinjau admin', icon: CircleAlert },
];

const NAV_GROUPS = [
  { label: 'Ringkasan', items: ['dashboard'] },
  { label: 'Data & konfigurasi', items: ['company', 'tenants', 'kb'] },
  { label: 'Pengelolaan AI', items: ['ai', 'ai-quotas'] },
  { label: 'Akses & audit', items: ['users', 'audit', 'errors'] },
];

export default function AdminLayout({ user, onLogout }) {
  const [openIncidentCount, setOpenIncidentCount] = useState(null);
  const navigate = useNavigate();
  const params = useParams();
  const kbEditorState = useRef({ dirty: false, busy: false, editing: false });
  const rememberKbEditorState = useCallback((state) => {
    kbEditorState.current = state;
  }, []);
  const shouldBlockNavigation = useCallback((transition) => shouldBlockKbNavigation({
    ...transition,
    editorState: kbEditorState.current,
  }), []);
  const blocker = useBlocker(shouldBlockNavigation);

  useEffect(() => {
    if (blocker.state !== 'blocked') return;
    const { dirty, busy, editing } = kbEditorState.current;
    if (busy) {
      blocker.reset();
      return;
    }
    if ((dirty || editing) && !window.confirm('Ada perubahan KB yang belum disimpan. Tinggalkan rancangan ini?')) {
      blocker.reset();
      return;
    }
    blocker.proceed();
  }, [blocker]);
  // URL: /admin/:tabSlug — fallback ke tab pertama
  const activeTabObj = TABS.find(t => t.path === params.tabSlug) || TABS[0];
  const activeTab = activeTabObj.id;

  // Judul dokumen mengikuti tab aktif (riwayat tab browser tetap informatif)
  useEffect(() => {
    document.title = `${activeTabObj.label} · DMS AI Platform`;
  }, [activeTabObj.label]);

  useEffect(() => {
    let disposed = false;
    let timer;
    let previousActivity = null;
    let controller;
    const poll = async () => {
      if (document.visibilityState === 'visible') {
        controller = new AbortController();
        try {
          const summary = await api.getErrorIncidentSummary(controller.signal);
          if (!disposed) {
            setOpenIncidentCount(Number.isFinite(summary?.open_count) ? summary.open_count : null);
            const latest = summary?.latest_activity;
            const marker = latest ? `${latest.id}:${latest.occurrence_count}:${latest.last_seen_at}` : '';
            if (previousActivity !== null && marker && marker !== previousActivity) {
              notify.info('Ada kegagalan baru tercatat. Periksa tab Error & Alert.');
            }
            previousActivity = marker;
          }
        } catch {
          // The tab itself exposes a readable retry state if the error API is unavailable.
        }
      }
      if (!disposed) timer = window.setTimeout(poll, 15000);
    };
    poll();
    return () => {
      disposed = true;
      window.clearTimeout(timer);
      controller?.abort();
    };
  }, []);

  const setActiveTab = useCallback((id) => {
    const tab = TABS.find(t => t.id === id);
    if (tab) navigate(`/admin/${tab.path}`);
  },[navigate]);

  // Slug tidak dikenal -> alihkan ke tab pertama (URL benar-benar berubah)
  useEffect(() => {
    if (!TABS.some(t => t.path === params.tabSlug)) {
      navigate('/admin/dashboard', { replace: true });
    }
  }, [params.tabSlug, navigate]);

  // Navigasi antar-tab dari mana saja (mis. tombol di dalam toast):
  // window.dispatchEvent(new CustomEvent('dms-navigate', { detail: 'tenants' }))
  useEffect(() => {
    const onNavigate = (e) => {
      if (TABS.some(t => t.id === e.detail)) setActiveTab(e.detail);
    };
    window.addEventListener('dms-navigate', onNavigate);
    return () => window.removeEventListener('dms-navigate', onNavigate);
  }, [setActiveTab]);


  const renderTabContent = () => {
    switch (activeTab) {
      case 'dashboard': return <AdminDashboard />;
      case 'company': return <CompanyBranchesTab />;
      case 'tenants': return <TenantsTab />;
      case 'kb': return <KnowledgeBaseTab onNavigationStateChange={rememberKbEditorState} />;
      case 'ai': return <AIConfigTab />;
      case 'ai-quotas': return <AIQuotasPage />;
      case 'users': return <UsersTab />;
      case 'audit': return <AuditLogTab />;
      case 'errors': return <ErrorCenterTab />;
      default: return <div>Tab tidak dikenal</div>;
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex">
      <aside className="w-64 bg-white border-r border-hairline hidden md:flex flex-col h-screen fixed top-0 left-0 z-10">
        <div className="p-6 border-b border-hairline">
          <h1 className="font-serif text-lg text-ink">DMS AI Platform</h1>
          <p className="text-xs text-muted">Panel Admin Sistem</p>
        </div>
        <nav aria-label="Navigasi admin" className="flex-1 space-y-3 overflow-y-auto p-4">
          {NAV_GROUPS.map(group => (
            <div key={group.label}>
              <p className="px-4 pb-1 pt-2 text-xs font-medium text-muted">{group.label}</p>
              <div className="space-y-1">
                {group.items.map(id => {
                  const tab = TABS.find(item => item.id === id);
                  const Icon = tab.icon;
                  return (
                    <button
                      key={tab.id}
                      aria-current={activeTab === tab.id ? 'page' : undefined}
                      onClick={() => setActiveTab(tab.id)}
                      className={`flex min-h-11 w-full items-center gap-3 rounded-md px-4 py-2.5 text-left text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${
                        activeTab === tab.id
                          ? 'bg-primary/10 text-primary'
                          : 'text-muted hover:bg-surface-soft hover:text-ink'
                      }`}
                    >
                      <Icon size={18} aria-hidden="true" />
                      <span className="min-w-0 flex-1">{tab.label}</span>
                      {tab.id === 'errors' && openIncidentCount > 0 && <span aria-label={`${openIncidentCount} insiden belum ditangani`} className="rounded-md bg-white px-2 py-0.5 text-xs tabular-nums text-error">{openIncidentCount > 99 ? '99+' : openIncidentCount}</span>}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
        <div className="p-4 border-t border-hairline">
          <button
            onClick={() => {
              if(window.dispatchEvent(new Event('dms-before-admin-navigation',{cancelable:true})))onLogout();
            }}
            className="flex items-center gap-3 rounded text-sm text-muted hover:text-ink transition-colors focus-visible:ring-2 focus-visible:ring-primary/40"
          >
            <LogOut size={18} />
            Keluar
          </button>
        </div>
      </aside>

      <main className="ml-0 md:ml-64 flex-1 min-w-0 p-4 md:p-8 min-h-screen">
        {/* Navigasi mobile: sidebar disembunyikan di layar kecil */}
        <label className="mb-4 flex items-center gap-3 text-xs text-muted md:hidden"><span>Halaman</span><select aria-label="Halaman admin" value={activeTab} onChange={event => setActiveTab(event.target.value)} className="min-h-11 min-w-0 flex-1 rounded-md border border-hairline bg-white px-3 py-2.5 text-ink focus-visible:ring-2 focus-visible:ring-primary/40">{NAV_GROUPS.map(group => <optgroup key={group.label} label={group.label}>{group.items.map(id => { const tab = TABS.find(item => item.id === id); return <option key={tab.id} value={tab.id}>{tab.label}</option>; })}</optgroup>)}</select></label>
        <div className="max-w-6xl mx-auto space-y-6">
          <header className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-serif text-2xl text-ink">{activeTabObj.label}</h2>
              <p className="text-muted text-sm">{activeTabObj.desc}</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="px-3 py-1 bg-primary/10 text-primary text-xs font-medium rounded-full">
                Administrator{user?.username ? ` · ${user.username}` : ''}
              </span>
              <button
                onClick={() => {
                  if(window.dispatchEvent(new Event('dms-before-admin-navigation',{cancelable:true})))onLogout();
                }}
                title="Keluar"
                aria-label="Keluar"
                className="md:hidden p-2 border border-hairline rounded-md text-muted hover:text-ink hover:bg-surface-soft transition-colors cursor-pointer"
              >
                <LogOut size={15} />
              </button>
            </div>
          </header>

          <div className={['dashboard','audit','kb','ai-quotas'].includes(activeTab) ? '' : 'bg-white rounded-xl border border-hairline shadow-sm p-6'}>
            {renderTabContent()}
          </div>
        </div>
      </main>
    </div>
  );
}
