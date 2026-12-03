import { useState, useCallback, useRef } from 'react';
import {
  X, Loader2, Database, Check, Plus, Server, Unlink, MapPin
} from 'lucide-react';
import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import DbConnectionModal from './DbConnectionModal';
import useResource from '../../../hooks/useResource';
import useTerakhir from '../../../hooks/useTerakhir';
import { requireList, selectedConnectionReady } from '../../../utils/resourceStore';
import ResourceError from '../common/ResourceError';

import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';

const EMPTY = [];

/**
 * Modal hubungkan/ganti database untuk satu cabang — dua mode:
 * - branchCode diberikan  : cabang tetap (dipanggil dari baris cabang), bisa "Ganti Database".
 * - branches diberikan    : user memilih cabang yang belum terhubung (dipanggil dari tab Koneksi).
 * List kartu bergaya katalog (pagination dalam modal, 6/page).
 * "Tambah Database" membuka modal form di ATAS modal ini; setelah tersimpan,
 * database baru LANGSUNG TERHUBUNG ke cabang terpilih.
 */
const PAGE_SIZE = 6;

export default function ConnectDbModal({ isOpen, onClose, branchCode, ...props }) {
  // Isi dipisah per cabang (status koneksi dimuat per cabang), tetapi bingkai
  // modalnya harus tetap ter-mount saat isOpen=false supaya animasi keluarnya
  // sempat berjalan. Karena itu penutupnya digambar di sini, bukan di isi.
  //
  // Cabang terakhir ditahan: pemanggil mengosongkan `branchCode` begitu modal
  // ditutup, dan tanpa itu isinya berganti ke mode pemilih selagi memudar.
  const cabang = useTerakhir(branchCode);
  const kunci = `${cabang || 'picker'}:${props.currentConnId || ''}`;
  return (
    <ModalFrame open={isOpen} onClose={onClose} labelId="pilih-database-judul" panelClassName="max-w-md">
      <ConnectDbContent key={kunci} onClose={onClose} branchCode={cabang} {...props} />
    </ModalFrame>
  );
}

function ConnectDbContent({
  onClose, branchCode, branches = null, currentConnId, onSaved, onDisconnect,
  bolehTambahDatabase = true,
}) {
  const pickBranch = !branchCode && Array.isArray(branches);
  const [selectedBranch, setSelectedBranch] = useState('');
  const activeBranch = branchCode || selectedBranch;

  const loadConnections = useCallback(async signal => requireList(await api.getDbConnections(signal)).filter(connection => connection.is_active || connection.id === currentConnId), [currentConnId]);
  const { data, error, loading, reload } = useResource(loadConnections);
  const connections = data || EMPTY;
  const [selectedId, setSelectedId] = useState(currentConnId || null);
  const [saving, setSaving] = useState(false);
  const [showAddModal, setShowAddModal] = useState(false);
  const addModalOpener = useRef(null);
  const [pageChoice, setPage] = useState(null);
  const selectedPage = Math.floor(Math.max(0, connections.findIndex(connection => connection.id === currentConnId)) / PAGE_SIZE) + 1;
  const page = Math.min(pageChoice || selectedPage, Math.max(1, Math.ceil(connections.length / PAGE_SIZE)));

  const isChange = !!currentConnId;

  const handleConnect = async () => {
    if (!activeBranch || loading || !selectedConnectionReady(connections, selectedId)) return;
    setSaving(true);
    try {
      await onSaved({
        branch_code: activeBranch,
        db_connection_id: Number(selectedId),
        isChange,
      });
    } finally {
      setSaving(false);
    }
  };

  // Setelah tambah DB baru: langsung hubungkan ke cabang terpilih.
  const handleNewDatabase = async (payload) => {
    if (!activeBranch) return {error:'Pilih cabang pada dialog Hubungkan Database terlebih dahulu.'};
    try {
      const result = await api.createDbConnection(payload);
      const newId = result?.id;
      if (!newId) throw new Error('id tidak dikembalikan');
      await onSaved({ branch_code: activeBranch, db_connection_id: newId, isChange });
      setShowAddModal(false);
    } catch (e) {
      // biarkan parent/interceptor menampilkan detail; jangan tutup modal form
      const detail=e.response?.data?.detail;
      const message=typeof detail==='string' ? detail : 'Gagal menambahkan database. Periksa konfigurasi koneksi.';
      notify.error(message);
      return {error:message};
    }
  };


  return (
    <>
      <div className="relative max-h-[85dvh] w-full overflow-y-auto rounded-xl border border-hairline bg-surface p-4 shadow-xl sm:p-6">
          <button type="button" onClick={onClose} aria-label="Tutup pemilih database" title="Tutup" className="absolute right-3 top-3 inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
            <X size={20} aria-hidden="true" />
          </button>

          <div className="flex items-center gap-3 mb-1">
            <span className="w-9 h-9 rounded-lg bg-connector-500/10 border border-connector-500/30 text-connector-500 flex items-center justify-center shrink-0">
              <Database size={18} />
            </span>
            <div>
              <h3 className="pr-10 font-serif text-lg text-ink leading-tight text-pretty">
                {isChange ? 'Ganti Database' : 'Hubungkan Database'}
              </h3>
              <p className="text-xs text-muted">
                Cabang <strong className="text-body">{activeBranch || 'Pilih cabang'}</strong>
              </p>
            </div>
          </div>

          {/* PILIH CABANG (mode picker: branchCode tidak diberikan) */}
          {pickBranch && (
            <div className="mb-3">
              <p className="block text-sm font-medium text-ink mb-1">Cabang (belum terhubung)</p>
              <PemilihData
                label="Cabang (belum terhubung)"
                judul="Pilih cabang yang belum terhubung"
                nilai={selectedBranch}
                cadangan={branches.length ? 'Pilih cabang' : 'Tidak ada cabang aktif yang belum terhubung'}
                disabled={!branches.length}
                ikon={MapPin}
                pilihan={branches.map((b) => ({ value: b.code, label: b.name, hint: b.code }))}
                onPilih={(nilai) => setSelectedBranch(nilai)}
                cariPlaceholder="Cari nama atau kode cabang"
                kosong="Tidak ada cabang aktif yang belum terhubung."
                kelasTombol="w-full"
              />
            </div>
          )}

          {/* LIST KARTU DATABASE — grid fix-size + paginasi */}
          {error && <ResourceError title="Gagal memuat daftar database" stale={!!data} onRetry={reload} busy={loading} />}
          {loading && !data ? (
            <div className="flex items-center justify-center py-14 text-muted text-sm">
              <Loader2 size={18} className="animate-spin mr-2" /> Memuat…
            </div>
          ) : !data ? null : connections.length === 0 ? (
            <div className="text-center py-10">
              <p className="text-sm text-muted mb-3">Belum ada database terdaftar.</p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-2 content-start sm:grid-cols-2">
                {connections.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((c) => {
                  const active = c.id === Number(selectedId);
                  return (
                    <button key={c.id} type="button" onClick={() => setSelectedId(c.id)}
                      title={`${c.name} (${c.db_name})`}
                      className={`relative flex min-w-0 flex-col items-start gap-1.5 rounded-lg border p-3 text-left transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${
                        active
                          ? 'border-primary bg-primary/5 ring-1 ring-primary/40'
                          : 'border-hairline hover:border-muted/40 hover:bg-surface-soft'
                      }`}>
                      <span className="flex w-full min-w-0 items-center gap-2">
                        <span className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 border ${
                          c.is_active ? 'bg-positive-500/10 border-positive-500/30 text-positive-600'
                                      : 'bg-inert-400/10 border-inert-400/30 text-inert-400'
                        }`}>
                          <Server size={15} />
                        </span>
                        {active && (
                          <span className="ml-auto w-5 h-5 rounded-full bg-primary text-on-primary flex items-center justify-center">
                            <Check size={12} strokeWidth={3} />
                          </span>
                        )}
                      </span>
                      <span className="block w-full min-w-0 wrap-anywhere text-sm font-medium text-ink" title={c.name}>{c.name}</span>
                      <span className="block w-full min-w-0 wrap-anywhere text-[11px] text-muted" title={c.db_name}>{c.db_name}</span>
                      <span className="flex items-center justify-between w-full mt-auto pt-1">
                        <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-surface-soft border border-hairline text-muted whitespace-nowrap">
                          {c.used_by} cabang
                        </span>
                        <span className="inline-flex items-center gap-1.5">
                          <span className={`h-1.5 w-1.5 rounded-full ${c.is_active ? 'bg-success' : 'bg-muted'}`} aria-hidden="true" />
                          <span className="text-[10px] text-muted">{c.is_active ? 'Aktif' : 'Dijeda'}</span>
                        </span>
                      </span>
                    </button>
                  );
                })}
              </div>

              {/* paginasi dalam modal */}
              {connections.length > PAGE_SIZE && (
                <div className="flex items-center justify-between mt-3">
                  <span className="text-[10px] text-muted">
                    {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, connections.length)} dari {connections.length}
                  </span>
                  <span className="flex gap-1.5">
                    <button type="button" onClick={() => setPage(Math.max(1, page - 1))} disabled={page === 1} aria-label="Halaman sebelumnya"
                      className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md border border-hairline text-sm hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40">‹</button>
                    <span className="px-2 py-1 text-xs text-muted">{page} / {Math.ceil(connections.length / PAGE_SIZE)}</span>
                    <button type="button" onClick={() => setPage(Math.min(Math.ceil(connections.length / PAGE_SIZE), page + 1))} disabled={page >= Math.ceil(connections.length / PAGE_SIZE)} aria-label="Halaman berikutnya"
                      className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md border border-hairline text-sm hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40">›</button>
                  </span>
                </div>
              )}
            </>
          )}

          {/* FOOTER: tambah / putuskan + batal + hubungkan */}
          <div className="flex items-center justify-between mt-5 pt-4 border-t border-hairline gap-2 flex-wrap">
            <div className="flex items-center gap-3">
              {/* Mendaftarkan database baru adalah pekerjaan tab Database &
                  Tenant. Layar ini hanya menautkan database yang sudah
                  terdaftar ke sebuah cabang, supaya tidak ada dua tempat yang
                  bisa membuat catatan database dengan verifikasi berbeda. */}
              {bolehTambahDatabase && (
                <button type="button" onClick={event => { addModalOpener.current = event.currentTarget; setShowAddModal(true); }}
                  className="inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 text-xs font-medium text-primary transition-colors hover:text-primary-active focus-visible:ring-2 focus-visible:ring-primary/40">
                  <Plus size={14} /> Tambah Database
                </button>
              )}
              {isChange && onDisconnect && (
                <button
                  type="button"
                  onClick={() => {
                    onClose();
                    onDisconnect(activeBranch);
                  }}
                  className="flex items-center gap-1.5 text-xs font-medium text-error hover:opacity-80 transition-colors cursor-pointer"
                >
                  <Unlink size={13} /> Putuskan Koneksi
                </button>
              )}
            </div>
            <div className="flex gap-2">
              <button type="button" onClick={onClose}
                className="px-4 py-2 border border-hairline rounded-md text-sm hover:bg-surface-soft">Batal</button>
              <button type="button" onClick={handleConnect} disabled={!activeBranch || !selectedConnectionReady(connections, selectedId) || loading || saving}
                className="px-4 py-2 bg-primary text-on-primary rounded-md text-sm hover:bg-primary-active disabled:opacity-50 flex items-center gap-2">
                {saving && <Loader2 size={14} className="animate-spin" />}
                {isChange ? 'Simpan Perubahan' : 'Hubungkan'}
              </button>
            </div>
          </div>
      </div>

      {/* MODAL TAMBAH DATABASE (nested, di atas) */}
      {showAddModal && (
        <DbConnectionModal
          key="add-from-connect"
          isOpen
          returnFocusRef={addModalOpener}
          onClose={() => setShowAddModal(false)}
          onSave={handleNewDatabase}
          editing={null}
          isSaving={false}
        />
      )}
    </>
  );
}
