import { useState, useEffect, useMemo, useCallback } from 'react';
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
import AIConfigModal from './ai/AIConfigModal';
import useDebounce from '../../hooks/useDebounce';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';

export default function AIConfigTab() {
  const [configs, setConfigs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 300);
  const [statusMap, setStatusMap] = useState({});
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

  // SATU request batch untuk semua config (bukan N request saat load)
  const testAllStatus = useCallback(async (configList) => {
    if (!configList.length) return;
    setStatusMap(prev => {
      const next = { ...prev };
      configList.forEach(c => { if (!next[c.id]) next[c.id] = 'checking'; });
      return next;
    });
    try {
      const result = await api.testAllAIConfigs();
      setStatusMap(prev => {
        const next = { ...prev };
        configList.forEach(c => {
          if (result[String(c.id)]) next[c.id] = result[String(c.id)].status;
          else if (!next[c.id] || next[c.id] === 'checking') next[c.id] = 'unknown';
        });
        return next;
      });
    } catch {
      // batch gagal (mis. provider mati): tandai unknown agar tidak macet di "Menguji…"
      setStatusMap(prev => {
        const next = { ...prev };
        configList.forEach(c => {
          if (!next[c.id] || next[c.id] === 'checking') next[c.id] = 'unknown';
        });
        return next;
      });
    }
  }, []);

  const loadConfigs = useCallback(async () => {
    try {
      const data = await api.getAIConfigs();
      setConfigs(data || []);
      void testAllStatus(data || []);
    } catch {
      notify.error('Gagal memuat konfigurasi AI');
    } finally {
      setLoading(false);
    }
  }, [testAllStatus]);

  const fetchConfigs = useCallback(async () => {
    setLoading(true);
    await loadConfigs();
  }, [loadConfigs]);

  // Setter pada loadConfigs hanya berjalan setelah request jaringan selesai;
  // loading awal sudah true, jadi effect tidak memicu render sinkron.
  useEffect(() => {
    // ESLint tidak menelusuri bahwa loadConfigs menunggu respons API sebelum setState.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadConfigs();
  }, [loadConfigs]);

  const handleTestSingle = async (id) => {
    setStatusMap(prev => ({ ...prev, [id]: 'checking' }));
    try {
      const result = await api.testAIConfig(id);
      setStatusMap(prev => ({ ...prev, [id]: result.status }));
      if (result.status === 'connected') notify.success('Koneksi AI berhasil!');
      else notify.error(`Koneksi gagal: ${result.message || ''}`);
    } catch {
      setStatusMap(prev => ({ ...prev, [id]: 'disconnected' }));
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

  if (loading) return <SkeletonTable rows={4} columns={5} />;

  return (
    <div className="space-y-6">
      {/* Search + Tambah */}
<div className="flex items-center gap-4 flex-wrap">
        <div className="relative w-full sm:w-64">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={16} />
          <input
            id="aiconfig-search"
            type="text"
            placeholder="Cari provider atau model...  ( / )"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-8 py-2 border border-hairline rounded-md bg-canvas text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
          />
          {searchTerm && (
            <button type="button" onClick={() => setSearchTerm('')} aria-label="Bersihkan pencarian" className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink">
              <X size={14} />
            </button>
          )}
        </div>

        <button
          onClick={() => { setEditing(null); setShowModal(true); }}
          className="ml-auto flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-md text-sm hover:bg-primary-active shadow-sm whitespace-nowrap"
        >
          <Plus size={16} /> Tambah Config AI
        </button>
      </div>

      {filteredConfigs.length === 0 ? (
        <EmptyState
          variant="bot"
          title={configs.length === 0 ? 'Belum ada konfigurasi AI' : 'Tidak ada hasil pencarian'}
          description={
            configs.length === 0
              ? 'Klik "Tambah Config AI" untuk menghubungkan provider AI.'
              : 'Coba gunakan kata kunci lain.'
          }
        />
      ) : (
        <div className="bg-white rounded-xl border border-hairline overflow-hidden shadow-sm">
          <div className="overflow-auto max-h-[420px]">
            <table className="w-full text-left">
              <thead className="bg-surface-soft text-sm text-muted sticky top-0 z-10">
                <tr>
                  <th className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('scope')}>
                    Scope <SortIcon columnKey="scope" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('provider')}>
                    Provider / Type <SortIcon columnKey="provider" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('model')}>
                    Model <SortIcon columnKey="model" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('temperature')}>
                    Temp. <SortIcon columnKey="temperature" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('status')}>
                    Status <SortIcon columnKey="status" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 w-20 text-center">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {sortedConfigs.map((c, idx) => (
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
                        <span className="text-muted text-xs" title="Tes massal gagal — klik ikon uji untuk mencoba lagi">
                          Belum diuji
                        </span>
                      ) : statusMap[c.id] === 'connected' ? (
                        <span className="inline-flex items-center text-success text-xs">
                          <CheckCircle size={14} className="mr-1" /> Connected
                        </span>
                      ) : (
                        <span className="inline-flex items-center text-error text-xs">
                          <XCircle size={14} className="mr-1" /> Disconnected
                        </span>
                      )}
                    </td>
                    <td className="p-3 flex gap-1">
                      <button onClick={() => { setEditing(c); setShowModal(true); }} className="text-muted hover:text-ink transition-colors" title="Edit">
                        <Pencil size={16} />
                      </button>
                      <button onClick={() => handleTestSingle(c.id)} className="text-muted hover:text-primary transition-colors ml-1" title="Test">
                        <RefreshCw size={14} />
                      </button>
                      <button onClick={() => setConfigToDelete(c.id)} className="text-muted hover:text-error transition-colors ml-1" title="Hapus">
                        <Trash2 size={16} />
                      </button>
                    </td>
                  </motion.tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Confirm delete */}
      {configToDelete && (
        <ConfirmationDialog
          key="aiConfirm"
          isOpen={!!configToDelete}
          onClose={() => setConfigToDelete(null)}
          onConfirm={confirmDelete}
          title="Hapus Konfigurasi?"
          message="Tindakan ini tidak dapat dibatalkan. Konfigurasi AI akan dihapus dari sistem."
          isLoading={false}
        />
      )}

      {/* Popup konflik scope Global (409) */}
      {globalConflict && (
        <ConfirmationDialog
          key="globalConflict"
          isOpen
          onClose={() => setGlobalConflict(null)}
          onConfirm={handleReplaceGlobal}
          title="Ganti Konfigurasi Global?"
          message={`Sudah ada konfigurasi scope Global (${globalConflict.existing.provider} · ${globalConflict.existing.model}). Ganti dengan config yang baru dibuat? Config lama akan ditimpa (update-in-place).`}
          isLoading={saving}
        />
      )}

      {/* Create/Edit */}
      {showModal && (
        <AIConfigModal
          key={editing?.id || 'new'}
          isOpen={showModal}
          onClose={() => { setShowModal(false); setEditing(null); }}
          onSave={handleSaveConfig}
          editing={editing}
        />
      )}
    </div>
  );
}
