import { useCallback, useEffect, useState, useMemo, useRef } from 'react';
import {
  ShieldCheck, Search, RefreshCw, Save, Loader2,
  EyeOff, Layers, Globe, ChevronsDown, ChevronsUp
} from 'lucide-react';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import EmptyState from './common/EmptyState';
import SkeletonTable from './common/SkeletonTable';
import RoleCard from './roles/RoleCard';
import ResourceError from './common/ResourceError';
import { ROLE_METADATA, DEPARTMENT_FILTERS } from './roles/roleConstants';

export default function RolesTab() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const requestController = useRef(null);
  const [drafts, setDrafts] = useState({});
  const [savingRole, setSavingRole] = useState(null);
  const [savingAll, setSavingAll] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [filterScope, setFilterScope] = useState('all'); // 'all' | 'own' | 'all_branches'
  const [selectedDept, setSelectedDept] = useState('all');
  const [collapsedRoles, setCollapsedRoles] = useState(new Set());

  const applyLoadedData = useCallback((data) => {
    const rows = Array.isArray(data?.items) ? data.items : [];
    setItems(rows);
    const awal = {};
    rows.forEach((r) => {
      awal[r.role] = {
        allowed_tables: Array.isArray(r.allowed_tables) ? [...r.allowed_tables] : [],
        denied_columns: Array.isArray(r.denied_columns) ? [...r.denied_columns] : [],
        allowed_branches_mode: r.allowed_branches_mode || 'own',
      };
    });
    setDrafts(awal);
  }, []);

  const muat = useCallback(async () => {
    requestController.current?.abort();
    const controller = new AbortController();
    requestController.current = controller;
    setLoading(true);
    setLoadError(false);
    try {
      const data = await api.getRoles(controller.signal);
      if (controller.signal.aborted) return;
      if (!Array.isArray(data?.items)) throw new Error('Invalid role permissions response');
      applyLoadedData(data);
      setHasLoaded(true);
    } catch {
      if (!controller.signal.aborted) setLoadError(true);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [applyLoadedData]);

  useEffect(() => {
    const controller = new AbortController();
    requestController.current = controller;
    api.getRoles(controller.signal)
      .then(data => {
        if (controller.signal.aborted) return;
        if (!Array.isArray(data?.items)) throw new Error('Invalid role permissions response');
        applyLoadedData(data);
        setHasLoaded(true);
        setLoadError(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoadError(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => {
      controller.abort();
      requestController.current?.abort();
    };
  }, [applyLoadedData]);

  const handleDraftChange = (role, key, val) => {
    setDrafts((prev) => ({
      ...prev,
      [role]: {
        ...prev[role],
        [key]: val,
      },
    }));
  };

  const handleResetRole = (role) => {
    const original = items.find((r) => r.role === role);
    if (!original) return;
    setDrafts((prev) => ({
      ...prev,
      [role]: {
        allowed_tables: [...(original.allowed_tables || [])],
        denied_columns: [...(original.denied_columns || [])],
        allowed_branches_mode: original.allowed_branches_mode || 'own',
      },
    }));
    notify.info(`Perubahan pada role '${role}' dikembalikan.`);
  };

  const handleSaveRole = async (role) => {
    const d = drafts[role];
    if (!d) return;

    if (d.allowed_tables.length === 0) {
      notify.error(`Role '${role}' harus memiliki minimal 1 tabel diizinkan.`);
      return;
    }

    setSavingRole(role);
    try {
      const payload = {
        allowed_tables: d.allowed_tables,
        denied_columns: d.denied_columns,
        allowed_branches_mode: d.allowed_branches_mode,
      };
      const hasil = await api.updateRole(role, payload);
      notify.success(`Izin role '${ROLE_METADATA[role]?.title || role}' berhasil disimpan.`);
      setItems((rows) => rows.map((r) => (r.role === role ? hasil : r)));
      setDrafts((prev) => ({
        ...prev,
        [role]: {
          allowed_tables: [...hasil.allowed_tables],
          denied_columns: [...hasil.denied_columns],
          allowed_branches_mode: hasil.allowed_branches_mode,
        },
      }));
    } catch (e) {
      notify.error(e?.response?.data?.detail || `Gagal menyimpan role '${role}'.`);
    } finally {
      setSavingRole(null);
    }
  };

  // Cek dirty state untuk semua role
  const savedSummary = useMemo(() => ({
    restrictedRoles: items.filter(item => (item.denied_columns || []).length > 0).length,
    crossBranchRoles: items.filter(item => (item.allowed_branches_mode || 'own') === 'all').length,
  }), [items]);

  const dirtyRoles = useMemo(() => {
    return items.filter((item) => {
      const d = drafts[item.role];
      if (!d) return false;

      const origTables = [...(item.allowed_tables || [])].sort();
      const currTables = [...(d.allowed_tables || [])].sort();
      if (origTables.length !== currTables.length || origTables.some((t, i) => t !== currTables[i])) {
        return true;
      }

      const origDenied = [...(item.denied_columns || [])].sort();
      const currDenied = [...(d.denied_columns || [])].sort();
      if (origDenied.length !== currDenied.length || origDenied.some((c, i) => c !== currDenied[i])) {
        return true;
      }

      if ((item.allowed_branches_mode || 'own') !== (d.allowed_branches_mode || 'own')) {
        return true;
      }

      return false;
    }).map((item) => item.role);
  }, [items, drafts]);

  const handleSaveAllDirty = async () => {
    if (dirtyRoles.length === 0) return;
    setSavingAll(true);
    let successCount = 0;

    try {
      for (const role of dirtyRoles) {
        const d = drafts[role];
        if (!d) continue;

        if (d.allowed_tables.length === 0) {
          notify.warning(`Role '${role}' dilewati karena tabel diizinkan tidak boleh kosong.`);
          continue;
        }

        try {
          const payload = {
            allowed_tables: d.allowed_tables,
            denied_columns: d.denied_columns,
            allowed_branches_mode: d.allowed_branches_mode,
          };
          const hasil = await api.updateRole(role, payload);
          setItems((rows) => rows.map((r) => (r.role === role ? hasil : r)));
          setDrafts((prev) => ({
            ...prev,
            [role]: {
              allowed_tables: [...hasil.allowed_tables],
              denied_columns: [...hasil.denied_columns],
              allowed_branches_mode: hasil.allowed_branches_mode,
            },
          }));
          successCount += 1;
        } catch (e) {
          notify.error(`Gagal menyimpan role '${role}': ${e?.response?.data?.detail || e.message}`);
        }
      }

      if (successCount > 0) {
        notify.success(`${successCount} role berhasil disimpan sekaligus.`);
      }
    } finally {
      setSavingAll(false);
    }
  };

  // Filter daftar role berdasarkan pencarian, departemen, dan scope cabang
  const filteredRoles = useMemo(() => {
    const term = searchTerm.toLowerCase().trim();
    return items.filter((r) => {
      const meta = ROLE_METADATA[r.role] || {};

      // Filter Departemen
      if (selectedDept !== 'all' && meta.department !== selectedDept) {
        return false;
      }

      // Filter Pencarian
      const matchSearch =
        !term ||
        r.role.toLowerCase().includes(term) ||
        (meta.title && meta.title.toLowerCase().includes(term)) ||
        (meta.category && meta.category.toLowerCase().includes(term)) ||
        (r.allowed_tables || []).some((t) => t.toLowerCase().includes(term));

      // Filter Scope
      const d = drafts[r.role] || r;
      let matchScope = true;
      const scopeMode = d.allowed_branches_mode || 'own';
      if (filterScope === 'own') matchScope = scopeMode === 'own';
      if (filterScope === 'all_branches') matchScope = scopeMode === 'all';

      return matchSearch && matchScope;
    });
  }, [items, drafts, searchTerm, selectedDept, filterScope]);

  // Expand / Collapse All
  const handleToggleExpand = (role) => {
    setCollapsedRoles((prev) => {
      const next = new Set(prev);
      if (next.has(role)) {
        next.delete(role);
      } else {
        next.add(role);
      }
      return next;
    });
  };

  const handleExpandAll = () => {
    setCollapsedRoles((prev) => {
      const next = new Set(prev);
      filteredRoles.forEach((r) => next.delete(r.role));
      return next;
    });
  };

  const handleCollapseAll = () => {
    setCollapsedRoles((prev) => {
      const next = new Set(prev);
      filteredRoles.forEach((r) => next.add(r.role));
      return next;
    });
  };

  const isAllCollapsed = filteredRoles.length > 0 && filteredRoles.every((r) => collapsedRoles.has(r.role));

  return (
    <div className="space-y-5">
      {loadError && <ResourceError title="Gagal memuat izin role" stale={hasLoaded} onRetry={muat} busy={loading} />}
      {/* 1. Header Card with Editorial Polish */}
      <div className="bg-white border border-hairline rounded-xl p-6 shadow-xs relative overflow-hidden">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="space-y-1.5 max-w-2xl">
            <div className="flex items-center gap-2">
              <span className="p-1.5 rounded-lg bg-primary/10 text-primary">
                <ShieldCheck size={18} aria-hidden="true" />
              </span>
              <h3 className="font-serif text-xl text-ink font-semibold tracking-tight">
                Matriks Izin Role Bisnis (RBAC Fase C)
              </h3>
            </div>
            <p className="text-xs text-muted leading-relaxed text-pretty">
              Kontrol presisi atas tabel database yang diizinkan untuk dianalisis oleh AI, perlindungan kolom sensitif (HPP, PII Pelanggan), serta isolasi cakupan analitik per 7 role bisnis dealership. Perubahan langsung aktif untuk pertanyaan chat berikutnya.
            </p>
          </div>

          {/* Quick Stats Badges */}
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <div className="px-3 py-2 rounded-lg bg-surface-soft border border-hairline flex items-center gap-2 text-xs">
              <Layers size={15} className="text-primary" aria-hidden="true" />
              <div>
                <span className="font-semibold text-ink font-mono tabular-nums">{hasLoaded ? items.length : '—'}</span>
                <span className="text-muted ml-1">Role terdaftar</span>
              </div>
            </div>

            <div className="px-3 py-2 rounded-lg bg-surface-soft border border-hairline flex items-center gap-2 text-xs">
              <EyeOff size={15} className="text-accent-amber" aria-hidden="true" />
              <div>
                <span className="font-semibold text-ink font-mono tabular-nums">{hasLoaded ? savedSummary.restrictedRoles : '—'}</span>
                <span className="text-muted ml-1">role dengan batasan kolom</span>
              </div>
            </div>

            <div className="px-3 py-2 rounded-lg bg-surface-soft border border-hairline flex items-center gap-2 text-xs">
              <Globe size={15} className="text-accent-teal" aria-hidden="true" />
              <div>
                <span className="font-semibold text-ink font-mono tabular-nums">{hasLoaded ? savedSummary.crossBranchRoles : '—'}</span>
                <span className="text-muted ml-1">role dengan akses semua cabang</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 2. Department Filter Tabs */}
      <div className="flex items-center gap-1.5 p-1 rounded-md bg-surface-soft border border-hairline overflow-x-auto text-xs w-fit max-w-full">
        {DEPARTMENT_FILTERS.map((dept) => {
          const isCurrent = selectedDept === dept.id;
          return (
            <button
              key={dept.id}
              type="button"
              onClick={() => setSelectedDept(dept.id)}
              className={`px-3 py-1.5 rounded font-medium whitespace-nowrap transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                isCurrent
                  ? 'bg-primary text-white shadow-sm'
                  : 'text-muted hover:text-ink'
              }`}
            >
              {dept.label}
            </button>
          );
        })}
      </div>

      {/* 3. Toolbar & Controls */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="flex flex-col items-stretch gap-2 flex-1 max-w-lg lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
            <input
              id="role-search"
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Cari role bisnis atau tabel…"
              aria-label="Cari role bisnis atau tabel"
              className="min-h-11 w-full pl-9 pr-4 py-2 bg-canvas border border-hairline rounded-lg text-xs text-ink placeholder:text-muted/60 focus:outline-none focus:border-primary focus:ring-2 focus:ring-primary/30 transition-colors shadow-2xs"
            />
          </div>

          <select
            value={filterScope}
            onChange={(e) => setFilterScope(e.target.value)}
            aria-label="Filter cakupan cabang"
            className="min-h-11 w-full px-3 bg-canvas border border-hairline rounded-lg text-xs text-ink focus:outline-none focus:border-primary focus:ring-2 focus:ring-primary/30 shadow-2xs cursor-pointer lg:h-9 lg:min-h-0 lg:w-auto"
          >
            <option value="all">Semua Cakupan Cabang</option>
            <option value="own">Cabang Sendiri Saja</option>
            <option value="all_branches">Konsolidasi Semua Cabang</option>
          </select>
        </div>

        {/* Action Controls, Expand/Collapse & Batch Save */}
        <div className="flex items-center gap-2 self-end sm:self-auto">
          {filteredRoles.length > 0 && (
            <button
              type="button"
              onClick={isAllCollapsed ? handleExpandAll : handleCollapseAll}
              title={isAllCollapsed ? 'Bentangkan semua kartu role' : 'Ciutkan semua kartu role'}
              className="px-3 py-2 rounded-lg bg-white border border-hairline text-xs font-medium text-muted hover:text-ink hover:bg-surface-soft transition-colors cursor-pointer flex items-center gap-1.5 shadow-xs focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
            >
              {isAllCollapsed ? (
                <>
                  <ChevronsDown size={14} aria-hidden="true" />
                  <span>Bentangkan Semua</span>
                </>
              ) : (
                <>
                  <ChevronsUp size={14} aria-hidden="true" />
                  <span>Ciutkan Semua</span>
                </>
              )}
            </button>
          )}

          <button
            type="button"
            onClick={muat}
            disabled={loading}
            title="Muat ulang izin"
            className="p-2 rounded-lg bg-white border border-hairline text-muted hover:text-ink hover:bg-surface-soft transition-colors cursor-pointer disabled:opacity-50 shadow-xs focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
            aria-label="Segarkan data role"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} aria-hidden="true" />
          </button>

          {dirtyRoles.length > 0 && (
            <button
              type="button"
              onClick={handleSaveAllDirty}
              disabled={savingAll}
              className="px-4 py-2 rounded-lg text-xs font-medium text-white bg-primary hover:bg-primary-active transition-colors shadow-xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50 focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
            >
              {savingAll ? (
                <>
                  <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                  <span>Menyimpan Semua…</span>
                </>
              ) : (
                <>
                  <Save size={14} aria-hidden="true" />
                  <span>
                    Simpan Semua Perubahan (<span className="font-mono tabular-nums">{dirtyRoles.length}</span>)
                  </span>
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* Dirty Warning Notification Banner */}
      {dirtyRoles.length > 0 && (
        <div className="px-4 py-2.5 rounded-xl bg-surface-card border border-hairline text-ink text-xs flex items-center justify-between shadow-xs animate-fade-in">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-primary animate-ping shrink-0" aria-hidden="true" />
            <span>
              Ada <strong className="font-mono tabular-nums">{dirtyRoles.length} role</strong> dengan perubahan izin yang belum disimpan ke database.
            </span>
          </div>
          <button
            type="button"
            onClick={handleSaveAllDirty}
            disabled={savingAll}
            className="font-medium text-primary hover:text-primary-active hover:underline ml-4 whitespace-nowrap cursor-pointer"
          >
            Simpan Sekarang →
          </button>
        </div>
      )}

      {/* 4. Role Cards Content List */}
      {!hasLoaded && loading ? (
        <SkeletonTable />
      ) : !hasLoaded && loadError ? null : items.length === 0 ? (
        <div className="bg-white border border-hairline rounded-xl p-8 text-center">
          <EmptyState
            icon={ShieldCheck}
            title="Belum ada konfigurasi izin role"
            description="Server belum mengembalikan konfigurasi role bisnis. Periksa inisialisasi izin, lalu muat ulang."
          />
          <button type="button" onClick={muat} disabled={loading} className="mt-4 min-h-11 rounded-md border border-hairline px-4 py-2 text-sm font-medium text-ink hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">Muat ulang izin</button>
        </div>
      ) : filteredRoles.length === 0 ? (
        <div className="bg-white border border-hairline rounded-xl p-8 text-center text-xs text-muted">
          Tidak ada role bisnis yang cocok dengan filter yang dipilih.
        </div>
      ) : (
        <div className="space-y-4">
          {filteredRoles.map((r) => (
            <RoleCard
              key={r.role}
              roleData={r}
              draft={drafts[r.role]}
              onDraftChange={handleDraftChange}
              onSave={handleSaveRole}
              onReset={handleResetRole}
              isSaving={savingRole === r.role || savingAll}
              allRoles={items}
              isExpanded={!collapsedRoles.has(r.role)}
              onToggleExpand={handleToggleExpand}
            />
          ))}
        </div>
      )}
    </div>
  );
}
