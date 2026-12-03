import { useMemo, useState } from 'react';
import {
  ArrowDownAZ, ArrowUpAZ, Loader2, Pencil, Plus, Power, Search, Trash2, X,
} from 'lucide-react';

import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import PaginationBar from './common/PaginationBar';
import EmptyState from './common/EmptyState';
import ConfirmationDialog from './common/ConfirmationDialog';
import SkeletonTable from './common/SkeletonTable';
import UserModal from './users/UserModal';
import { ROLE_METADATA } from './roles/roleConstants';
import useDebounce from '../../hooks/useDebounce';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';
import useResource from '../../hooks/useResource';
import { requireList } from '../../utils/resourceStore';
import { inisial, warnaAvatar } from '../../utils/inisial';
import ResourceError from './common/ResourceError';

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
    <span title={title} className={`inline-flex max-w-full items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px] font-medium ${gaya}`}>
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
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState('semua');
  const [sortAsc, setSortAsc] = useState(true);
  const [prevSearch, setPrevSearch] = useState(debouncedSearch);
  const [prevFilter, setPrevFilter] = useState(statusFilter);

  // Kembali ke halaman pertama saat daftar menyusut karena pencarian/filter.
  if (prevSearch !== debouncedSearch) {
    setPrevSearch(debouncedSearch);
    setPage(1);
  }
  if (prevFilter !== statusFilter) {
    setPrevFilter(statusFilter);
    setPage(1);
  }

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

  const filteredUsers = useMemo(() => {
    const lower = debouncedSearch.toLowerCase();
    return users.filter((u) => {
      if (statusFilter === 'aktif' && !u.is_active) return false;
      if (statusFilter === 'nonaktif' && u.is_active) return false;
      if (!lower) return true;
      return (u.username || '').toLowerCase().includes(lower)
        || (u.email || '').toLowerCase().includes(lower)
        || (u.role || '').toLowerCase().includes(lower)
        || (u.company_roles || []).some((item) => `${item.company_name} ${item.role}`.toLowerCase().includes(lower))
        || (u.branches || []).some((b) => (b || '').toLowerCase().includes(lower));
    });
  }, [users, debouncedSearch, statusFilter]);

  const sortedUsers = useMemo(() => {
    const sorted = [...filteredUsers].sort((a, b) => (
      (a.username || '').toLowerCase() < (b.username || '').toLowerCase() ? -1 : 1
    ));
    return sortAsc ? sorted : sorted.reverse();
  }, [filteredUsers, sortAsc]);

  const totalPages = Math.max(1, Math.ceil(sortedUsers.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginatedUsers = useMemo(() => {
    const start = (safePage - 1) * PAGE_SIZE;
    return sortedUsers.slice(start, start + PAGE_SIZE);
  }, [sortedUsers, safePage]);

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
        title: `${item.company_name} (${item.company_code}) · ${item.role}`,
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
    <div className="space-y-5">
      {error && <ResourceError title="Gagal memuat pengguna" stale={!!data} onRetry={fetchData} busy={loading} />}

      {loading && !data ? (
        <SkeletonTable rows={4} columns={5} />
      ) : !data ? null : (
        <section className="overflow-hidden rounded-xl border border-hairline bg-surface">
          <div className="flex flex-col gap-3 border-b border-hairline px-4 py-3 lg:flex-row lg:items-center">
            <label className="relative block min-w-0 lg:max-w-xs lg:flex-1">
              <span className="sr-only">Cari pengguna</span>
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={15} aria-hidden="true" />
              <input
                id="user-search"
                type="search"
                aria-label="Cari username, email, role, atau cabang"
                placeholder="Cari pengguna..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="min-h-9 w-full rounded-md border border-hairline bg-canvas py-2 pl-9 pr-9 text-sm focus-visible:ring-2 focus-visible:ring-primary/40"
              />
              {searchTerm && (
                <button
                  type="button"
                  onClick={() => setSearchTerm('')}
                  aria-label="Bersihkan pencarian pengguna"
                  title="Bersihkan pencarian"
                  className="absolute right-1 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-md text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40"
                >
                  <X size={14} aria-hidden="true" />
                </button>
              )}
            </label>

            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Saring status akun">
              {FILTER.map((item) => {
                const aktif = statusFilter === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setStatusFilter(item.id)}
                    aria-pressed={aktif}
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                      aktif
                        ? 'border-primary/40 bg-primary/5 text-primary'
                        : 'border-hairline text-muted hover:bg-surface-soft'
                    }`}
                  >
                    {item.label}
                    <span className={`rounded px-1 tabular-nums text-[11px] ${aktif ? 'bg-surface text-primary' : 'bg-surface-soft text-muted'}`}>
                      {jumlah[item.id]}
                    </span>
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={() => { setEditingUser(null); setShowUserModal(true); }}
              className="inline-flex min-h-9 items-center justify-center gap-2 whitespace-nowrap rounded-md bg-primary px-3.5 text-sm font-medium text-on-primary transition-colors hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 lg:ml-auto"
            >
              <Plus size={14} aria-hidden="true" /> Tambah pengguna
            </button>
          </div>

          {filteredUsers.length === 0 ? (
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
          ) : (
            <>
              <div className="relative max-h-[calc(100vh-22rem)] overflow-auto">
                <table className="w-full min-w-[820px] table-fixed border-collapse text-left">
                  <colgroup>
                    <col className="w-[26%]" />
                    <col className="w-[21%]" />
                    <col className="w-[29%]" />
                    <col className="w-[10%]" />
                    <col className="w-[14%]" />
                  </colgroup>
                  <thead>
                    <tr className="sticky top-0 z-10 border-b border-hairline bg-surface-soft text-[11px] uppercase tracking-wide text-muted">
                      <th scope="col" aria-sort={sortAsc ? 'ascending' : 'descending'} className="bg-surface-soft px-4 py-2.5 font-medium">
                        <button
                          type="button"
                          onClick={() => setSortAsc((sekarang) => !sekarang)}
                          title={sortAsc ? 'Urutkan nama Z-A' : 'Urutkan nama A-Z'}
                          className="inline-flex items-center gap-1.5 rounded text-[11px] uppercase tracking-wide text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40"
                        >
                          Pengguna
                          {sortAsc ? <ArrowDownAZ size={13} aria-hidden="true" /> : <ArrowUpAZ size={13} aria-hidden="true" />}
                        </button>
                      </th>
                      <th scope="col" className="bg-surface-soft px-4 py-2.5 font-medium">Peran</th>
                      <th scope="col" className="bg-surface-soft px-4 py-2.5 font-medium">Akses cabang</th>
                      <th scope="col" className="bg-surface-soft px-4 py-2.5 font-medium">Status</th>
                      <th scope="col" className="bg-surface-soft px-4 py-2.5 pr-5 text-right font-medium">Aksi</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginatedUsers.map((u) => {
                      const peran = peranUser(u);
                      const cabang = cabangUser(u);
                      const warna = warnaAvatar(u.username);
                      return (
                        <tr
                          key={u.id}
                          className={`border-b border-hairline/70 align-top transition-colors last:border-0 ${
                            u.is_active ? 'hover:bg-canvas/60' : 'bg-canvas/40'
                          }`}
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
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1.5">
                              {peran.map((item) => (
                                <Chip key={item.key} tone="primary" title={item.title}>{item.label}</Chip>
                              ))}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1.5">
                              {cabang.slice(0, 2).map((item) => (
                                <Chip key={item.key} title={item.title}>{item.label}</Chip>
                              ))}
                              {cabang.length > 2 && (
                                <Chip title={cabang.map((item) => item.title).join(', ')}>+{cabang.length - 2}</Chip>
                              )}
                              {cabang.length === 0 && <span className="text-xs text-body">Belum ada cabang</span>}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <span className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                              u.is_active
                                ? 'border-success/30 bg-success/5 text-success'
                                : 'border-hairline bg-surface-soft text-muted'
                            }`}>
                              <span className={`h-1.5 w-1.5 rounded-full ${u.is_active ? 'bg-success' : 'bg-muted'}`} aria-hidden="true" />
                              {u.is_active ? 'Aktif' : 'Nonaktif'}
                            </span>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex items-center justify-end gap-1">
                              <button
                                type="button"
                                onClick={() => { setEditingUser(u); setShowUserModal(true); }}
                                className="inline-flex h-8 w-8 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40"
                                title="Edit pengguna"
                                aria-label={`Edit pengguna ${u.username}`}
                              >
                                <Pencil size={15} aria-hidden="true" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleToggleStatus(u)}
                                disabled={processingId === u.id}
                                aria-label={u.is_active ? `Nonaktifkan pengguna ${u.username}` : `Aktifkan pengguna ${u.username}`}
                                title={u.is_active ? 'Nonaktifkan pengguna' : 'Aktifkan pengguna'}
                                className={`inline-flex h-8 w-8 items-center justify-center rounded-md transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50 ${
                                  u.is_active
                                    ? 'text-muted hover:bg-surface-soft hover:text-ink'
                                    : 'text-primary hover:bg-primary/5'
                                }`}
                              >
                                {processingId === u.id
                                  ? <Loader2 size={15} className="animate-spin" aria-hidden="true" />
                                  : <Power size={15} aria-hidden="true" />}
                              </button>
                              <span className="mx-0.5 h-5 w-px bg-hairline" aria-hidden="true" />
                              <button
                                type="button"
                                onClick={() => handleDeleteUser(u)}
                                disabled={processingId === u.id}
                                className="inline-flex h-8 w-8 items-center justify-center rounded-md text-muted transition-colors hover:bg-error/5 hover:text-error focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50"
                                title="Hapus pengguna"
                                aria-label={`Hapus pengguna ${u.username}`}
                              >
                                <Trash2 size={15} aria-hidden="true" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="border-t border-hairline px-4 py-3">
                <PaginationBar page={safePage} totalPages={totalPages} onChange={setPage} totalItems={filteredUsers.length} pageSize={PAGE_SIZE} />
              </div>
            </>
          )}
        </section>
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