import SortableHeader from '../common/SortableHeader';
import { useState, useEffect, useMemo } from 'react';
import { motion } from 'framer-motion';
import { CheckCircle, XCircle, Loader2, Wifi, Pencil, Trash2, Power } from 'lucide-react';
import PaginationBar from '../common/PaginationBar';
import EmptyState from '../common/EmptyState';
import SortIcon from '../common/SortIcon';
import TeksJeda from '../common/TeksJeda';
import { namaEngine, tabelAksiMenempel, tabelKartuHp } from '../../../utils/adminUi';
import { alasanHakAkun } from '../../../utils/databaseSourceForm';
import TabelGeser from '../common/TabelGeser';

const PAGE_SIZE = 10; // sinkron dengan TenantConnectionsTable (ukuran halaman tabel admin)

/**
 * Tabel registry database (sub-tab "Database" di TenantsTab).
 * Presentational: menerima data + callback; filter, sorting, pagination, dan
 * render murni ada di sini — CRUD tetap di TenantsTab.
 */
export default function DatabaseRegistryTable({
  connections,
  tenants,
  debouncedSearch,
  dbPage,
  setDbPage,
  dbStatus,
  testingId,
  processingKey,
  onTest,
  onEdit,
  onDelete,
  onToggleActive,
}) {
  const [sortConfig, setSortConfig] = useState({ key: 'name', direction: 'asc' });

  const handleSort = (key) => {
    let direction = 'asc';
    if (sortConfig.key === key && sortConfig.direction === 'asc') direction = 'desc';
    setSortConfig({ key, direction });
  };

  const usedByMap = useMemo(() => {
    const m = {};
    tenants.forEach(t => { m[t.db_connection_id] = (m[t.db_connection_id] || 0) + 1; });
    return m;
  }, [tenants]);

  const filteredDbs = useMemo(() => {
    if (!debouncedSearch) return connections;
    const q = debouncedSearch.toLowerCase();
    return connections.filter(c =>
      c.name.toLowerCase().includes(q) ||
      (c.db_host || '').toLowerCase().includes(q) ||
      (c.db_name || '').toLowerCase().includes(q) ||
      (c.db_engine || 'postgresql').toLowerCase().includes(q));
  }, [connections, debouncedSearch]);

  const sortedDbs = useMemo(() => {
    const sorted = [...filteredDbs];
    return sorted.sort((a, b) => {
      let aVal = a[sortConfig.key] ?? '';
      let bVal = b[sortConfig.key] ?? '';

      if (sortConfig.key === 'used_by') {
        aVal = usedByMap[a.id] ?? a.used_by ?? 0;
        bVal = usedByMap[b.id] ?? b.used_by ?? 0;
        return sortConfig.direction === 'asc' ? aVal - bVal : bVal - aVal;
      }
      if (sortConfig.key === 'is_active') {
        const av = a.is_active ? 1 : 0;
        const bv = b.is_active ? 1 : 0;
        return sortConfig.direction === 'asc' ? av - bv : bv - av;
      }
      if (sortConfig.key === 'connection') {
        aVal = dbStatus[String(a.id)]?.status || '';
        bVal = dbStatus[String(b.id)]?.status || '';
      }

      if (typeof aVal === 'string') aVal = aVal.toLowerCase();
      if (typeof bVal === 'string') bVal = bVal.toLowerCase();

      if (aVal < bVal) return sortConfig.direction === 'asc' ? -1 : 1;
      if (aVal > bVal) return sortConfig.direction === 'asc' ? 1 : -1;
      return 0;
    });
  }, [filteredDbs, sortConfig, usedByMap, dbStatus]);

  const dbTotalPages = Math.max(1, Math.ceil(sortedDbs.length / PAGE_SIZE));
  useEffect(() => { if (dbPage > dbTotalPages) setDbPage(dbTotalPages); }, [dbPage, dbTotalPages, setDbPage]);
  const paginatedDbs = useMemo(
    () => sortedDbs.slice((dbPage - 1) * PAGE_SIZE, dbPage * PAGE_SIZE),
    [sortedDbs, dbPage]);

  if (filteredDbs.length === 0) {
    return (
      <EmptyState variant="plug"
        title="Belum ada database terdaftar"
        description='Klik "Daftarkan Database" di kanan atas untuk mulai.' />
    );
  }

  return (
    <div className="bg-surface rounded-xl border border-hairline overflow-hidden shadow-sm">
      <TabelGeser>
        <table className={`w-full min-w-225 text-left ${tabelAksiMenempel} ${tabelKartuHp}`}>
          <thead className="bg-surface-soft text-sm text-muted">
            <tr>
              <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('name')} columnKey="name" sortConfig={sortConfig}>
                Nama <SortIcon columnKey="name" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('db_host')} columnKey="db_host" sortConfig={sortConfig}>
                Host <SortIcon columnKey="db_host" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('db_name')} columnKey="db_name" sortConfig={sortConfig}>
                Database <SortIcon columnKey="db_name" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 w-28 text-center cursor-pointer select-none hover:text-ink" onClick={() => handleSort('used_by')} columnKey="used_by" sortConfig={sortConfig}>
                Dipakai <SortIcon columnKey="used_by" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 w-36 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('is_active')} columnKey="is_active" sortConfig={sortConfig}>
                Penggunaan <SortIcon columnKey="is_active" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 w-32 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('connection')} columnKey="connection" sortConfig={sortConfig}>
                Koneksi <SortIcon columnKey="connection" sortConfig={sortConfig} />
              </SortableHeader>
              <th className="p-3 w-64 text-right pr-5">Aksi</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline">
            {paginatedDbs.map((c, idx) => (
              <motion.tr key={c.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                transition={{ delay: idx * 0.03 }} className="hover:bg-surface-soft/50">
                <td className="p-3 text-sm font-medium">
                  <span className="block min-w-32 max-w-64 wrap-break-word" title={c.name}>{c.name}</span>
                </td>
                <td data-label="Host" className="p-3 text-sm text-muted">
                  <TeksJeda className="block min-w-36 max-w-52 max-md:min-w-0" teks={`${c.db_host}:${c.db_port}`} />
                </td>
                <td data-label="Database" className="p-3 text-sm text-body">
                  <TeksJeda className="block min-w-36 max-w-64 max-md:min-w-0" teks={c.db_name} />
                  <span className="block mt-1 text-xs text-muted">{namaEngine(c.db_engine)}</span>
                </td>
                <td data-label="Dipakai" className="p-3 text-center text-sm text-muted">
                  {(usedByMap[c.id] ?? c.used_by ?? 0)} cabang
                </td>
                <td data-label="Penggunaan" className="p-3">
                  {c.is_active ? (
                    <span className="inline-flex items-center gap-1.5 text-success text-xs font-medium">
                      <span className="w-1.5 h-1.5 rounded-full bg-success" /> Boleh dipakai
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-error text-xs font-medium">
                      <span className="w-1.5 h-1.5 rounded-full bg-error opacity-70" /> Dijeda
                    </span>
                  )}
                </td>
                {(() => {
                  const st = dbStatus[String(c.id)];
                  return (
                    <td data-label="Koneksi" className="p-3" title={st?.message || ''}>
                      {!st || st.status === 'checking' ? (
                        <span className="inline-flex items-center text-muted text-xs">
                          <Loader2 size={12} className="mr-1.5 animate-spin" /> Menguji…
                        </span>
                      ) : st.status === 'connected' ? (
                        <div className="space-y-1">
                          <span className="inline-flex items-center gap-1.5 text-success text-xs font-medium"><CheckCircle size={13} /> Terhubung</span>
                          <p className="text-xs text-muted">{st.vanna_ready ? 'Skema dan preflight siap' : st.permissions_ready === undefined ? 'Kesiapan belum tercatat' : st.account_requirement === 'select_only' ? 'Pakai akun SELECT-only' : !st.permissions_ready ? 'Izin baca perlu diperiksa' : !st.preflight_ready ? 'Preflight belum siap' : !st.schema_loaded ? 'Skema belum dimuat atau perlu diperbarui' : 'Kesiapan belum tercatat'}</p>
                          {alasanHakAkun(st).length > 0 && (
                            <details className="text-xs text-warning">
                              <summary className="cursor-pointer select-none whitespace-nowrap">{alasanHakAkun(st).length} hak berlebih</summary>
                              <ul className="mt-1 list-disc space-y-0.5 pl-4" aria-label={`Hak berlebih akun ${c.name}`}>
                                {alasanHakAkun(st).map(alasan => <li key={alasan}>{alasan}</li>)}
                              </ul>
                            </details>
                          )}
                          {Array.isArray(st.readiness_issues) && st.readiness_issues.length > 0 && (
                            <ul className="max-w-xs list-disc space-y-0.5 pl-4 text-xs text-error" aria-label={`Rincian kesiapan ${c.name}`}>
                              {st.readiness_issues.map(issue => <li key={issue}>{issue}</li>)}
                            </ul>
                          )}
                        </div>
                      ) : st.status === 'disconnected' ? (
                        <span className="inline-flex items-center gap-1.5 text-error text-xs font-medium">
                          <XCircle size={13} /> Terputus
                        </span>
                      ) : (
                        <span className="text-muted text-xs">Belum diketahui</span>
                      )}
                    </td>
                  );
                })()}
                <td className="p-3">
                  <div className="flex justify-end gap-0.5">
                    {/* Uji koneksi aksi yang paling sering dipakai, jadi diberi teks; ikon sinyal saja tidak jelas artinya. */}
                    <button type="button" onClick={() => onTest(c)} disabled={testingId === c.id}
                      aria-label={`Uji koneksi ${c.name}`}
                      className="inline-flex min-h-11 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md border border-hairline px-3 text-xs font-medium text-body transition-colors hover:bg-surface-soft hover:text-primary focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50 mr-1">
                      {testingId === c.id ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <Wifi size={14} aria-hidden="true" />}
                      Uji koneksi
                    </button>
                    <button onClick={() => onToggleActive(c)} disabled={processingKey === `db-${c.id}`}
                      title={c.is_active ? 'Jeda penggunaan database' : 'Aktifkan penggunaan database'}
                      aria-label={c.is_active ? `Jeda database ${c.name}` : `Aktifkan database ${c.name}`}
                      className={`inline-flex min-h-11 min-w-9 items-center justify-center rounded-md transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50 ${c.is_active ? 'text-muted hover:bg-error/5 hover:text-error' : 'text-success hover:bg-surface-soft'}`}>
                      {processingKey === `db-${c.id}` ? <Loader2 size={15} className="animate-spin" /> : <Power size={15} aria-hidden="true" />}
                    </button>
                    <button onClick={event => onEdit(c, event.currentTarget)}
                      title="Edit" aria-label={`Edit ${c.name}`}
                      className="inline-flex min-h-11 min-w-9 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
                      <Pencil size={15} />
                    </button>
                    <button onClick={() => onDelete(c)} disabled={processingKey === `db-${c.id}`}
                      title="Hapus" aria-label={`Hapus ${c.name}`}
                      className="inline-flex min-h-11 min-w-9 items-center justify-center rounded-md text-muted transition-colors hover:bg-error/5 hover:text-error focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
                      {processingKey === `db-${c.id}` ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}
                    </button>
                  </div>
                </td>
              </motion.tr>
            ))}
          </tbody>
        </table>
      </TabelGeser>
      <PaginationBar page={dbPage} totalPages={dbTotalPages} onChange={setDbPage}
        totalItems={filteredDbs.length} pageSize={PAGE_SIZE} />
    </div>
  );
}
