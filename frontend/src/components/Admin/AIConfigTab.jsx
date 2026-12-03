import SortableHeader from './common/SortableHeader';
import { Link } from 'react-router-dom';
import { useState, useMemo, useCallback } from 'react';
import { motion } from 'framer-motion';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import {
  Plus, X, CheckCircle, XCircle,
  RefreshCw, Trash2, Pencil, Search
} from 'lucide-react';
import EmptyState from './common/EmptyState';
import ConfirmationDialog from './common/ConfirmationDialog';
import SkeletonTable from './common/SkeletonTable';
import SortIcon from './common/SortIcon';
import PaginationBar from './common/PaginationBar';
import AIConfigModal from './ai/AIConfigModal';
import useDebounce from '../../hooks/useDebounce';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';
import useResource from '../../hooks/useResource';
import { requireList, connectionStatuses } from '../../utils/resourceStore';
import ResourceError from './common/ResourceError';
import { paginate } from '../../utils/pagination';

const EMPTY = [];
const PAGE_SIZE = 10;
async function loadConfigs(signal) {
  return requireList(await api.getAIConfigs(signal));
}

export default function AIConfigTab() {
  const { data: configData, loading, error, reload: fetchConfigs } = useResource(loadConfigs);
  const configs = configData || EMPTY;
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 300);
  const loadStatuses = useCallback(async signal => configs.length ? api.testAllAIConfigs(signal) : {}, [configs]);
  const health = useResource(loadStatuses);
  const statusMap = useMemo(() => Object.fromEntries(Object.entries(connectionStatuses(configs, health.data, health.loading)).map(([id, value]) => [id, value.status])), [configs, health.data, health.loading]);
  const setStatus = (id, status) => health.updateData(previous => ({ ...previous, [String(id)]: { status } }));
  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState(null); // object config saat edit
  const [saving, setSaving] = useState(false);
  const [configToDelete, setConfigToDelete] = useState(null);
  // Konflik scope global (409): payload draft + info config global existing
  const [globalConflict, setGlobalConflict] = useState(null);

  // Keyboard: Esc menutup modal paling atas; "/" fokus pencarian
  useAdminShortcuts({
    onEscape: () => {
      if (configToDelete) setConfigToDelete(null);
      else if (showModal) setShowModal(false);
    },
    isBusy: saving,
    searchInputId: 'aiconfig-search',
  });

  const handleTestSingle = async (id) => {
    setStatus(id, 'checking');
    try {
      const result = await api.testAIConfig(id);
      setStatus(id, result.status);
      if (result.status === 'connected') notify.success('Koneksi AI berhasil!');
      else notify.error(`Koneksi gagal: ${result.message || ''}`);
    } catch {
      setStatus(id, 'unknown');
      notify.error('Gagal melakukan test koneksi');
    }
  };

  const handleSaveConfig = async (payload) => {
    setSaving(true);
    try {
      if (editing) {
        await api.updateAIConfig(editing.id, payload);
        notify.success('Konfigurasi AI berhasil diperbarui!');
      } else {
        await api.createAIConfig(payload);
        notify.success('Konfigurasi AI berhasil disimpan!');
      }
      setShowModal(false);
      setEditing(null);
      await fetchConfigs();
    } catch (e) {
      const status = e.response?.status;
      const detail = e.response?.data?.detail;
      // 409: scope Global sudah ada → tawarkan update-in-place lewat popup
      if (status === 409 && detail?.existing) {
        setGlobalConflict({ payload, existing: detail.existing });
        setShowModal(false);
      } else if (typeof detail === 'string') {
        notify.error(detail);
      } else {
        notify.error('Gagal menyimpan konfigurasi');
      }
    } finally {
      setSaving(false);
    }
  };

  // Popup "Ganti" → update-in-place pada config global existing
  const handleReplaceGlobal = async () => {
    if (!globalConflict) return;
    setSaving(true);
    try {
      await api.updateAIConfig(globalConflict.existing.id, {
        ...globalConflict.payload,
        scope: 'global',
        target_id: '',
      });
      notify.success(`Konfigurasi Global diganti ke ${globalConflict.payload.provider || 'config baru'}`);
      setGlobalConflict(null);
      setShowModal(false);
      setEditing(null);
      await fetchConfigs();
    } catch (e) {
      notify.error(e.response?.data?.detail?.message || e.response?.data?.detail || 'Gagal mengganti konfigurasi Global');
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = async () => {
    if (!configToDelete) return;
    try {
      await api.deleteAIConfig(configToDelete);
      notify.success('Konfigurasi berhasil dihapus');
      setConfigToDelete(null);
      await fetchConfigs();
    } catch {
      notify.error('Gagal menghapus konfigurasi');
    }
  };

  const filteredConfigs = useMemo(() => {
    if (!debouncedSearch) return configs;
    const lower = debouncedSearch.toLowerCase();
    return configs.filter(c =>
      (c.provider || '').toLowerCase().includes(lower) ||
      (c.model || '').toLowerCase().includes(lower)
    );
  }, [configs, debouncedSearch]);

  const [sortConfig, setSortConfig] = useState({ key: 'scope', direction: 'asc' });

  const handleSort = (key) => {
    let direction = 'asc';
    if (sortConfig.key === key && sortConfig.direction === 'asc') direction = 'desc';
    setSortConfig({ key, direction });
  };

  const sortedConfigs = useMemo(() => {
    const sorted = [...filteredConfigs];
    return sorted.sort((a, b) => {
      let aVal = a[sortConfig.key] ?? '';
      let bVal = b[sortConfig.key] ?? '';

      if (sortConfig.key === 'scope') {
        const scopeLabel = (c) => c.scope === 'global' ? 'Global' : c.scope === 'tenant' ? `Tenant: ${c.target_id}` : `User: ${c.target_id}`;
        aVal = scopeLabel(a);
        bVal = scopeLabel(b);
      } else if (sortConfig.key === 'temperature') {
        const av = Number(a.temperature) || 0;
        const bv = Number(b.temperature) || 0;
        return sortConfig.direction === 'asc' ? av - bv : bv - av;
      } else if (sortConfig.key === 'status') {
        aVal = statusMap[a.id] || '';
        bVal = statusMap[b.id] || '';
      }

      if (typeof aVal === 'string') aVal = aVal.toLowerCase();
      if (typeof bVal === 'string') bVal = bVal.toLowerCase();

      if (aVal < bVal) return sortConfig.direction === 'asc' ? -1 : 1;
      if (aVal > bVal) return sortConfig.direction === 'asc' ? 1 : -1;
      return 0;
    });
  }, [filteredConfigs, sortConfig, statusMap]);

  const [page, setPage] = useState(1);
  const pageResult = useMemo(() => paginate(sortedConfigs, page, PAGE_SIZE), [sortedConfigs, page]);
  const { page: currentPage, totalPages, items: visibleConfigs } = pageResult;


  if (loading && !configData) return <SkeletonTable rows={4} columns={5} />;
  if (error && !configData) return <ResourceError title="Gagal memuat konfigurasi AI" onRetry={fetchConfigs} busy={loading} />;

  return (
    <div className="space-y-5">
      {error && <ResourceError title="Gagal memuat konfigurasi AI" stale onRetry={fetchConfigs} busy={loading} />}
      {health.error && <ResourceError title="Status provider belum dapat diperiksa" description="Daftar konfigurasi tetap tersedia. Kegagalan pemeriksaan belum membuktikan provider terputus." onRetry={health.reload} busy={health.loading} />}

      <section className="flex flex-col gap-3 border-b border-hairline pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h3 className="font-serif text-lg text-ink">Provider & model</h3>
          <p className="mt-1 text-sm text-muted">Prioritas konfigurasi: User, lalu Tenant, lalu Global.</p>
        </div>
        <Link to="/admin/kuota-ai" className="inline-flex min-h-10 items-center text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">
          Kuota & langganan per cabang
        </Link>
      </section>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <label className="block w-full min-w-0 sm:max-w-sm">
          <span className="mb-1.5 block text-sm font-medium text-body">Cari konfigurasi</span>
          <span className="relative block">
            <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={16} aria-hidden="true" />
            <input
              id="aiconfig-search"
              type="search"
              aria-label="Cari provider atau model"
              placeholder="Nama provider atau model"
              value={searchTerm}
              onChange={(e) => { setSearchTerm(e.target.value); setPage(1); }}
              className="min-h-11 w-full rounded-md border border-hairline bg-surface py-2 pl-9 pr-9 text-sm text-ink placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40"
            />
            {searchTerm && (
              <button type="button" onClick={() => { setSearchTerm(''); setPage(1); }} aria-label="Bersihkan pencarian" className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
                <X size={16} />
              </button>
            )}
          </span>
        </label>

        <button type="button" onClick={() => { setEditing(null); setShowModal(true); }} className="inline-flex min-h-11 items-center justify-center gap-2 self-start rounded-md bg-primary px-4 py-2 text-sm font-medium text-on-primary transition-colors hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 sm:self-auto">
          <Plus size={16} aria-hidden="true" /> Tambah konfigurasi
        </button>
      </div>

      {filteredConfigs.length === 0 ? (
        <EmptyState
          variant="bot"
          title={configs.length === 0 ? 'Belum ada konfigurasi AI' : 'Tidak ada hasil pencarian'}
          description={
            configs.length === 0
              ? 'Klik "Tambah konfigurasi" untuk menghubungkan provider AI.'
              : 'Coba gunakan kata kunci lain.'
          }
        />
      ) : (
        <div className="bg-surface rounded-xl border border-hairline overflow-hidden shadow-sm">
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-190 text-left">
              <thead className="bg-surface-soft text-sm text-muted">
                <tr>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('scope')} columnKey="scope" sortConfig={sortConfig}>
                    Scope <SortIcon columnKey="scope" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('provider')} columnKey="provider" sortConfig={sortConfig}>
                    Provider / Type <SortIcon columnKey="provider" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('model')} columnKey="model" sortConfig={sortConfig}>
                    Model <SortIcon columnKey="model" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('temperature')} columnKey="temperature" sortConfig={sortConfig}>
                    Temp. <SortIcon columnKey="temperature" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('status')} columnKey="status" sortConfig={sortConfig}>
                    Status <SortIcon columnKey="status" sortConfig={sortConfig} />
                  </SortableHeader>
                  <th className="p-3 w-44 text-center">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {visibleConfigs.map((c, idx) => (
                  <motion.tr
                    key={c.id}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: Math.min(idx * 0.05, 0.3) }}
                    className="hover:bg-surface-soft/50 transition-colors"
                  >
                    <td className="p-3 text-sm">
                      {c.scope === 'global' ? 'Global' : c.scope === 'tenant' ? `Tenant: ${c.target_id}` : `User: ${c.target_id}`}
                    </td>
                    <td className="p-3 text-sm font-medium">
                      {c.provider || 'Custom'}
                      <span className="ml-1 text-xs text-muted px-1.5 py-0.5 rounded-full bg-surface-soft">
                        {c.api_type === 'openai' ? 'OpenAI' : 'Anthropic'}
                      </span>
                    </td>
                    <td className="p-3 text-sm">{c.model}</td>
                    <td className="p-3 text-sm">{c.temperature}</td>
                    <td className="p-3">
                      {(statusMap[c.id] === 'loading' || statusMap[c.id] === 'checking') ? (
                        <span className="text-muted text-xs animate-pulse">Menguji…</span>
                      ) : statusMap[c.id] === 'unknown' ? (
                        <span className="text-muted text-xs" title="Tes massal gagal. Klik ikon uji untuk mencoba lagi">
                          Belum diuji
                        </span>
                      ) : statusMap[c.id] === 'connected' ? (
                        <span className="inline-flex items-center text-success text-xs">
                          <CheckCircle size={14} className="mr-1" /> Terhubung
                        </span>
                      ) : (
                        <span className="inline-flex items-center text-error text-xs">
                          <XCircle size={14} className="mr-1" /> Terputus
                        </span>
                      )}
                    </td>
                    <td className="p-2">
                      <div className="flex items-center justify-center gap-1">
                        <button type="button" onClick={() => { setEditing(c); setShowModal(true); }} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40" title="Edit konfigurasi" aria-label={`Edit konfigurasi ${c.provider || c.model}`}>
                          <Pencil size={16} aria-hidden="true" />
                        </button>
                        <button type="button" onClick={() => handleTestSingle(c.id)} disabled={statusMap[c.id] === 'checking'} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-primary focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-wait disabled:opacity-50" title="Uji koneksi" aria-label={`Uji koneksi ${c.provider || c.model}`}>
                          <RefreshCw size={15} aria-hidden="true" className={statusMap[c.id] === 'checking' ? 'animate-spin' : ''} />
                        </button>
                        <button type="button" onClick={() => setConfigToDelete(c.id)} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-error/5 hover:text-error focus-visible:ring-2 focus-visible:ring-primary/40" title="Hapus konfigurasi" aria-label={`Hapus konfigurasi ${c.provider || c.model}`}>
                          <Trash2 size={16} aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </motion.tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationBar page={currentPage} totalPages={totalPages} onChange={setPage} totalItems={sortedConfigs.length} pageSize={PAGE_SIZE} />
        </div>
      )}

      {/* Confirm delete — selalu ter-mount supaya animasi keluarnya berjalan. */}
      <ConfirmationDialog
        isOpen={!!configToDelete}
        onClose={() => setConfigToDelete(null)}
        onConfirm={confirmDelete}
        title="Hapus Konfigurasi?"
        message="Tindakan ini tidak dapat dibatalkan. Konfigurasi AI akan dihapus dari sistem."
        isLoading={false}
      />

      {/* Popup konflik scope Global (409) */}
      <ConfirmationDialog
        isOpen={!!globalConflict}
        onClose={() => setGlobalConflict(null)}
        onConfirm={handleReplaceGlobal}
        title="Ganti Konfigurasi Global?"
        confirmText="Ganti"
        confirmVariant="warning"
        message={globalConflict
          ? `Sudah ada konfigurasi scope Global (${globalConflict.existing.provider} · ${globalConflict.existing.model}). Ganti dengan config yang baru dibuat? Config lama akan ditimpa (update-in-place).`
          : ''}
        isLoading={saving}
      />

      {/* Create/Edit */}
      {/* Selalu ter-mount supaya animasi keluar modal sempat berjalan. */}
      <AIConfigModal
        isOpen={showModal}
        onClose={() => { setShowModal(false); setEditing(null); }}
        onSave={handleSaveConfig}
        editing={editing}
      />
    </div>
  );
}
