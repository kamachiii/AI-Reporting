import { Link } from 'react-router-dom';
import { useState, useMemo, useCallback } from 'react';
import { motion } from 'framer-motion';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import {
  Plus, RefreshCw, Trash2, Pencil
} from 'lucide-react';
import EmptyState from './common/EmptyState';
import ConfirmationDialog from './common/ConfirmationDialog';
import SkeletonTable from './common/SkeletonTable';
import BilahCari from './common/BilahCari';
import LencanaStatus from './common/LencanaStatus';
import StatusKoneksi from './common/StatusKoneksi';
import KartuTabel from './common/KartuTabel';
import KolomUrut from './common/KolomUrut';
import TombolIkon from './common/TombolIkon';
import AIConfigModal from './ai/AIConfigModal';
import useDebounce from '../../hooks/useDebounce';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';
import useResource from '../../hooks/useResource';
import { requireList, connectionStatuses } from '../../utils/resourceStore';
import ResourceError from './common/ResourceError';
import useDaftarTabel from '../../hooks/useDaftarTabel';
import { tombolUtama, tombolSekunder, kelasBaris } from '../../utils/adminUi';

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

  const nilaiCari = useCallback((c) => [c.provider, c.model], []);
  const akses = useMemo(() => ({
    scope: (c) => (c.scope === 'global' ? 'Global' : c.scope === 'tenant' ? `Tenant: ${c.target_id}` : `User: ${c.target_id}`),
    temperature: (c) => Number(c.temperature) || 0,
    status: (c) => statusMap[c.id] || '',
  }), [statusMap]);
  const { urutan, ubahUrutan, disaring: filteredConfigs, hasil, paginasi } = useDaftarTabel({
    items: configs, cari: debouncedSearch, nilaiCari, akses,
    urutanAwal: { key: 'scope', direction: 'asc' }, ukuranHalaman: PAGE_SIZE,
  });

  if (loading && !configData) return <SkeletonTable rows={4} columns={5} kepala={false} bilah="kartu" />;
  if (error && !configData) return <ResourceError title="Gagal memuat konfigurasi AI" onRetry={fetchConfigs} busy={loading} />;

  return (
    <div className="space-y-4">
      {error && <ResourceError title="Gagal memuat konfigurasi AI" stale onRetry={fetchConfigs} busy={loading} />}
      {health.error && <ResourceError title="Status provider belum dapat diperiksa" description="Daftar konfigurasi tetap tersedia. Kegagalan pemeriksaan belum membuktikan provider terputus." onRetry={health.reload} busy={health.loading} />}

      <BilahCari id="aiconfig-search" label="Cari provider atau model" placeholder="Cari nama provider atau model…"
        nilai={searchTerm} onUbah={setSearchTerm} onBersihkan={() => setSearchTerm('')}>
        <Link to="/admin/kuota-ai" className={tombolSekunder}>Kuota & langganan per cabang</Link>
        <button type="button" onClick={() => { setEditing(null); setShowModal(true); }} className={tombolUtama}>
          <Plus size={16} aria-hidden="true" /> Tambah konfigurasi
        </button>
      </BilahCari>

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
        <KartuTabel
          judul="Konfigurasi AI" jumlah={filteredConfigs.length} total={configs.length}
          keterangan={`Prioritas konfigurasi: User, lalu Tenant, lalu Global · ${PAGE_SIZE} per halaman`}
          lebarMin="min-w-120" paginasi={paginasi}
          kepala={(
            <>
              <KolomUrut kunci="scope" urutan={urutan} onUrut={ubahUrutan}>Scope</KolomUrut>
              <KolomUrut kunci="provider" urutan={urutan} onUrut={ubahUrutan}>Provider</KolomUrut>
              <KolomUrut kunci="model" urutan={urutan} onUrut={ubahUrutan}>Model</KolomUrut>
              <KolomUrut kunci="temperature" urutan={urutan} onUrut={ubahUrutan}>Temp.</KolomUrut>
              <KolomUrut kunci="status" urutan={urutan} onUrut={ubahUrutan}>Status</KolomUrut>
              <th className="p-3 w-32 text-center">Aksi</th>
            </>
          )}
        >
          {hasil.items.map((c, idx) => (
            <motion.tr
              key={c.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: Math.min(idx * 0.05, 0.3) }}
              className={kelasBaris}
            >
              <td className="p-3 text-sm">
                {c.scope === 'global' ? 'Global' : c.scope === 'tenant' ? `Tenant: ${c.target_id}` : `User: ${c.target_id}`}
              </td>
              <td className="p-3 text-sm font-medium">
                {c.provider || 'Custom'}
                <span className="ml-2 align-middle"><LencanaStatus tone="netral">{c.api_type === 'openai' ? 'OpenAI' : 'Anthropic'}</LencanaStatus></span>
              </td>
              <td className="p-3 font-mono text-xs">{c.model}</td>
              <td className="p-3 text-sm">{c.temperature}</td>
              <td className="p-3">
                {(statusMap[c.id] === 'loading' || statusMap[c.id] === 'checking') ? (
                  <span className="animate-pulse motion-reduce:animate-none"><LencanaStatus tone="netral">Menguji…</LencanaStatus></span>
                ) : statusMap[c.id] === 'unknown' ? (
                  <LencanaStatus tone="netral" title="Tes massal gagal. Klik ikon uji untuk mencoba lagi">Belum diuji</LencanaStatus>
                ) : (
                  <StatusKoneksi status={statusMap[c.id] === 'connected' ? 'connected' : 'disconnected'} />
                )}
              </td>
              <td className="px-1 py-2">
                <div className="flex items-center justify-center gap-1">
                  <TombolIkon onClick={() => { setEditing(c); setShowModal(true); }} title="Edit konfigurasi" aria-label={`Edit konfigurasi ${c.provider || c.model}`}>
                    <Pencil size={16} aria-hidden="true" />
                  </TombolIkon>
                  <TombolIkon nada="primer" onClick={() => handleTestSingle(c.id)} disabled={statusMap[c.id] === 'checking'} className="disabled:cursor-wait" title="Uji koneksi" aria-label={`Uji koneksi ${c.provider || c.model}`}>
                    <RefreshCw size={15} aria-hidden="true" className={statusMap[c.id] === 'checking' ? 'animate-spin' : ''} />
                  </TombolIkon>
                  <TombolIkon nada="bahaya" onClick={() => setConfigToDelete(c.id)} title="Hapus konfigurasi" aria-label={`Hapus konfigurasi ${c.provider || c.model}`}>
                    <Trash2 size={16} aria-hidden="true" />
                  </TombolIkon>
                </div>
              </td>
            </motion.tr>
          ))}
        </KartuTabel>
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
