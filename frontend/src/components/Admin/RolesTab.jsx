import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Search, ShieldCheck, Database, Loader2, RefreshCw, Save, Check, AlertTriangle } from 'lucide-react';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import RoleCard from './roles/RoleCard';
import RoleCreateModal from './roles/RoleCreateModal';
import ResourceError from './common/ResourceError';

const EMPTY = [];

export default function RolesTab() {
  const navigate = useNavigate();
  const [roles, setRoles] = useState(EMPTY);
  const [sources, setSources] = useState(EMPTY);
  const [selectedRole, setSelectedRole] = useState('');
  const [selectedSource, setSelectedSource] = useState('');
  const [sourceMappings, setSourceMappings] = useState(EMPTY);
  const [sourceData, setSourceData] = useState(null);
  const [sourceMappingRole, setSourceMappingRole] = useState('');
  const [detailKey, setDetailKey] = useState('');
  const [roleDrafts, setRoleDrafts] = useState({});
  const [permissionMode, setPermissionMode] = useState('unrestricted');
  const [allowedTables, setAllowedTables] = useState(EMPTY);
  const [deniedTables, setDeniedTables] = useState(EMPTY);
  const [deniedColumns, setDeniedColumns] = useState(EMPTY);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [search, setSearch] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [tableSearch, setTableSearch] = useState('');
  const [tablePage, setTablePage] = useState(0);
  const [reviewMapping, setReviewMapping] = useState(false);

  const selected = roles.find((role) => role.role === selectedRole) || null;
  const customRole = selected?.requires_source_mapping === true;

  const loadDirectory = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [roleResponse, sourceResponse] = await Promise.all([
        api.getRoles(), api.getRoleSources(),
      ]);
      const nextRoles = Array.isArray(roleResponse?.items) ? roleResponse.items : [];
      const nextSources = Array.isArray(sourceResponse?.items) ? sourceResponse.items : [];
      setRoles(nextRoles);
      setRoleDrafts(Object.fromEntries(nextRoles.map((role) => [role.role, {
        permission_mode: role.permission_mode || 'allow',
        allowed_tables: [...(role.allowed_tables || [])],
        denied_tables: [...(role.denied_tables || [])],
        denied_columns: [...(role.denied_columns || [])],
        allowed_branches_mode: role.allowed_branches_mode || 'own',
      }])));
      setSources(nextSources);
      setSelectedRole((current) => nextRoles.some((role) => role.role === current)
        ? current : nextRoles[0]?.role || '');
      setSelectedSource((current) => nextSources.some((source) => String(source.id) === String(current))
        ? current : nextSources[0] ? String(nextSources[0].id) : '');
    } catch (error) {
      setLoadError(error?.response?.status === 500
        ? 'Backend gagal membaca registry role. Periksa log backend dan pastikan koneksi mengarah ke database core yang benar serta migrasi role terbaru sudah diterapkan.'
        : error?.response?.data?.detail || 'Daftar role dan sumber database gagal dimuat.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const task = Promise.resolve().then(loadDirectory);
    return () => { task.catch(() => {}); };
  }, [loadDirectory]);

  useEffect(() => {
    if (!customRole) return undefined;
    const controller = new AbortController();
    api.getRoleSourceMappings(selectedRole, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) {
          setSourceMappings(Array.isArray(response?.items) ? response.items : []);
          setSourceMappingRole(selectedRole);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setSourceMappings(EMPTY);
      });
    return () => controller.abort();
  }, [customRole, selectedRole]);

  useEffect(() => {
    if (!customRole || !selectedSource) return undefined;
    const controller = new AbortController();
    const requestKey = `${selectedRole}:${selectedSource}`;
    Promise.resolve().then(() => {
      if (!controller.signal.aborted) {
        setDetailKey(requestKey);
        setDetailLoading(true);
      }
      return api.getRoleSource(selectedRole, selectedSource, controller.signal);
    })
      .then((response) => {
        if (controller.signal.aborted) return;
        setSourceData({ ...response, requestKey });
        setPermissionMode(response.permission_mode || 'unrestricted');
        setAllowedTables(response.allowed_tables || EMPTY);
        setDeniedTables(response.denied_tables || EMPTY);
        setDeniedColumns(response.denied_columns || EMPTY);
      })
      .catch((error) => {
        if (!controller.signal.aborted) {
          setSourceData({ requestKey, error: error?.response?.data?.detail || 'Skema dan izin sumber gagal dimuat.' });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setDetailLoading(false);
      });
    return () => controller.abort();
  }, [customRole, selectedRole, selectedSource]);

  const visibleRoles = useMemo(() => {
    const term = search.trim().toLocaleLowerCase('id-ID');
    if (!term) return roles;
    return roles.filter((role) => `${role.label} ${role.description || ''} ${role.role} ${role.allowed_tables?.join(' ') || ''}`
      .toLocaleLowerCase('id-ID').includes(term));
  }, [roles, search]);

  const handleCreateRole = async (payload) => {
    const created = await api.createRole(payload);
    await loadDirectory();
    setSelectedRole(created.role);
    setShowCreate(false);
    notify.success('Role dibuat dengan akses semua tabel. Tambahkan batasan jika diperlukan.');
  };

  const adaSumberKategori = sources.some((source) => source.mode === 'kategori');
  const sourceKey = `${selectedRole}:${selectedSource}`;
  const sumberKategori = sourceData?.requestKey === sourceKey && sourceData?.mode === 'kategori';
  const canSaveMapping = Boolean(selected && selectedSource)
    && (sumberKategori || permissionMode !== 'allow' || allowedTables.length > 0);

  const handleSaveMapping = async () => {
    if (!canSaveMapping) return;
    setSaving(true);
    try {
      await api.updateRoleSource(selected.role, selectedSource, {
        permission_mode: sumberKategori ? 'unrestricted' : permissionMode,
        allowed_tables: sumberKategori ? [] : (permissionMode === 'allow' ? allowedTables : []),
        denied_tables: sumberKategori ? [] : (permissionMode === 'deny' ? deniedTables : []),
        denied_columns: deniedColumns,
      });
      const [mappingResponse, detailResponse] = await Promise.all([
        api.getRoleSourceMappings(selected.role),
        api.getRoleSource(selected.role, selectedSource),
      ]);
      setSourceMappings(mappingResponse?.items || EMPTY);
      setSourceMappingRole(selected.role);
      setSourceData({ ...detailResponse, requestKey: `${selected.role}:${selectedSource}` });
      setPermissionMode(detailResponse.permission_mode || 'unrestricted');
      setAllowedTables(detailResponse.allowed_tables || EMPTY);
      setDeniedTables(detailResponse.denied_tables || EMPTY);
      setDeniedColumns(detailResponse.denied_columns || EMPTY);
      setReviewMapping(false);
      notify.success(sumberKategori ? 'Kolom terlarang tersimpan.' : 'Izin database tersimpan.');
    } catch (error) {
      notify.error(error?.response?.data?.detail || 'Izin database gagal disimpan.');
    } finally {
      setSaving(false);
    }
  };

  const toggleTable = (tableName) => {
    if (allowedTables.includes(tableName)) {
      setAllowedTables((current) => current.filter((name) => name !== tableName));
      setDeniedColumns((columns) => columns.filter((column) => !column.startsWith(`${tableName}.`)));
      return;
    }
    setAllowedTables((current) => [...current, tableName]);
  };

  const filteredTables = useMemo(() => {
    const term = tableSearch.trim().toLocaleLowerCase('id-ID');
    const catalog = sourceData?.requestKey === `${selectedRole}:${selectedSource}`
      ? sourceData.source?.tables || EMPTY : EMPTY;
    return term ? catalog.filter((table) => table.name.toLocaleLowerCase('id-ID').includes(term)) : catalog;
  }, [sourceData, selectedRole, selectedSource, tableSearch]);
  const tablesPerPage = 40;
  const visibleTables = filteredTables.slice(tablePage * tablesPerPage, (tablePage + 1) * tablesPerPage);

  const toggleDeniedColumn = (tableName, columnName) => {
    const value = `${tableName}.${columnName}`;
    setDeniedColumns((current) => current.includes(value)
      ? current.filter((item) => item !== value)
      : [...current, value]);
  };

  return (
    <div className="space-y-5 text-ink">
      {loadError && <ResourceError
        title="Daftar izin role tidak tersedia"
        description={loadError}
        onRetry={loadDirectory}
        busy={loading}
      />}

      <header className="flex flex-col gap-4 border-b border-hairline pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="max-w-2xl">
          <p className="mb-2 text-xs font-medium text-primary-active">AKSES DATA</p>
          <h2 className="font-serif text-2xl leading-tight text-ink">Role dan cakupan data</h2>
          <p className="mt-2 text-sm leading-relaxed text-body">
            Pilih role untuk mengatur cakupan cabang dan kolom sensitif. Akses tabel per database diatur di Role Perusahaan untuk sumber yang sudah memakai kategori; sumber bermode lama masih memakai daftar tabel di sini.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={loadDirectory} disabled={loading}
            className="inline-flex min-h-11 items-center gap-2 rounded-md border border-hairline bg-white px-3 text-sm text-body hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">
            <RefreshCw size={15} aria-hidden="true" className={loading ? 'animate-spin' : ''} />
            Muat ulang
          </button>
          <button type="button" onClick={() => setShowCreate(true)} disabled={Boolean(loadError)}
            title={loadError ? 'Registry role belum tersedia' : 'Tambah role'}
            className="inline-flex min-h-11 items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-white hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50">
            <Plus size={16} aria-hidden="true" /> Tambah role
          </button>
        </div>
      </header>

      {showCreate && (
        <RoleCreateModal
          onClose={() => setShowCreate(false)}
          onCreate={handleCreateRole}
        />
      )}

      {loading && !roles.length ? (
        <div role="status" className="flex min-h-40 items-center justify-center gap-3 text-sm text-body">
          <Loader2 size={18} className="animate-spin" aria-hidden="true" /> Memuat role dan sumber database…
        </div>
      ) : loadError && !roles.length ? (
        <div className="rounded-md border border-hairline bg-canvas p-5 text-sm text-body">
          Daftar role belum tersedia. Perbaiki status backend lalu pilih “Muat ulang”.
        </div>
      ) : (
        <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(220px,0.7fr)_minmax(0,1.7fr)]">
          <aside className="min-w-0 border-b border-hairline pb-4 lg:border-b-0 lg:border-r lg:pr-5">
            <label className="block text-sm font-medium text-ink" htmlFor="role-list-search">Cari role</label>
            <div className="relative mt-2">
              <Search size={15} aria-hidden="true" className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
              <input id="role-list-search" type="search" value={search} onChange={(event) => setSearch(event.target.value)}
                className="min-h-11 w-full rounded-md border border-hairline bg-white pl-9 pr-3 text-sm focus-visible:ring-2 focus-visible:ring-primary/40"
                placeholder="Nama atau ID role" />
            </div>
            <p className="mb-2 mt-4 text-xs text-muted">{visibleRoles.length} role terdaftar</p>
            <ul className="space-y-1" aria-label="Daftar role">
              {visibleRoles.map((role) => {
                const active = selectedRole === role.role;
                const mappedSources = sourceMappingRole === role.role
                  ? sourceMappings.filter((source) => source.is_mapped).length : 0;
                const ready = role.requires_source_mapping
                  ? mappedSources === sources.length && sources.length > 0
                  : role.allowed_tables?.length > 0;
                return (
                  <li key={role.role}>
                    <button type="button" onClick={() => setSelectedRole(role.role)} aria-current={active ? 'true' : undefined}
                      className={`w-full rounded-md border px-3 py-3 text-left focus-visible:ring-2 focus-visible:ring-primary/40 ${active ? 'border-primary/50 bg-surface-soft' : 'border-transparent hover:bg-canvas'}`}>
                      <span className="block truncate text-sm font-medium text-ink">{role.label || role.role}</span>
                      <span className="mt-1 block truncate font-mono text-xs text-muted">{role.role}</span>
                      <span className="mt-2 flex items-center gap-1.5 text-xs text-body">
                        <span className={`h-2 w-2 rounded-full ${ready ? 'bg-success' : 'bg-warning'}`} aria-hidden="true" />
                        {role.requires_source_mapping
                          ? (mappedSources === 0 ? 'Akses semua tabel secara default' : `${mappedSources}/${sources.length} database punya aturan khusus`)
                          : 'Konfigurasi bawaan'}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
            {!visibleRoles.length && <p className="py-6 text-sm text-muted">Tidak ada role yang cocok.</p>}
          </aside>

          <main className="min-w-0">
            {!selected ? (
              <section className="rounded-md border border-dashed border-hairline p-8 text-center">
                <ShieldCheck size={22} aria-hidden="true" className="mx-auto text-muted" />
                <h3 className="mt-3 font-serif text-lg text-ink">Pilih role</h3>
                <p className="mt-1 text-sm text-body">Pilih role dari daftar atau buat role baru untuk memulai.</p>
              </section>
            ) : !customRole ? (
            <section className="space-y-3">
                <div>
                  <h3 className="font-serif text-xl text-ink">{selected.label || selected.role}</h3>
                  <p className="mt-1 text-sm text-body">Role ini memakai konfigurasi bawaan yang sudah tersedia.</p>
                </div>
                {adaSumberKategori && (
                  <div className="rounded-md border border-hairline bg-surface-soft p-3 text-xs leading-relaxed text-body">
                    Sebagian database sudah memakai mode kategori. Daftar tabel di bawah hanya berlaku untuk database bermode lama;
                    untuk database bermode kategori, akses tabel diatur di {' '}
                    <button type="button" onClick={() => navigate('/admin/role-perusahaan')}
                      className="text-primary-active underline-offset-2 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">
                      Role Perusahaan
                    </button>.
                  </div>
                )}
                <RoleCard roleData={selected} draft={roleDrafts[selected.role] || selected} allRoles={roles}
                  onDraftChange={(role, key, value) => setRoleDrafts((current) => ({
                    ...current, [role]: { ...current[role], [key]: value },
                  }))}
                  onSave={async (role) => {
                    setSaving(true);
                    try {
                      const result = await api.updateRole(role, roleDrafts[role]);
                      setRoles((items) => items.map((item) => item.role === role ? { ...item, ...result } : item));
                      setRoleDrafts((current) => ({ ...current, [role]: {
                        permission_mode: result.permission_mode || 'allow',
                        allowed_tables: [...(result.allowed_tables || [])],
                        denied_tables: [...(result.denied_tables || [])],
                        denied_columns: [...(result.denied_columns || [])],
                        allowed_branches_mode: result.allowed_branches_mode,
                      } }));
                      notify.success('Izin role tersimpan.');
                    } catch (error) {
                      notify.error(error?.response?.data?.detail || 'Izin role gagal disimpan.');
                    } finally {
                      setSaving(false);
                    }
                  }}
                  onReset={() => loadDirectory()} isSaving={saving} />
              </section>
            ) : (
              <section className="space-y-5">
                <div className="border-b border-hairline pb-4">
                  <p className="text-xs font-medium text-primary-active">PEMETAAN PER SUMBER</p>
                  <h3 className="mt-1 font-serif text-xl text-ink">{selected.label || selected.role}</h3>
                  {selected.description && <p className="mt-1 text-sm text-body">{selected.description}</p>}
                  <p className="mt-1 text-sm leading-relaxed text-body">{sumberKategori
                    ? 'Tabel untuk sumber ini diatur lewat kategori di Role Perusahaan. Di layar ini hanya kolom yang selalu disembunyikan.'
                    : 'Aturan tabel disimpan per database. Jika belum ada aturan, role dapat mengakses semua tabel pada database itu.'}</p>
                </div>

                {sources.length === 0 ? (
                  <div className="rounded-md border border-hairline bg-canvas p-4 text-sm text-body">
                    Belum ada koneksi database aktif di registry. Tambahkan atau aktifkan sumber database terlebih dahulu.
                  </div>
                ) : (
                  <>
                    <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
                      <label className="block text-sm font-medium text-ink" htmlFor="role-source-select">
                        Database sumber
                        <select id="role-source-select" value={selectedSource} onChange={(event) => { setReviewMapping(false); setTableSearch(''); setTablePage(0); setSelectedSource(event.target.value); }}
                          className="mt-1 min-h-11 w-full rounded-md border border-hairline bg-white px-3 text-sm focus-visible:ring-2 focus-visible:ring-primary/40">
                          {sources.map((source) => <option key={source.id} value={source.id}>{source.name} · {source.db_name}</option>)}
                        </select>
                      </label>
                      <p className="text-sm text-body" aria-live="polite">
                        {sourceMappingRole === selectedRole && sourceMappings.find((source) => String(source.id) === String(selectedSource))?.is_mapped
                          ? 'Mapping tersimpan' : 'Belum dipetakan'}
                      </p>
                    </div>

                    {detailKey === `${selectedRole}:${selectedSource}` && detailLoading ? (
                      <div role="status" className="flex min-h-32 items-center gap-3 text-sm text-body">
                        <Loader2 size={17} className="animate-spin" aria-hidden="true" /> Memuat katalog skema…
                      </div>
                    ) : sourceData?.requestKey !== `${selectedRole}:${selectedSource}` ? (
                      <div role="status" className="min-h-20 py-6 text-sm text-body">Pilih sumber untuk memuat izin.</div>
                    ) : sourceData?.error ? (
                      <div role="alert" className="rounded-md border border-error/30 bg-error/5 p-4 text-sm text-body">{sourceData.error}</div>
                    ) : !sourceData?.source?.schema_available ? (
                      <div className="flex items-start gap-3 rounded-md border border-hairline bg-surface-soft p-4 text-sm text-body" role="status">
                        <AlertTriangle size={17} aria-hidden="true" className="mt-0.5 shrink-0 text-warning" />
                        <span>Snapshot skema untuk database ini belum tersedia. Izin tidak dapat disimpan sampai skema berhasil disinkronkan.</span>
                      </div>
                    ) : (
                      <>
                        {sumberKategori ? (
                          <div className="rounded-md border border-hairline bg-surface-soft p-4 text-sm leading-relaxed text-body">
                            <p className="font-medium text-ink">Izin tabel diatur lewat kategori</p>
                            <p className="mt-1">Role ini membaca tabel sesuai kategori yang dicentang untuk perusahaannya. Yang masih bisa diubah di sini hanya kolom yang selalu disembunyikan.</p>
                            <button type="button" onClick={() => navigate('/admin/role-perusahaan')}
                              className="mt-2 inline-flex min-h-10 items-center text-primary-active underline-offset-2 hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">
                              Buka Role Perusahaan
                            </button>
                          </div>
                        ) : (
                        <fieldset className="grid gap-2 sm:grid-cols-3">
                          <legend className="mb-2 text-sm font-semibold text-ink">Batas akses data</legend>
                          {[
                            ['unrestricted', 'Semua tabel', 'Tidak ada batasan tabel. Kolom yang dilarang tetap disensor.'],
                            ['allow', 'Hanya tabel terpilih', 'User hanya dapat menganalisis tabel yang dicentang.'],
                            ['deny', 'Semua kecuali pilihan', 'Semua tabel tersedia selain tabel yang dicentang.'],
                          ].map(([value, title, description]) => (
                            <label key={value} className={`cursor-pointer rounded-md border p-3 text-sm ${permissionMode === value ? 'border-primary bg-surface-soft' : 'border-hairline bg-white'}`}>
                              <input type="radio" name="role-permission-mode" value={value} checked={permissionMode === value}
                                onChange={() => { setReviewMapping(false); setPermissionMode(value); }} className="mr-2 accent-primary" />
                              <span className="font-medium text-ink">{title}</span>
                              <span className="mt-1 block text-xs leading-relaxed text-body">{description}</span>
                            </label>
                          ))}
                        </fieldset>
                        )}
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
                          <div>
                            <h4 className="text-sm font-semibold text-ink">{sumberKategori ? 'Kolom sensitif per tabel' : permissionMode === 'deny' ? 'Tabel yang dilarang' : 'Daftar tabel'}</h4>
                            <p className="mt-1 text-xs text-body">{sumberKategori ? 'Tabel di bawah ini hanya untuk memilih kolom yang disembunyikan; akses tabelnya mengikuti kategori.' : permissionMode === 'allow' ? 'Pilih minimal satu tabel yang boleh dipakai.' : permissionMode === 'deny' ? 'Tabel yang dipilih tidak akan tersedia untuk role ini.' : 'Pilihan tabel tidak diterapkan pada mode ini.'}</p>
                          </div>
                          <label className="block text-sm text-body">Cari tabel
                            <input type="search" value={tableSearch} onChange={(event) => { setTableSearch(event.target.value); setTablePage(0); }}
                              className="mt-1 min-h-11 w-full rounded-md border border-hairline bg-white px-3 text-sm sm:w-64" placeholder="Nama tabel" />
                          </label>
                        </div>
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                          <span className="font-mono tabular-nums">{(permissionMode === 'deny' ? deniedTables : allowedTables).length} dipilih · {filteredTables.length} hasil</span>
                          {filteredTables.length > tablesPerPage && <div className="flex items-center gap-2">
                            <button type="button" disabled={tablePage === 0} onClick={() => setTablePage((page) => Math.max(0, page - 1))} className="min-h-10 rounded border border-hairline bg-white px-2 disabled:opacity-50">Sebelumnya</button>
                            <span>Halaman {tablePage + 1} / {Math.ceil(filteredTables.length / tablesPerPage)}</span>
                            <button type="button" disabled={(tablePage + 1) * tablesPerPage >= filteredTables.length} onClick={() => setTablePage((page) => page + 1)} className="min-h-10 rounded border border-hairline bg-white px-2 disabled:opacity-50">Berikutnya</button>
                          </div>}
                        </div>
                        <ul className="divide-y divide-hairline rounded-md border border-hairline bg-white">
                          {visibleTables.map((table) => {
                            const selectedTableRules = permissionMode === 'deny' ? deniedTables : allowedTables;
                            const checked = selectedTableRules.includes(table.name);
                            const deniedCount = table.columns.filter((column) => deniedColumns.includes(`${table.name}.${column}`)).length;
                            return (
                              <li key={table.name} className="px-3 py-3 sm:px-4">
                                <label className="flex min-h-11 items-center gap-3">
                                  {!sumberKategori && <input type="checkbox" checked={checked} disabled={permissionMode === 'unrestricted'} onChange={() => {
                                    if (permissionMode === 'deny') setDeniedTables((current) => checked ? current.filter((name) => name !== table.name) : [...current, table.name]);
                                    else if (permissionMode === 'allow') toggleTable(table.name);
                                  }}
                                    className="h-4 w-4 shrink-0 accent-primary" />}
                                  <span className="min-w-0 flex-1">
                                    <span className="block break-all font-mono text-sm text-ink">{table.name}</span>
                                    <span className="mt-0.5 block text-xs text-muted">{table.columns.length} kolom</span>
                                  </span>
                                </label>
                                {(sumberKategori
                                  || permissionMode === 'unrestricted'
                                  || (permissionMode === 'allow' && checked)
                                  || (permissionMode === 'deny' && !checked))
                                  && table.columns.length > 0 && (
                                  <details className="ml-7 mt-2">
                                    <summary className="min-h-10 cursor-pointer py-2 text-xs text-primary-active focus-visible:ring-2 focus-visible:ring-primary/40">
                                      {deniedCount ? `${deniedCount} kolom dibatasi` : 'Batasi kolom sensitif'}
                                    </summary>
                                    <div className="grid max-h-60 gap-x-4 gap-y-1 overflow-y-auto border-l border-hairline pl-3 sm:grid-cols-2">
                                      {table.columns.map((column) => {
                                        const key = `${table.name}.${column}`;
                                        return (
                                          <label key={column} className="flex min-h-10 items-center gap-2 text-xs text-body">
                                            <input type="checkbox" checked={deniedColumns.includes(key)} onChange={() => toggleDeniedColumn(table.name, column)} className="h-4 w-4 shrink-0 accent-primary" />
                                            <span className="break-all font-mono">{column}</span>
                                            <span className="sr-only">batasi dari role</span>
                                          </label>
                                        );
                                      })}
                                    </div>
                                  </details>
                                )}
                              </li>
                            );
                          })}
                          {!visibleTables.length && <li className="p-4 text-sm text-body">Tidak ada tabel yang cocok atau snapshot skema kosong.</li>}
                        </ul>
                        <footer className="sticky bottom-2 flex flex-col gap-3 rounded-md border border-hairline bg-white p-3 shadow-sm sm:flex-row sm:items-center sm:justify-between">
                          <p className="text-xs leading-relaxed text-body">
                            <Database size={14} aria-hidden="true" className="mr-1 inline align-[-2px]" />
                            {sumberKategori
                              ? `${sourceData.source.name}: daftar kolom yang selalu disembunyikan untuk sumber ini.`
                              : `${sourceData.source.name}: aturan ini berlaku hanya untuk database terpilih.`}
                          </p>
                          <button type="button" onClick={() => setReviewMapping(true)}
                            disabled={saving || detailLoading || !canSaveMapping}
                            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-white hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50">
                            <Save size={15} aria-hidden="true" /> {sumberKategori ? 'Tinjau kolom' : 'Tinjau izin'}
                          </button>
                        </footer>
                        {reviewMapping && (
                          <section className="space-y-3 rounded-md border border-primary/30 bg-surface-soft p-4" aria-labelledby="mapping-review-title">
                            <div>
                              <h4 id="mapping-review-title" className="text-sm font-semibold text-ink">{sumberKategori ? 'Tinjau kolom sebelum disimpan' : 'Tinjau izin sebelum disimpan'}</h4>
                              <p className="mt-1 text-xs leading-relaxed text-body">
                                {sumberKategori
                                  ? `Akses tabel mengikuti kategori; ${deniedColumns.length} kolom akan selalu disembunyikan.`
                                  : <>{sourceMappings.find((source) => String(source.id) === String(selectedSource))?.is_mapped
                                    ? 'Pemetaan tersimpan untuk sumber ini akan diganti.'
                                    : 'Ini akan menjadi pemetaan pertama untuk sumber ini.'}
                                  {permissionMode === 'unrestricted' ? 'Semua tabel dapat dibaca.' : permissionMode === 'allow' ? `Role dapat membaca ${allowedTables.length} tabel.` : `Role dapat membaca semua kecuali ${deniedTables.length} tabel.`}
                                  {' '}Sebanyak {deniedColumns.length} kolom sensitif dibatasi.</>}
                              </p>
                            </div>
                            {!sumberKategori && <ul className="flex flex-wrap gap-2" aria-label={permissionMode === 'deny' ? 'Tabel yang dilarang' : 'Tabel yang dipilih'}>
                              {(permissionMode === 'deny' ? deniedTables : allowedTables).map((table) => <li key={table} className="rounded border border-hairline bg-white px-2 py-1 font-mono text-xs">{table}</li>)}
                            </ul>}
                            <div className="flex flex-wrap justify-end gap-2">
                              <button type="button" onClick={() => setReviewMapping(false)} className="min-h-11 rounded-md border border-hairline bg-white px-3 text-sm">Kembali mengubah</button>
                              <button type="button" onClick={handleSaveMapping} disabled={saving}
                                className="inline-flex min-h-11 items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-white focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
                                {saving ? <Loader2 size={15} className="animate-spin" aria-hidden="true" /> : <Check size={15} aria-hidden="true" />}
                                {saving ? 'Menyimpan…' : 'Simpan pemetaan'}
                              </button>
                            </div>
                          </section>
                        )}
                      </>
                    )}
                  </>
                )}

                <section aria-labelledby="role-source-status-heading">
                  <h4 id="role-source-status-heading" className="text-sm font-semibold text-ink">Cakupan database role</h4>
                  <ul className="mt-2 divide-y divide-hairline border-y border-hairline">
                    {sourceMappings.map((source) => (
                      <li key={source.id} className="flex min-h-11 items-center justify-between gap-3 py-2 text-sm">
                        <span className="min-w-0 truncate text-body">{source.name} · {source.db_name}</span>
                        <span className="shrink-0 text-xs text-body">{source.mode === 'kategori'
                          ? <><Check size={13} className="mr-1 inline text-success" aria-hidden="true" />Diatur kategori</>
                          : source.is_mapped ? <><Check size={13} className="mr-1 inline text-success" aria-hidden="true" />Aturan khusus</> : 'Semua tabel (mode lama)'}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              </section>
            )}
          </main>
        </div>
      )}
    </div>
  );
}
