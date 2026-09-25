import { useCallback, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Users, Database, Bot, FileText, LogOut, Building2, BookOpen } from 'lucide-react';
import toast from 'react-hot-toast';

import CompanyBranchesTab from './CompanyBranchesTab';
import TenantsTab from './TenantsTab';
import KnowledgeBaseTab from './KnowledgeBaseTab';
import AIConfigTab from './AIConfigTab';
import UsersTab from './UsersTab';
import AuditLogTab from './AuditLogTab';

// Tab resmi + slug URL-nya (+ deskripsi singkat untuk header & title dokumen)
const TABS = [
  { id: 'company', path: 'perusahaan-cabang', label: 'Perusahaan & Cabang', desc: 'Kelola perusahaan induk dan cabang/dealer', icon: Building2 },
  { id: 'tenants', path: 'database-tenant',   label: 'Database & Tenant',    desc: 'Registry database & relasi cabang', icon: Database },
  { id: 'kb', path: 'basis-pengetahuan', label: 'Knowledge Base', desc: 'Glosarium & contoh SQL per cabang dan global', icon: BookOpen },
  { id: 'ai',      path: 'ai-config',         label: 'Penyedia & Model AI',  desc: 'Koneksi provider & pemilihan model AI', icon: Bot },
  { id: 'users',   path: 'pengguna',          label: 'Pengguna & Izin',      desc: 'Akun, role, dan akses cabang', icon: Users },
  { id: 'audit',   path: 'audit-log',         label: 'Audit Log & Monitoring', desc: 'Jejak setiap pertanyaan AI', icon: FileText },
];

export default function AdminLayout({ user, onLogout }) {
  const navigate = useNavigate();
  const params = useParams();
  // URL: /admin/:tabSlug — fallback ke tab pertama
  const activeTabObj = TABS.find(t => t.path === params.tabSlug) || TABS[0];
  const activeTab = activeTabObj.id;

  // Judul dokumen mengikuti tab aktif (riwayat tab browser tetap informatif)
  useEffect(() => {
    document.title = `${activeTabObj.label} · DMS AI Platform`;
  }, [activeTabObj.label]);

  const setActiveTab = useCallback((id) => {
    const tab = TABS.find(t => t.id === id);
    if (tab) navigate(`/admin/${tab.path}`);
  }, [navigate]);

  // Slug tidak dikenal -> alihkan ke tab pertama (URL benar-benar berubah)
  useEffect(() => {
    if (!TABS.some(t => t.path === params.tabSlug)) {
      navigate('/admin/perusahaan-cabang', { replace: true });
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

  const tabs = TABS;

  const renderTabContent = () => {
    switch (activeTab) {
      case 'company': return <CompanyBranchesTab />;
      case 'tenants': return <TenantsTab />;
      case 'kb': return <KnowledgeBaseTab />;
      case 'ai': return <AIConfigTab />;
      case 'users': return <UsersTab />;
      case 'audit': return <AuditLogTab />;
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
        <nav className="flex-1 p-4 space-y-1">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`w-full flex items-center gap-3 px-4 py-3 rounded-md text-sm font-medium transition-colors ${
                  activeTab === tab.id
                    ? 'bg-primary/10 text-primary'
                    : 'text-muted hover:bg-surface-soft hover:text-ink'
                }`}
              >
                <Icon size={18} />
                {tab.label}
              </button>
            );
          })}
        </nav>
        <div className="p-4 border-t border-hairline">
          <button
            onClick={() => {
              onLogout();
              toast('Logout berhasil');
            }}
            className="flex items-center gap-3 text-sm text-muted hover:text-ink transition-colors"
          >
            <LogOut size={18} />
            Keluar
          </button>
        </div>
      </aside>

      <main className="ml-0 md:ml-64 flex-1 min-w-0 p-4 md:p-8 min-h-screen">
        {/* Navigasi mobile: sidebar disembunyikan di layar kecil */}
        <nav aria-label="Navigasi admin" className="md:hidden flex items-center gap-1.5 overflow-x-auto pb-3 mb-1">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                aria-current={activeTab === tab.id ? 'page' : undefined}
                className={`shrink-0 inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                  activeTab === tab.id
                    ? 'bg-primary/10 text-primary'
                    : 'text-muted hover:bg-surface-soft hover:text-ink'
                }`}
              >
                <Icon size={14} />
                {tab.label}
              </button>
            );
          })}
        </nav>
        <div className="max-w-6xl mx-auto space-y-6">
          <header className="flex items-center justify-between">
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
                  onLogout();
                  toast('Logout berhasil');
                }}
                title="Keluar"
                aria-label="Keluar"
                className="md:hidden p-2 border border-hairline rounded-md text-muted hover:text-ink hover:bg-surface-soft transition-colors cursor-pointer"
              >
                <LogOut size={15} />
              </button>
            </div>
          </header>

          <div className="bg-white rounded-xl border border-hairline shadow-sm p-6">
            {renderTabContent()}
          </div>
        </div>
      </main>
    </div>
  );
}
