import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { Plus, Search, X, RefreshCw } from 'lucide-react';
import { notify } from '../../utils/notification';
import ConfirmationDialog from './common/ConfirmationDialog';
import SkeletonTable from './common/SkeletonTable';
import DbConnectionModal from './tenants/DbConnectionModal';
import ConnectDbModal from './tenants/ConnectDbModal';
import DatabaseRegistryTable from './tenants/DatabaseRegistryTable';
import TenantConnectionsTable from './tenants/TenantConnectionsTable';
import { api } from '../../services/api';
import useDebounce from '../../hooks/useDebounce';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';
import useResource from '../../hooks/useResource';
import { requireList, connectionStatuses } from '../../utils/resourceStore';
import ResourceError from './common/ResourceError';

const EMPTY = [];
async function loadRegistry(signal) {
  const [connections, tenants, branches] = await Promise.all([
    api.getDbConnections(signal), api.getTenants(signal), api.getBranches(signal),
  ]);
  return { connections: requireList(connections), tenants: requireList(tenants), branches: requireList(branches) };
}

const REFRESH_MS = 45000;

/**
 * Halaman "Database & Tenant" — dua sub-tab:
 *  1. Database  : CRUD registry db_connections (kredensial didaftarkan sekali)
 *  2. Koneksi   : relasi cabang ↔ database + status koneksi nyata
 *
 * Orkestrator tipis: memegang state + aksi CRUD/test; render tabel
 * dipindah ke tenants/DatabaseRegistryTable.jsx dan tenants/TenantConnectionsTable.jsx.
 */
export default function TenantsTab() {
  const [activeTab, setActiveTab] = useState('database');
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 300);

  const { data, loading, error, reload: fetchData, updateData } = useResource(loadRegistry);
  const connections = data?.connections || EMPTY;
  const tenants = data?.tenants || EMPTY;
  const branches = data?.branches || EMPTY;
  const [saving, setSaving] = useState(false);
  const [testingId, setTestingId] = useState(null);
  const [processingKey, setProcessingKey] = useState(null);
  const [introspecting, setIntrospecting] = useState(null);
  const [confirmState, setConfirmState] = useState(null);

  // status koneksi NYATA milik DATABASE (registry): { "<id>": {status, message} }
  const hasConnections = connections.length > 0;
  const loadStatuses = useCallback(async signal => hasConnections ? api.testAllDbConnections(signal) : {}, [hasConnections]);
  const health = useResource(loadStatuses);
  const dbStatus = useMemo(() => connectionStatuses(connections, health.data, health.loading), [connections, health.data, health.loading]);
  const statusLoading = health.loading;
  const fetchStatuses = health.reload;

  // modal
  const [showConnModal, setShowConnModal] = useState(false);      // hubungkan cabang
  const [showDbModal, setShowDbModal] = useState(false);          // daftarkan/edit database
  const [editingDb, setEditingDb] = useState(null);
  const dbModalOpener = useRef(null);

  // pagination
  const [dbPage, setDbPage] = useState(1);
  const [connPage, setConnPage] = useState(1);


  useAdminShortcuts({
    onEscape: () => {
      if (confirmState) setConfirmState(null);
      else if (showDbModal) setShowDbModal(false);
      else if (showConnModal) setShowConnModal(false);
    },
    isBusy: !!processingKey || !!testingId,
    searchInputId: 'tenant-search',
  });

  const handleTestRegistry = async (conn) => {
    setTestingId(conn.id);
    try {
      const result = await api.testDbConnection(conn.id);
      health.updateData(previous => ({ ...previous, [String(conn.id)]: result }));
      result.status === 'connected'
        ? notify.success(`Koneksi "${conn.name}" berhasil!`)
        : notify.error(`Gagal: ${result.message || ''}`);
    } catch {
      health.updateData(previous => ({ ...previous, [String(conn.id)]: { status: 'unknown' } }));
      notify.error('Gagal menguji koneksi');
    } finally {
      setTestingId(null);
    }
  };

  // ---- CRUD registry ----
  const handleSaveDb = async ({ id, ...payload }) => {
    setSaving(true);
    try {
      if (id) {
        await api.updateDbConnection(id, payload);
        notify.success('Database berhasil diperbarui');
      } else {
        await api.createDbConnection(payload);
        notify.success('Database berhasil didaftarkan');
      }
      setShowDbModal(false);
      setEditingDb(null);
      await fetchData();
    } catch (e) {
      const detail=e.response?.data?.detail;
      const message=typeof detail==='string' ? detail : 'Gagal menyimpan database. Periksa konfigurasi koneksi.';
      notify.error(message);
      return {error:message};
    } finally {
      setSaving(false);
    }
  };

  const handleToggleDbStatus = (conn) => {
    const nextActive = !conn.is_active;
    const usedBy = tenants.filter(tenant => tenant.db_connection_id === conn.id).length;
    setConfirmState({
      title: nextActive ? 'Aktifkan sumber database?' : 'Jeda sumber database?',
      message: nextActive
        ? `Database "${conn.name}" dapat digunakan kembali oleh cabang yang terhubung.`
        : `Database "${conn.name}" akan berhenti melayani ${usedBy} cabang. Pemetaan dan data tidak dihapus.`,
      confirmText: nextActive ? 'Aktifkan' : 'Jeda database',
      confirmVariant: nextActive ? 'primary' : 'danger',
      onConfirm: async () => {
        setProcessingKey(`db-${conn.id}`);
        try {
          await api.setDbConnectionStatus(conn.id, nextActive);
          updateData(previous => previous ? {
            ...previous,
            connections: previous.connections.map(item => item.id === conn.id ? { ...item, is_active: nextActive } : item),
          } : previous);
          notify.success(`Database ${conn.name} berhasil ${nextActive ? 'diaktifkan' : 'dijeda'}`);
          setConfirmState(null);
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal mengubah status database');
          setConfirmState(null);
        } finally {
          setProcessingKey(null);
        }
      },
    });
  };

  const handleDeleteDb = (conn) => {
    setConfirmState({
      title: 'Hapus Database?',
      message: `"${conn.name}" akan dihapus dari registry. Cabang yang masih memakainya harus diputuskan dulu.`,
      onConfirm: async () => {
        setProcessingKey(`db-${conn.id}`);
        try {
          await api.deleteDbConnection(conn.id);
          notify.success('Database dihapus dari registry');
          setConfirmState(null);
          await fetchData();
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal menghapus database');
          setConfirmState(null);
        } finally {
          setProcessingKey(null);
        }
      },
    });
  };


  // ---- relasi ----
  const handleRefreshSchema = async (t) => {
    setIntrospecting(t.branch_code);
    try {
      const r = await api.refreshTenantSchema(t.branch_code);
      notify.success(r.message || `Skema ${t.branch_code} diperbarui`);
    } catch (e) {
      notify.error(e.response?.data?.detail || 'Gagal memperbarui skema');
    } finally {
      setIntrospecting(null);
    }
  };

  const handleSaveConnect = async ({ branch_code, db_connection_id, isChange }) => {
    setSaving(true);
    try {
      if (isChange) {
        await api.updateTenantDb(branch_code, db_connection_id);
        notify.success('Database cabang berhasil diganti');
      } else {
        await api.createTenant({ branch_code, db_connection_id });
        notify.success('Database berhasil dihubungkan ke cabang');
      }
      setShowConnModal(false);
      await fetchData();
    } catch (e) {
      notify.error(e.response?.data?.detail || 'Gagal menghubungkan database');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleTenantStatus = (tenant) => {
    const nextActive = !tenant.is_active;
    setConfirmState({
      title: nextActive ? 'Aktifkan pemetaan cabang?' : 'Jeda pemetaan cabang?',
      message: nextActive
        ? `Pemetaan ${tenant.branch_code} → ${tenant.db_name_label} akan diaktifkan jika cabang, perusahaan, dan database semuanya aktif.`
        : `Cabang ${tenant.branch_code} tidak dapat memakai database ini sampai pemetaan diaktifkan kembali. Pemetaan dan data tidak dihapus.`,
      confirmText: nextActive ? 'Aktifkan pemetaan' : 'Jeda pemetaan',
      confirmVariant: nextActive ? 'primary' : 'danger',
      onConfirm: async () => {
        setProcessingKey(tenant.branch_code);
        try {
          await api.setTenantStatus(tenant.branch_code, nextActive);
          updateData(previous => previous ? {
            ...previous,
            tenants: previous.tenants.map(item => item.branch_code === tenant.branch_code ? { ...item, is_active: nextActive } : item),
          } : previous);
          notify.success(`Pemetaan ${tenant.branch_code} berhasil ${nextActive ? 'diaktifkan' : 'dijeda'}`);
          setConfirmState(null);
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal mengubah status pemetaan');
          setConfirmState(null);
        } finally {
          setProcessingKey(null);
        }
      },
    });
  };

  const handleChangeZona = async (tenant, zona) => {
    if (!zona || zona === tenant.zona_waktu_data) return;
    setProcessingKey(`zona:${tenant.branch_code}`);
    try {
      await api.setTenantZonaWaktu(tenant.branch_code, zona);
      updateData(previous => previous ? {
        ...previous,
        tenants: previous.tenants.map(item => item.branch_code === tenant.branch_code ? { ...item, zona_waktu_data: zona } : item),
      } : previous);
      notify.success(`Zona waktu data ${tenant.branch_code} menjadi ${zona}`);
    } catch (e) {
      notify.error(e.response?.data?.detail || 'Gagal mengubah zona waktu data');
    } finally {
      setProcessingKey(null);
    }
  };

  const handleDisconnect = (t) => {
    setConfirmState({
      title: 'Putuskan Koneksi?',
      message: `Koneksi antara cabang ${t.branch_code} dan database "${t.db_name_label}" akan diputus. Data tidak hilang; bisa dihubungkan lagi kapan pun.`,
      confirmText: 'Putuskan',
      confirmVariant: 'danger',
      onConfirm: async () => {
        setProcessingKey(t.branch_code);
        try {
          await api.deleteTenant(t.branch_code);
          notify.success(`Koneksi ${t.branch_code} diputus`);
          setConfirmState(null);
          await fetchData();
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal memutus koneksi');
          setConfirmState(null);
        } finally {
          setProcessingKey(null);
        }
      },
    });
  };

  // Auto-refresh status tiap 45 dtk — hanya saat tab browser terlihat (hemat resource)
  useEffect(() => {
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') fetchStatuses();
    }, REFRESH_MS);
    return () => clearInterval(id);
  }, [fetchStatuses]);

  const openConnectModal = () => setShowConnModal(true);

  if (loading && !data) return <SkeletonTable rows={5} columns={4} />;
  if (error && !data) return <ResourceError title="Gagal memuat database & tenant" onRetry={fetchData} busy={loading} />;

  return (
    <div className="space-y-5">
      {error && <ResourceError title="Gagal memuat database & tenant" stale onRetry={fetchData} busy={loading} />}
      {health.error && <ResourceError title="Status koneksi belum dapat diperbarui" description="Status terakhir yang tersedia tetap ditampilkan. Database tanpa hasil pemeriksaan ditandai belum diketahui." onRetry={fetchStatuses} busy={statusLoading} />}

      <section className="flex flex-col gap-3 border-b border-hairline pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h3 className="font-serif text-lg text-ink">Sumber data cabang</h3>
          <p className="mt-1 max-w-2xl text-sm text-muted">Daftarkan koneksi database, lalu petakan koneksi itu ke cabang yang menggunakannya.</p>
        </div>
        <div role="group" aria-label="Jenis pengelolaan" className="flex w-full border-b border-hairline sm:w-auto">
          <button type="button" aria-pressed={activeTab === 'database'} onClick={() => setActiveTab('database')} className={`min-h-11 whitespace-nowrap border-b-2 px-3 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${activeTab === 'database' ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}>
            Database <span className="ml-1 text-xs tabular-nums">{connections.length}</span>
          </button>
          <button type="button" aria-pressed={activeTab === 'koneksi'} onClick={() => setActiveTab('koneksi')} className={`min-h-11 whitespace-nowrap border-b-2 px-3 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${activeTab === 'koneksi' ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}>
            Pemetaan cabang <span className="ml-1 text-xs tabular-nums">{tenants.length}</span>
          </button>
        </div>
      </section>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <label className="block w-full min-w-0 sm:max-w-sm">
          <span className="mb-1.5 block text-sm font-medium text-body">Cari {activeTab === 'database' ? 'database' : 'cabang atau database'}</span>
          <span className="relative block">
            <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={16} aria-hidden="true" />
            <input
              id="tenant-search"
              type="search"
              aria-label="Cari nama, host, atau cabang"
              placeholder={activeTab === 'database' ? 'Nama, host, database, atau engine' : 'Kode cabang, database, atau host'}
              value={searchTerm}
              onChange={(e) => { setSearchTerm(e.target.value); setDbPage(1); setConnPage(1); }}
              className="min-h-11 w-full rounded-md border border-hairline bg-surface py-2 pl-9 pr-9 text-sm text-ink placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40"
            />
            {searchTerm && (
              <button type="button" onClick={() => { setSearchTerm(''); setDbPage(1); setConnPage(1); }} aria-label="Bersihkan pencarian" className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
                <X size={16} />
              </button>
            )}
          </span>
        </label>

        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={fetchStatuses} disabled={statusLoading} title="Perbarui status koneksi" className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-hairline px-3 py-2 text-sm font-medium text-body hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-wait disabled:opacity-60">
            <RefreshCw size={15} aria-hidden="true" className={statusLoading ? 'animate-spin' : ''} />
            <span>{statusLoading ? 'Memeriksa…' : 'Perbarui status'}</span>
          </button>
          {activeTab === 'database' ? (
            <button onClick={event => { dbModalOpener.current = event.currentTarget; setEditingDb(null); setShowDbModal(true); }} className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-on-primary transition-colors hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40">
              <Plus size={16} aria-hidden="true" /> Daftarkan Database
            </button>
          ) : (
            <button onClick={openConnectModal} className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-on-primary transition-colors hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40">
              <Plus size={16} aria-hidden="true" /> Hubungkan Cabang
            </button>
          )}
        </div>
      </div>

      {/* ================= SUB-TAB DATABASE ================= */}
      {activeTab === 'database' && (
        <DatabaseRegistryTable
          connections={connections}
          tenants={tenants}
          debouncedSearch={debouncedSearch}
          dbPage={dbPage}
          setDbPage={setDbPage}
          dbStatus={dbStatus}
          testingId={testingId}
          processingKey={processingKey}
          onTest={handleTestRegistry}
          onEdit={(c, trigger) => { dbModalOpener.current = trigger; setEditingDb(c); setShowDbModal(true); }}
          onDelete={handleDeleteDb}
          onToggleActive={handleToggleDbStatus}
        />
      )}

      {/* ================= SUB-TAB KONEKSI ================= */}
      {activeTab === 'koneksi' && (
        <TenantConnectionsTable
          tenants={tenants}
          debouncedSearch={debouncedSearch}
          connPage={connPage}
          setConnPage={setConnPage}
          dbStatus={dbStatus}
          introspecting={introspecting}
          processingKey={processingKey}
          onRefreshSchema={handleRefreshSchema}
          onToggleActive={handleToggleTenantStatus}
          onDisconnect={handleDisconnect}
          onChangeZona={handleChangeZona}
        />
      )}

      {/* ===== MODALS ===== */}
      <ConnectDbModal
        isOpen={showConnModal}
        onClose={() => setShowConnModal(false)}
        onSaved={handleSaveConnect}
        branches={branches.filter((b) => b.is_active && b.company_active && !tenants.some((t) => t.branch_code === b.code))}
      />

      {showDbModal && (
        <DbConnectionModal
          key={editingDb?.id || 'new'}
          isOpen
          returnFocusRef={dbModalOpener}
          onClose={() => { setShowDbModal(false); setEditingDb(null); }}
          onSave={handleSaveDb}
          editing={editingDb}
          isSaving={saving}
        />
      )}

      <ConfirmationDialog
        isOpen={!!confirmState}
        title={confirmState?.title}
        message={confirmState?.message}
        confirmText={confirmState?.confirmText || 'Hapus'}
        confirmVariant={confirmState?.confirmVariant || 'danger'}
        isLoading={!!processingKey}
        onConfirm={confirmState?.onConfirm}
        onClose={() => setConfirmState(null)}
        onCancel={() => setConfirmState(null)}
      />
    </div>
  );
}
