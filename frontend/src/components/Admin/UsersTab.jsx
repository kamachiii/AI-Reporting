import { useCallback, useMemo, useState } from 'react';
import {
  Loader2, Pencil, Plus, Power, Trash2,
} from 'lucide-react';

import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import KartuDaftar from './common/KartuDaftar';
import KartuTabel from './common/KartuTabel';
import KolomUrut from './common/KolomUrut';
import TombolIkon from './common/TombolIkon';
import EmptyState from './common/EmptyState';
import ConfirmationDialog from './common/ConfirmationDialog';
import SkeletonTable from './common/SkeletonTable';
import BilahCari from './common/BilahCari';
import LencanaStatus from './common/LencanaStatus';
import UserModal from './users/UserModal';
import { ROLE_METADATA } from './roles/roleConstants';
import useDebounce from '../../hooks/useDebounce';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';
import useResource from '../../hooks/useResource';
import { requireList } from '../../utils/resourceStore';
import { inisial, warnaAvatar } from '../../utils/inisial';
import ResourceError from './common/ResourceError';
import useDaftarTabel from '../../hooks/useDaftarTabel';
import { kelasBaris, kelasPil, tombolUtama } from '../../utils/adminUi';

const EMPTY = [];
async function loadUsers(signal) {
  const [users, branches, roleResponse, companies] = await Promise.all([
    api.getUsers(signal),
    api.getBranches(signal),
    api.getRoles(signal).catch(() => null),
    api.getCompanies(signal),
  ]);
  return {
    users: requireList(users),
    branches: requireList(branches),
    roles: Array.isArray(roleResponse?.items) ? roleResponse.items : [],
    companies: requireList(companies),
  };
}

const PAGE_SIZE = 8;
const FILTER = [
  { id: 'semua', label: 'Semua' },
  { id: 'aktif', label: 'Aktif' },
  { id: 'nonaktif', label: 'Nonaktif' },
];

function labelRole(role, roles) {
  return roles.find((item) => item.role === role)?.label
    || ROLE_METADATA[role]?.title
    || (role === 'admin' ? 'Administrator' : role === 'user' ? 'Staff / User' : role);
}

function Chip({ children, tone = 'muted', title }) {
  const gaya = tone === 'primary'
    ? 'border-primary/20 bg-primary/5 text-primary'
    : 'border-hairline bg-surface-soft text-body';
  return (
    <span title={title} className={`inline-flex max-w-full items-center gap-1 rounded-md border px-1.5 py-0.5 text-xs font-medium ${gaya}`}>
      <span className="truncate">{children}</span>
    </span>
  );
}

export default function UsersTab() {
  const { data, error, loading, reload: fetchData } = useResource(loadUsers);
  const users = data?.users || EMPTY;
  const branches = data?.branches || EMPTY;
  const roles = data?.roles || EMPTY;
  const companies = data?.companies || EMPTY;
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 300);
  const [statusFilter, setStatusFilter] = useState('semua');

  const [showUserModal, setShowUserModal] = useState(false);
  const [editingUser, setEditingUser] = useState(null);
  const [saving, setSaving] = useState(false);
  const [processingId, setProcessingId] = useState(null);
  const [confirmState, setConfirmState] = useState(null);

  // Esc menutup modal/dialog; "/" fokus pencarian
  useAdminShortcuts({
    onEscape: () => {
      if (confirmState) setConfirmState(null);
      else if (showUserModal) setShowUserModal(false);
    },
    isBusy: !!processingId || saving,
    searchInputId: 'user-search',
  });

  const jumlah = useMemo(() => ({
    semua: users.length,
    aktif: users.filter((u) => u.is_active).length,
    nonaktif: users.filter((u) => !u.is_active).length,
  }), [users]);

  const nilaiCari = useCallback((u) => [
    u.username, u.email, u.role,
    ...(u.company_roles || []).map((item) => `${item.company_name} ${item.role}`),
    ...(u.branches || []),
  ], []);
  const saringStatus = useMemo(() => {
    if (statusFilter === 'aktif') return (u) => u.is_active;
    if (statusFilter === 'nonaktif') return (u) => !u.is_active;
    return undefined;
  }, [statusFilter]);
  const { urutan, ubahUrutan, disaring: filteredUsers, hasil, paginasi } = useDaftarTabel({
    items: users, cari: debouncedSearch, nilaiCari, saring: saringStatus, kunciSaring: statusFilter,
    urutanAwal: { key: 'username', direction: 'asc' }, ukuranHalaman: PAGE_SIZE,
  });

  const handleSaveUser = async (payload) => {
    setSaving(true);
    try {
      if (editingUser) {
        // username tidak ikut di-update (backend menerima tapi diabaikan utk edit)
        const { username, ...rest } = payload;
        await api.updateUser(editingUser.id, rest);
        notify.success(`User '${editingUser.username}' berhasil diperbarui`);
      } else {
        await api.createUser(payload);
        notify.success(`User '${payload.username}' berhasil dibuat`);
      }
      setShowUserModal(false);
      setEditingUser(null);
      await fetchData();
    } catch (e) {
      notify.error(e.response?.data?.detail || 'Gagal menyimpan user');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleStatus = (u) => {
    setConfirmState({
      title: u.is_active ? 'Nonaktifkan User?' : 'Aktifkan User?',
      message: u.is_active
        ? `User ${u.username} tidak akan bisa login sampai diaktifkan kembali.`
        : `User ${u.username} akan dapat login kembali.`,
      confirmText: u.is_active ? 'Nonaktifkan' : 'Aktifkan',
      danger: !!u.is_active,
      onConfirm: async () => {
        setProcessingId(u.id);
        try {
          await api.setUserStatus(u.id, !u.is_active);
          notify.success(`User '${u.username}' berhasil ${u.is_active ? 'dinonaktifkan' : 'diaktifkan'}`);
          await fetchData();
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal mengubah status user');
        } finally {
          setProcessingId(null);
          setConfirmState(null);
        }
      },
    });
  };

  const handleDeleteUser = (u) => {
    setConfirmState({
      title: 'Hapus User?',
      message: `User ${u.username} beserta akses cabangnya akan dihapus PERMANEN. Riwayat audit tetap tersimpan. Tindakan ini tidak bisa dibatalkan.`,
      confirmText: 'Hapus',
      danger: true,
      onConfirm: async () => {
        setProcessingId(u.id);
        try {
          await api.deleteUser(u.id);
          notify.success(`User '${u.username}' berhasil dihapus`);
          await fetchData();
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal menghapus user');
        } finally {
          setProcessingId(null);
          setConfirmState(null);
        }
      },
    });
  };

  const peranUser = (u) => {
    if (u.role === 'admin') return [{ key: 'sistem', label: 'Admin sistem', title: 'Akses penuh ke semua perusahaan' }];
    if (u.company_roles_configured) {
      const daftar = (u.company_roles || []).map((item) => ({
        key: item.company_code,
        label: `${item.company_name} · ${labelRole(item.role, roles)}`,
        title: `${item.company_name} (${item.company_code}) · ${labelRole(item.role, roles)}`,
      }));
      if (daftar.length) return daftar;
    }
    return [{ key: 'role', label: labelRole(u.role, roles), title: u.role }];
  };

  const cabangUser = (u) => {
    if (!u.company_roles_configured) return (u.branches || []).map((kode) => ({ key: kode, label: kode, title: kode }));
    const daftar = [];
    for (const item of u.company_roles || []) {
      if (item.allowed_branches_mode === 'all') {
        daftar.push({ key: `${item.company_code}-all`, label: `${item.company_name} · semua`, title: `Semua cabang ${item.company_name}` });
        continue;
      }
      for (const kode of item.branch_codes || []) {
        daftar.push({ key: `${item.company_code}-${kode}`, label: kode, title: `${item.company_name} · ${kode}` });
      }
    }
    return daftar;
  };

  return (
    <div className="space-y-4">
      {error && <ResourceError title="Gagal memuat pengguna" stale={!!data} onRetry={fetchData} busy={loading} />}

      {loading && !data ? (
        <SkeletonTable rows={5} columns={5} kepala={false} bilah="kartu" />
      ) : !data ? null : (
        <>
        <BilahCari id="user-search" label="Cari username, email, role, atau cabang" placeholder="Cari pengguna…"
          nilai={searchTerm} onUbah={setSearchTerm} onBersihkan={() => setSearchTerm('')}>
          <div className="flex shrink-0 items-center gap-1.5" role="group" aria-label="Saring status akun">
            {FILTER.map((item) => {
              const aktif = statusFilter === item.id;
              return (
                <button key={item.id} type="button" onClick={() => setStatusFilter(item.id)} aria-pressed={aktif} className={kelasPil(aktif)}>
                  {item.label}
                  <span className="font-mono text-xs tabular-nums text-muted">{jumlah[item.id]}</span>
                </button>
              );
            })}
          </div>
          <button type="button" onClick={() => { setEditingUser(null); setShowUserModal(true); }} className={tombolUtama}>
            <Plus size={16} aria-hidden="true" /> Tambah pengguna
          </button>
        </BilahCari>

        {filteredUsers.length === 0 ? (
          <KartuDaftar judul="Pengguna" jumlah={0} total={users.length} keterangan="Akun, peran, dan akses cabang">
            <div className="p-4">
              <EmptyState
                variant="box"
                title={users.length === 0 ? 'Belum ada user terdaftar' : 'Tidak ada akun yang cocok'}
                description={
                  users.length === 0
                    ? 'Tambahkan akun pertama untuk mulai memberi akses cabang.'
                    : 'Ubah kata kunci atau saringan status.'
                }
              />
            </div>
          </KartuDaftar>
        ) : (
          <KartuTabel
            judul="Pengguna" jumlah={filteredUsers.length} total={users.length}
            keterangan={`Akun, peran, dan akses cabang · ${PAGE_SIZE} per halaman`}
            lebarMin="min-w-[820px]" kelasTabel="table-fixed" kartuHp paginasi={paginasi}
            kolomGrup={(
              // Kolom aksi selebar tiga tombol 32 px; dengan persen ia menyempit dan tombolnya ikut mengecil.
              <colgroup>
                <col className="w-[30%]" />
                <col className="w-[24%]" />
                <col className="w-[34%]" />
                <col className="w-[12%]" />
                <col className="w-38" />
              </colgroup>
            )}
            kepala={(
              <>
                <KolomUrut kunci="username" urutan={urutan} onUrut={ubahUrutan} padding="px-4 py-3">Pengguna</KolomUrut>
                <th scope="col" className="px-4 py-3 font-medium">Peran</th>
                <th scope="col" className="px-4 py-3 font-medium">Akses cabang</th>
                <th scope="col" className="px-4 py-3 font-medium">Status</th>
                <th scope="col" className="px-4 py-3 pr-5 text-right font-medium">Aksi</th>
              </>
            )}
          >
            {hasil.items.map((u) => {
              const peran = peranUser(u);
              const cabang = cabangUser(u);
              const warna = warnaAvatar(u.username);
              return (
                <tr
                  key={u.id}
                  className={`align-top ${u.is_active ? kelasBaris : 'bg-canvas/40'}`}
                >
                  <td className="px-4 py-3">
                    <div className="flex items-start gap-3">
                      <span
                        aria-hidden="true"
                        style={u.is_active ? warna : undefined}
                        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full font-mono text-[11px] font-semibold ${u.is_active ? '' : 'bg-canvas text-muted/60'}`}
                      >
                        {inisial(u.username)}
                      </span>
                      <div className="min-w-0">
                        <p className={`truncate text-sm font-medium ${u.is_active ? 'text-ink' : 'text-muted line-through decoration-hairline'}`}>
                          {u.username}
                        </p>
                        <p className="mt-0.5 truncate text-xs text-muted">{u.email || 'Tanpa email'}</p>
                      </div>
                    </div>
                  </td>
                  <td data-label="Peran" className="px-4 py-3">
                    <div className="flex flex-wrap gap-1.5">
                      {peran.map((item) => (
                        <Chip key={item.key} tone="primary" title={item.title}>{item.label}</Chip>
                      ))}
                    </div>
                  </td>
                  <td data-label="Akses cabang" className="px-4 py-3">
                    <div className="flex flex-wrap gap-1.5">
                      {cabang.slice(0, 2).map((item) => (
                        <Chip key={item.key} title={item.title}>{item.label}</Chip>
                      ))}
                      {cabang.length > 2 && (
                        <Chip title={cabang.map((item) => item.title).join(', ')}>+{cabang.length - 2}</Chip>
                      )}
                      {cabang.length === 0 && (u.role === 'admin'
                        ? <span className="text-xs text-body" title="Admin sistem tidak dibatasi cabang">Semua cabang</span>
                        : <span className="text-xs text-body">Belum ada cabang</span>)}
                    </div>
                  </td>
                  <td data-label="Status" className="px-4 py-3">
                    <LencanaStatus tone={u.is_active ? 'ok' : 'netral'}>{u.is_active ? 'Aktif' : 'Nonaktif'}</LencanaStatus>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-1">
                      <TombolIkon ukuran="kecil" onClick={() => { setEditingUser(u); setShowUserModal(true); }} title="Edit pengguna" aria-label={`Edit pengguna ${u.username}`}>
                      <Pencil size={15} aria-hidden="true" />
                    </TombolIkon>
                      <TombolIkon ukuran="kecil" nada={u.is_active ? 'biasa' : 'aksen'} onClick={() => handleToggleStatus(u)} disabled={processingId === u.id} aria-label={u.is_active ? `Nonaktifkan pengguna ${u.username}` : `Aktifkan pengguna ${u.username}`} title={u.is_active ? 'Nonaktifkan pengguna' : 'Aktifkan pengguna'}>
                        {processingId === u.id
                          ? <Loader2 size={15} className="animate-spin" aria-hidden="true" />
                          : <Power size={15} aria-hidden="true" />}
                      </TombolIkon>
                      <span className="mx-0.5 h-5 w-px bg-hairline" aria-hidden="true" />
                      <TombolIkon ukuran="kecil" nada="bahaya" onClick={() => handleDeleteUser(u)} disabled={processingId === u.id} title="Hapus pengguna" aria-label={`Hapus pengguna ${u.username}`}>
                      <Trash2 size={15} aria-hidden="true" />
                    </TombolIkon>
                    </div>
                  </td>
                </tr>
              );
            })}
          </KartuTabel>
        )}
        </>
      )}

      {/* Modal create/edit */}
      {/* Selalu ter-mount supaya animasi keluar modal sempat berjalan. */}
      <UserModal
        isOpen={showUserModal}
        onClose={() => { setShowUserModal(false); setEditingUser(null); }}
        onSave={handleSaveUser}
        user={editingUser}
        branches={branches}
        roles={roles}
        companies={companies}
        isSaving={saving}
      />

      {/* Confirm dialog — selalu ter-mount supaya animasi keluar modal berjalan. */}
      <ConfirmationDialog
        isOpen={!!confirmState}
        onClose={() => setConfirmState(null)}
        onConfirm={confirmState?.onConfirm}
        title={confirmState?.title}
        message={confirmState?.message}
        confirmText={confirmState?.confirmText || 'Hapus'}
        confirmVariant={confirmState ? (confirmState.danger === false ? 'primary' : 'danger') : undefined}
        isLoading={!!processingId}
      />
    </div>
  );
}