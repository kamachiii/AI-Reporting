import { useState, useEffect, useMemo, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import {
  Plus, Search, Loader2, Trash2, Pencil,
  ToggleRight, ToggleLeft, X, Users, ShieldCheck
} from 'lucide-react';
import PaginationBar from './common/PaginationBar';
import EmptyState from './common/EmptyState';
import ConfirmationDialog from './common/ConfirmationDialog';
import SkeletonTable from './common/SkeletonTable';
import SortIcon from './common/SortIcon';
import UserModal from './users/UserModal';
import RolesTab from './RolesTab';
import { ROLE_METADATA } from './roles/roleConstants';
import useDebounce from '../../hooks/useDebounce';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';

const PAGE_SIZE = 10;

const SUB_TABS = [
  { id: 'users', label: 'Akun Pengguna', icon: Users },
  { id: 'roles', label: 'Izin Role Bisnis (RBAC)', icon: ShieldCheck },
];

export default function UsersTab() {
  const [searchParams, setSearchParams] = useSearchParams();
  const activeSubTab = searchParams.get('subtab') === 'roles' ? 'roles' : 'users';

  const handleSubTabChange = (tab) => {
    setSearchTerm('');
    setPage(1);
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (tab === 'roles') {
        next.set('subtab', 'roles');
      } else {
        next.delete('subtab');
      }
      return next;
    }, { replace: true });
  };
  const [users, setUsers] = useState([]);
  const [branches, setBranches] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 300);
  const [page, setPage] = useState(1);
  const [prevSearch, setPrevSearch] = useState(debouncedSearch);

  if (prevSearch !== debouncedSearch) {
    setPrevSearch(debouncedSearch);
    setPage(1);
  }

  const [showUserModal, setShowUserModal] = useState(false);
  const [editingUser, setEditingUser] = useState(null);
  const [saving, setSaving] = useState(false);
  const [processingId, setProcessingId] = useState(null);
  const [confirmState, setConfirmState] = useState(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [usersData, branchesData] = await Promise.all([
        api.getUsers(),
        api.getBranches(),
      ]);
      setUsers(usersData || []);
      setBranches(branchesData || []);
    } catch {
      notify.error('Gagal memuat data user');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([api.getUsers(), api.getBranches()])
      .then(([usersData, branchesData]) => {
        if (!active) return;
        setUsers(usersData || []);
        setBranches(branchesData || []);
      })
      .catch(() => {
        if (!active) return;
        notify.error('Gagal memuat data user');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  // Esc menutup modal/dialog; "/" fokus pencarian
  useAdminShortcuts({
    onEscape: () => {
      if (confirmState) setConfirmState(null);
      else if (showUserModal) setShowUserModal(false);
    },
    isBusy: !!processingId || saving,
    searchInputId: activeSubTab === 'users' ? 'user-search' : 'role-search',
  });

  const filteredUsers = useMemo(() => {
    if (!debouncedSearch) return users;
    const lower = debouncedSearch.toLowerCase();
    return users.filter((u) =>
      (u.username || '').toLowerCase().includes(lower) ||
      (u.email || '').toLowerCase().includes(lower) ||
      (u.role || '').toLowerCase().includes(lower) ||
      (u.branches || []).some((b) => (b || '').toLowerCase().includes(lower))
    );
  }, [users, debouncedSearch]);

  const [sortConfig, setSortConfig] = useState({ key: 'username', direction: 'asc' });

  const handleSort = (key) => {
    let direction = 'asc';
    if (sortConfig.key === key && sortConfig.direction === 'asc') direction = 'desc';
    setSortConfig({ key, direction });
  };

  const sortedUsers = useMemo(() => {
    const sorted = [...filteredUsers];
    return sorted.sort((a, b) => {
      let aVal = a[sortConfig.key] ?? '';
      let bVal = b[sortConfig.key] ?? '';

      if (sortConfig.key === 'is_active') {
        const av = a.is_active ? 1 : 0;
        const bv = b.is_active ? 1 : 0;
        return sortConfig.direction === 'asc' ? av - bv : bv - av;
      }
      if (sortConfig.key === 'branches') {
        const av = (a.branches || []).length;
        const bv = (b.branches || []).length;
        return sortConfig.direction === 'asc' ? av - bv : bv - av;
      }

      if (typeof aVal === 'string') aVal = aVal.toLowerCase();
      if (typeof bVal === 'string') bVal = bVal.toLowerCase();

      if (aVal < bVal) return sortConfig.direction === 'asc' ? -1 : 1;
      if (aVal > bVal) return sortConfig.direction === 'asc' ? 1 : -1;
      return 0;
    });
  }, [filteredUsers, sortConfig]);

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

  return (
    <div className="space-y-6">
      {/* Sub-tab Navigasi Standar Admin (Seragam dengan KnowledgeBaseTab & AuditLogTab) */}
      <div className="flex items-center gap-2">
        <div className="flex items-center bg-surface-soft p-0.5 rounded-lg border border-hairline overflow-x-auto max-w-full">
          {SUB_TABS.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeSubTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => handleSubTabChange(tab.id)}
                aria-current={isActive ? 'page' : undefined}
                className={`flex shrink-0 items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                  isActive
                    ? 'bg-primary text-on-primary shadow-xs'
                    : 'text-muted hover:text-ink'
                }`}
              >
                <Icon size={14} aria-hidden="true" />
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {activeSubTab === 'roles' ? (
        <RolesTab />
      ) : loading ? (
        <SkeletonTable rows={4} columns={4} />
      ) : (
        <>
          {/* Toolbar Akun Pengguna: search di kiri, aksi di kanan */}
          <div className="flex items-center justify-between gap-4 flex-wrap">
            <div className="relative w-full sm:w-64">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={16} aria-hidden="true" />
              <input
                id="user-search"
                type="text"
                placeholder="Cari username, email, role…  ( / )"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-9 pr-8 py-2 border border-hairline rounded-md bg-canvas text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
              />
              {searchTerm && (
                <button
                  type="button"
                  onClick={() => setSearchTerm('')}
                  aria-label="Bersihkan pencarian"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink cursor-pointer"
                >
                  <X size={14} aria-hidden="true" />
                </button>
              )}
            </div>

            <button
              type="button"
              onClick={() => { setEditingUser(null); setShowUserModal(true); }}
              className="flex items-center gap-2 px-3.5 py-2 bg-primary text-white rounded-md text-xs font-medium hover:bg-primary-active whitespace-nowrap cursor-pointer shadow-xs transition-colors"
            >
              <Plus size={14} aria-hidden="true" /> Tambah User
            </button>
          </div>

      {filteredUsers.length === 0 ? (
        <EmptyState
          variant="box"
          title={users.length === 0 ? 'Belum ada user terdaftar' : 'Tidak ada hasil pencarian'}
          description={
            users.length === 0
              ? 'Klik "Tambah User" untuk membuat akun pertama.'
              : 'Coba gunakan kata kunci lain.'
          }
        />
      ) : (
        <div className="bg-white rounded-xl border border-hairline overflow-hidden shadow-sm">
          <div className="overflow-auto max-h-[420px]">
            <table className="w-full text-left">
              <thead className="bg-surface-soft text-sm text-muted sticky top-0 z-10">
                <tr>
                  <th className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('username')}>
                    Username <SortIcon columnKey="username" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('email')}>
                    Email <SortIcon columnKey="email" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 w-28 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('role')}>
                    Role <SortIcon columnKey="role" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('branches')}>
                    Akses Cabang <SortIcon columnKey="branches" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 w-32 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('is_active')}>
                    Status <SortIcon columnKey="is_active" sortConfig={sortConfig} />
                  </th>
                  <th className="p-3 w-24 text-center">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {paginatedUsers.map((u, idx) => (
                  <motion.tr
                    key={u.id}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: Math.min(idx * 0.03, 0.3) }}
                    className="hover:bg-surface-soft/50 transition-colors"
                  >
                    <td className="p-3 font-medium text-sm">{u.username}</td>
                    <td className="p-3 text-body text-sm">{u.email || '-'}</td>
                    <td className="p-3">
                      {(() => {
                        const meta = ROLE_METADATA[u.role];
                        const label = meta?.title || (u.role === 'admin' ? 'Administrator' : u.role === 'user' ? 'Staff / User' : u.role);
                        const badgeStyle = u.role === 'admin' || u.role === 'direksi'
                          ? 'bg-primary/10 text-primary border border-primary/20'
                          : 'bg-surface-soft text-body-strong border border-hairline';
                        return (
                          <span className={`text-xs font-medium px-2.5 py-0.5 rounded-full ${badgeStyle}`}>
                            {label}
                          </span>
                        );
                      })()}
                    </td>
                    <td className="p-3">
                      {(u.branches || []).length === 0 ? (
                        <span className="text-muted text-xs italic">belum ada</span>
                      ) : (
                        <div className="flex flex-wrap gap-1 max-w-xs">
                          {u.branches.map((b) => (
                            <span key={b} className="text-xs bg-surface-soft text-body px-1.5 py-0.5 rounded-md">{b}</span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="p-3">
                      <button
                        onClick={() => handleToggleStatus(u)}
                        disabled={processingId === u.id}
                        className="flex items-center gap-1 text-xs font-medium hover:opacity-80 disabled:opacity-50"
                      >
                        {processingId === u.id ? (
                          <Loader2 size={15} className="animate-spin" />
                        ) : u.is_active ? (
                          <><ToggleRight size={17} className="text-success" /> Aktif</>
                        ) : (
                          <><ToggleLeft size={17} className="text-error" /> Nonaktif</>
                        )}
                      </button>
                    </td>
                    <td className="p-3 flex gap-2">
                      <button
                        onClick={() => { setEditingUser(u); setShowUserModal(true); }}
                        className="text-muted hover:text-ink transition-colors" title="Edit"
                      >
                        <Pencil size={16} />
                      </button>
                      <button
                        onClick={() => handleDeleteUser(u)}
                        disabled={processingId === u.id}
                        className="text-muted hover:text-error transition-colors disabled:opacity-50" title="Hapus"
                      >
                        <Trash2 size={16} />
                      </button>
                    </td>
                  </motion.tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationBar page={safePage} totalPages={totalPages} onChange={setPage} totalItems={filteredUsers.length} pageSize={PAGE_SIZE} />
        </div>
      )}
        </>
      )}

      {/* Modal create/edit */}
      {showUserModal && (
        <UserModal
          key={editingUser?.id || 'new'}
          isOpen={showUserModal}
          onClose={() => { setShowUserModal(false); setEditingUser(null); }}
          onSave={handleSaveUser}
          user={editingUser}
          branches={branches}
          isSaving={saving}
        />
      )}

      {/* Confirm dialog */}
      {confirmState && (
        <ConfirmationDialog
          key="userConfirm"
          isOpen={!!confirmState}
          onClose={() => setConfirmState(null)}
          onConfirm={confirmState.onConfirm}
          title={confirmState.title}
          message={confirmState.message}
          isLoading={!!processingId}
        />
      )}
    </div>
  );
}
