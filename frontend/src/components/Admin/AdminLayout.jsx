import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useBlocker, useLocation, useNavigate, useParams } from 'react-router-dom';
import { Users, Database, Bot, FileText, LogOut, Building2, BookOpen, LayoutDashboard, Gauge, CircleAlert, ShieldCheck, UserCog, Briefcase, MessageSquare, FlaskConical, Library } from 'lucide-react';

import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import { shouldBlockNavigation, adaYangBelumDisimpan, ingatKeadaanNavigasi, keadaanNavigasi, lupakanKeadaanNavigasi } from '../../utils/adminNavigationGuard';
import { bolehChat, bolehTab, labelTingkat } from '../../utils/aksesAdmin';
import useKonfirmasi from '../../hooks/useKonfirmasi';
import ConfirmationDialog from './common/ConfirmationDialog';
import { TAB_ADMIN } from '../../utils/tabAdmin';
import SkeletonTable from './common/SkeletonTable';

// Tiap tab dimuat saat dibuka: panel admin tidak lagi mengunduh semua tab (dan recharts) sekaligus.
const CompanyBranchesTab = lazy(() => import('./CompanyBranchesTab'));
const TenantsTab = lazy(() => import('./TenantsTab'));
const KnowledgeBaseTab = lazy(() => import('./KnowledgeBaseTab'));
const AIConfigTab = lazy(() => import('./AIConfigTab'));
const AuditLogPage = lazy(() => import('./AuditLogPage'));
const AdminDashboard = lazy(() => import('./AdminDashboard'));
const AIQuotasPage = lazy(() => import('./AIQuotasPage'));
const ErrorCenterTab = lazy(() => import('./ErrorCenterTab'));
const EvaluasiTab = lazy(() => import('./EvaluasiTab'));
const KategoriTab = lazy(() => import('./kategori/KategoriTab'));
const KatalogDataTab = lazy(() => import('./katalog/KatalogDataTab'));
const DelegasiTab = lazy(() => import('./kategori/DelegasiTab'));
const PenggunaTab = lazy(() => import('./PenggunaTab'));
const RolePerusahaanTab = lazy(() => import('./kategori/RolePerusahaanTab'));

// Tab resmi + ikon. Daftar dan aturan aksesnya ada di utils/tabAdmin.js supaya
// rute (App.jsx) dan menu memakai sumber yang sama; ikon hanya dipetakan di sini.
const IKON = {
  dashboard: LayoutDashboard, company: Building2, tenants: Database, kb: BookOpen,
  ai: Bot, 'ai-quotas': Gauge, users: Users, kategori: ShieldCheck,
  delegasi: UserCog, perusahaan: Briefcase, audit: FileText, errors: CircleAlert, eval: FlaskConical,
  katalog: Library,
};
const TABS = TAB_ADMIN.map((tab) => ({ ...tab, icon: IKON[tab.id] || LayoutDashboard }));

// Slug lama yang tab-nya sudah digabung ke tab lain. Dipakai supaya tautan dan
// bookmark yang tersimpan tidak mendarat di Dashboard tanpa penjelasan.
const SLUG_ALIAS = { 'pengguna-cabang': 'pengguna' };

const NAV_GROUPS = [
  { label: 'Ringkasan', items: ['dashboard'] },
  { label: 'Data & konfigurasi', items: ['company', 'tenants', 'kb', 'katalog'] },
  { label: 'Pengelolaan AI', items: ['ai', 'ai-quotas', 'eval'] },
  { label: 'Akses & kategori', items: ['users', 'kategori', 'delegasi', 'perusahaan'] },
  { label: 'Audit', items: ['audit', 'errors'] },
];

export default function AdminLayout({ user, onLogout }) {
  const [openIncidentCount, setOpenIncidentCount] = useState(null);
  const navigate = useNavigate();
  const params = useParams();
  const location = useLocation();
  const subrute = params['*'];
  // Tab yang punya perubahan belum disimpan melapor lewat prop ini; kantongnya
  // disimpan per pathname sehingga penjaga tidak perlu tahu tab mana yang
  // sedang ia jaga. Tab yang melapor wajib membersihkan kantongnya saat
  // unmount — lihat `RolePerusahaanTab`.
  const rememberTabState = useCallback((state) => {
    ingatKeadaanNavigasi(location.pathname, state);
  }, [location.pathname]);
  const blocker = useBlocker(shouldBlockNavigation);

  // Perubahan yang belum disimpan ditanyakan lewat modal, bukan dialog bawaan
  // browser: dialog bawaan memblokir seluruh halaman dan tidak bisa ditata,
  // sementara `useBlocker` sudah menahan navigasinya untuk kita.
  // Dialog "tinggalkan perubahan?" tampil selama navigasi tertahan DAN halaman ini memang punya perubahan.
  // Diturunkan saat render dari blocker, bukan diisi lewat effect, supaya tidak ada render berantai.
  const keadaanHalaman = keadaanNavigasi(location.pathname) || {};
  const tanyaTinggal = blocker.state === 'blocked' && !keadaanHalaman.busy
    && Boolean(keadaanHalaman.dirty || keadaanHalaman.editing);
  const { tanya, dialog } = useKonfirmasi();

  useEffect(() => {
    if (blocker.state !== 'blocked') return;
    // Dibaca dari kantong, bukan dari closure: penjaga dievaluasi saat navigasi
    // diminta, jadi nilai terbaru ada di kantong.
    const state = keadaanNavigasi(location.pathname) || {};
    if (state.busy) {
      blocker.reset();
      return;
    }
    if (!(state.dirty || state.editing)) {
      blocker.proceed();
    }
  }, [blocker, location.pathname]);

  // Menutup tab tidak bisa ditahan modal, jadi tetap pakai dialog bawaan.
  useEffect(() => {
    const tahan = (event) => {
      if (!adaYangBelumDisimpan(location.pathname)) return;
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', tahan);
    return () => window.removeEventListener('beforeunload', tahan);
  }, [location.pathname]);

  const keluar = async () => {
    const state = keadaanNavigasi(location.pathname) || {};
    if (state.busy) return;
    if (state.dirty || state.editing) {
      const ya = await tanya({
        judul: 'Keluar dengan perubahan belum disimpan?',
        pesan: 'Perubahan pada halaman ini belum disimpan dan akan hilang'
          + ' setelah Anda keluar.',
        teksYa: 'Keluar',
      });
      if (!ya) return;
    }
    onLogout();
  };

  const lanjutTinggal = () => {
    blocker.proceed?.();
  };
  const batalTinggal = () => {
    blocker.reset?.();
  };
  // URL: /admin/:tabSlug — fallback ke tab pertama yang boleh diakses akun ini
  // Daftar tab stabil per akun; tanpa useMemo setiap render membuat array baru
  // dan effect navigasi di bawah berlangganan ulang terus-menerus.
  const tabsTersedia = useMemo(
    () => TABS.filter((tab) => bolehTab(user, tab.akses)),
    [user]);
  const activeTabObj = tabsTersedia.find(t => t.path === params.tabSlug) || tabsTersedia[0];
  const activeTab = activeTabObj?.id;

  // Judul dokumen mengikuti tab aktif (riwayat tab browser tetap informatif)
  useEffect(() => {
    document.title = `${activeTabObj?.label || 'Panel'} · DMS AI Platform`;
  }, [activeTabObj?.label]);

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

  // Pindah tab tidak selalu melewati `useBlocker` (mis. dari pemilih di layar
  // kecil), jadi perubahan yang belum disimpan ditanyakan di sini juga.
  const setActiveTab = useCallback(async (id) => {
    const tab = tabsTersedia.find(t => t.id === id);
    if (!tab) return;
    // Dari subrute (mis. audit-log/llm) klik menu tetap kembali ke halaman utama tab.
    if (tab.path === params.tabSlug && !subrute) return;
    const state = keadaanNavigasi(location.pathname) || {};
    if (state.busy) return;
    if (state.dirty || state.editing) {
      const ya = await tanya({
        judul: 'Perubahan belum disimpan',
        pesan: 'Perubahan pada halaman ini belum disimpan.'
          + ' Pindah halaman dan buang perubahan tersebut?',
        teksYa: 'Tinggalkan halaman',
      });
      if (!ya) return;
      // Pertanyaannya sudah dijawab di sini. Tanpa membersihkan penandanya,
      // `navigate()` di bawah akan ditahan penjaga dan pengguna ditanya hal
      // yang sama untuk kedua kalinya — dan karena jawabannya tidak pernah
      // diterapkan, halamannya pun tidak berpindah.
      ingatKeadaanNavigasi(location.pathname, { ...state, dirty: false, editing: false });
    }
    navigate(`/admin/${tab.path}`);
  },[navigate, tabsTersedia, params.tabSlug, subrute, tanya, location.pathname]);

  // Kantong milik halaman yang ditinggalkan dibuang: tabnya sudah unmount, dan
  // menyisakan entri `dirty` membuat kunjungan berikutnya ke halaman itu
  // bertanya padahal tidak ada perubahan apa pun.
  const pathSebelumnya = useRef(location.pathname);
  useEffect(() => {
    const lama = pathSebelumnya.current;
    if (lama === location.pathname) return;
    lupakanKeadaanNavigasi(lama);
    pathSebelumnya.current = location.pathname;
  }, [location.pathname]);

  // Slug tidak dikenal / tidak berhak -> alihkan ke tab pertama yang boleh.
  // Slug lama yang sudah digabung tetap hidup sebagai alias: "pengguna-cabang"
  // dulunya tab terpisah, sekarang satu tab "Pengguna" untuk semua tingkat.
  useEffect(() => {
    if (!tabsTersedia.some(t => t.path === params.tabSlug)) {
      const tujuan = SLUG_ALIAS[params.tabSlug]
        || tabsTersedia[0]?.path || 'dashboard';
      navigate(`/admin/${tujuan}`, { replace: true });
    } else if (subrute && activeTab !== 'audit') {
      // Hanya tab Log punya subrute (/admin/audit-log/llm). Subpath di tab lain
      // tetap dialihkan ke beranda, seperti sebelum rute memakai `/*`.
      navigate(`/admin/${tabsTersedia[0]?.path || 'dashboard'}`, { replace: true });
    }
  }, [params.tabSlug, subrute, activeTab, navigate, tabsTersedia]);

  // Navigasi antar-tab dari mana saja (mis. tombol di dalam toast):
  // window.dispatchEvent(new CustomEvent('dms-navigate', { detail: 'tenants' }))
  useEffect(() => {
    const onNavigate = (e) => {
      if (tabsTersedia.some(t => t.id === e.detail)) setActiveTab(e.detail);
    };
    window.addEventListener('dms-navigate', onNavigate);
    return () => window.removeEventListener('dms-navigate', onNavigate);
  }, [setActiveTab, tabsTersedia]);


  const renderTabContent = () => {
    switch (activeTab) {
      case 'dashboard': return <AdminDashboard user={user} halamanTersedia={tabsTersedia.map(t => t.path)} insidenTerbuka={openIncidentCount} />;
      case 'company': return <CompanyBranchesTab />;
      case 'tenants': return <TenantsTab />;
      case 'kb': return <KnowledgeBaseTab onNavigationStateChange={rememberTabState} />;
      case 'ai': return <AIConfigTab />;
      case 'ai-quotas': return <AIQuotasPage />;
      case 'users': return <PenggunaTab user={user} />;
      case 'audit': return <AuditLogPage jenis={subrute} />;
      case 'errors': return <ErrorCenterTab halamanTersedia={tabsTersedia.map(t => t.path)} />;
      case 'eval': return <EvaluasiTab onNavigationStateChange={rememberTabState} />;
      case 'kategori': return <KategoriTab />;
      case 'katalog': return <KatalogDataTab />;
      case 'delegasi': return <DelegasiTab user={user} />;
      case 'perusahaan': return <RolePerusahaanTab user={user} onNavigationStateChange={rememberTabState} />;
      default: return <div>Tab tidak dikenal</div>;
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex">
      {/* Tautan pertama di halaman: pengguna keyboard melompati menu samping langsung ke isi halaman. */}
      <a
        href="#konten-admin"
        onClick={(event) => { event.preventDefault(); document.getElementById('konten-admin')?.focus(); }}
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[70] focus:rounded-md focus:bg-surface focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-primary focus:shadow-lg focus:ring-2 focus:ring-primary/40"
      >
        Lewati ke konten
      </a>
      <aside className="w-64 bg-surface border-r border-hairline hidden lg:flex flex-col h-screen fixed top-0 left-0 z-10">
        <div className="px-6 py-4 border-b border-hairline">
          <h1 className="font-serif text-lg text-ink">DMS AI Platform</h1>
          <p className="text-xs text-muted">{`Panel ${labelTingkat(user)}`}</p>
        </div>
        <nav aria-label="Navigasi admin" className="flex-1 space-y-1.5 overflow-y-auto px-4 py-2">
          {NAV_GROUPS.map(group => {
            const items = group.items.filter(id => tabsTersedia.some(t => t.id === id));
            if (!items.length) return null;
            return (
            <div key={group.label}>
              <p className="px-4 pb-0.5 pt-1.5 text-xs font-medium text-muted">{group.label}</p>
              <div className="space-y-0.5">
                {items.map(id => {
                  const tab = TABS.find(item => item.id === id);
                  const Icon = tab.icon;
                  return (
                    // Tautan sungguhan (bisa dibuka di tab baru); klik biasa tetap lewat setActiveTab supaya
                    // penjaga perubahan belum disimpan berlaku.
                    <a
                      key={tab.id}
                      href={`/admin/${tab.path}`}
                      aria-current={activeTab === tab.id ? 'page' : undefined}
                      onClick={(event) => {
                        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                        event.preventDefault();
                        setActiveTab(tab.id);
                      }}
                      className={`flex h-8 w-full items-center gap-3 rounded-md px-4 text-left text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${
                        activeTab === tab.id
                          ? 'bg-primary/10 text-primary'
                          : 'text-muted hover:bg-surface-soft hover:text-ink'
                      }`}
                    >
                      <Icon size={16} aria-hidden="true" />
                      <span className="min-w-0 flex-1 truncate">{tab.label}</span>
                      {tab.id === 'errors' && openIncidentCount > 0 && <span aria-label={`${openIncidentCount} insiden belum ditangani`} className="rounded-md bg-surface px-2 py-0.5 text-xs tabular-nums text-error">{openIncidentCount > 99 ? '99+' : openIncidentCount}</span>}
                    </a>
                  );
                })}
              </div>
            </div>
            );
          })}
        </nav>
        <div className="px-4 py-2 border-t border-hairline space-y-0.5">
          {/* Admin perusahaan/cabang juga bertanya ke data perusahaannya. Lewat
              navigate supaya penjaga perubahan belum disimpan tetap berlaku. */}
          {bolehChat(user) && (
            <button
              type="button"
              onClick={() => navigate('/chat')}
              className="flex h-8 w-full items-center gap-3 rounded-md px-4 text-left text-sm font-medium text-primary hover:bg-primary/10 transition-colors focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              <MessageSquare size={16} aria-hidden="true" />
              Buka Chat Analitik
            </button>
          )}
          <button
            type="button"
            onClick={() => keluar()}
            className="flex h-8 w-full items-center gap-3 rounded-md px-4 text-left text-sm font-medium text-muted hover:bg-surface-soft hover:text-ink transition-colors focus-visible:ring-2 focus-visible:ring-primary/40"
          >
            <LogOut size={16} aria-hidden="true" />
            Keluar
          </button>
        </div>
      </aside>

      <main id="konten-admin" tabIndex={-1} className="ml-0 lg:ml-64 flex-1 min-w-0 p-4 md:p-8 min-h-screen outline-none">
        {/* Navigasi mobile: sidebar disembunyikan di layar kecil */}
        <label className="mb-4 flex items-center gap-3 text-xs text-muted lg:hidden"><span>Halaman</span><select aria-label="Halaman admin" value={activeTab} onChange={event => setActiveTab(event.target.value)} className="min-h-11 min-w-0 flex-1 rounded-md border border-hairline bg-surface px-3 py-2.5 text-ink focus-visible:ring-2 focus-visible:ring-primary/40">{NAV_GROUPS.map(group => { const items = group.items.filter(id => tabsTersedia.some(t => t.id === id)); if (!items.length) return null; return <optgroup key={group.label} label={group.label}>{items.map(id => { const tab = TABS.find(item => item.id === id); return <option key={tab.id} value={tab.id}>{tab.label}</option>; })}</optgroup>; })}</select></label>
        <div className="max-w-6xl mx-auto space-y-6">
          <header className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-serif text-2xl text-ink">{activeTabObj.label}</h2>
              <p className="text-muted text-sm">{activeTabObj.desc}</p>
            </div>
            <div className="flex items-center gap-2">
              {bolehChat(user) && (
                <button
                  type="button"
                  onClick={() => navigate('/chat')}
                  title="Buka Chat Analitik"
                  aria-label="Buka Chat Analitik"
                  className="lg:hidden inline-flex min-h-10 items-center gap-1.5 px-2.5 border border-hairline rounded-md text-xs text-primary hover:bg-primary/10 transition-colors focus-visible:ring-2 focus-visible:ring-primary/40"
                >
                  <MessageSquare size={15} aria-hidden="true" />
                  Chat
                </button>
              )}
              <span className="px-3 py-1 bg-primary/10 text-primary text-xs font-medium rounded-full">
                {labelTingkat(user)}{user?.username ? ` · ${user.username}` : ''}
              </span>
              <button
                onClick={() => keluar()}
                title="Keluar"
                aria-label="Keluar"
                className="lg:hidden p-2 border border-hairline rounded-md text-muted hover:text-ink hover:bg-surface-soft transition-colors cursor-pointer"
              >
                <LogOut size={15} />
              </button>
            </div>
          </header>

          <div className={['dashboard','audit','company','tenants','ai','errors','kb','ai-quotas','kategori','katalog','delegasi','perusahaan','eval','users'].includes(activeTab) ? '' : 'bg-surface rounded-xl border border-hairline shadow-sm p-6'}>
            <Suspense fallback={<SkeletonTable rows={6} columns={4} />}>{renderTabContent()}</Suspense>
          </div>
        </div>
      </main>

      <ConfirmationDialog
        isOpen={tanyaTinggal}
        onClose={batalTinggal}
        onConfirm={lanjutTinggal}
        title="Tinggalkan halaman ini?"
        message="Perubahan pada halaman ini belum disimpan dan akan hilang."
        confirmText="Tinggalkan"
        confirmVariant="danger"
      />
      {dialog}
    </div>
  );
}
