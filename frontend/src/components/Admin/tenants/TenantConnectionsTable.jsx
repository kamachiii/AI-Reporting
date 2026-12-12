import SortableHeader from '../common/SortableHeader';
import { useState, useEffect, useMemo } from 'react';
import { motion } from 'framer-motion';
import { CheckCircle, XCircle, Loader2, RefreshCw, Trash2, Power } from 'lucide-react';
import PaginationBar from '../common/PaginationBar';
import EmptyState from '../common/EmptyState';
import SortIcon from '../common/SortIcon';
import TeksJeda from '../common/TeksJeda';
import { tabelAksiMenempel } from '../../../utils/adminUi';
import TabelGeser from '../common/TabelGeser';

const PAGE_SIZE = 10; // sinkron dengan DatabaseRegistryTable (ukuran halaman tabel admin)

// Zona waktu data cabang: dasar "tahun ini", "bulan lalu", dan "hari ini" pada chat.
const ZONA_WAKTU = [
  { value: 'Asia/Jakarta', label: 'WIB (Asia/Jakarta)' },
  { value: 'Asia/Makassar', label: 'WITA (Asia/Makassar)' },
  { value: 'Asia/Jayapura', label: 'WIT (Asia/Jayapura)' },
];

function aksesPemetaan(tenant) {
  if (!tenant.is_active) return { label: 'Pemetaan dijeda', canEnable: false };
  const blockers = [];
  if (tenant.company_active === false) blockers.push('perusahaan');
  if (tenant.branch_active === false) blockers.push('cabang');
  if (tenant.db_connection_active === false) blockers.push('database');
  if (blockers.length) return { label: `${blockers.join(' + ')} dijeda`, canEnable: false };
  return { label: 'Aktif', canEnable: true };
}

function alasanAktifkan(tenant) {
  if (tenant.company_active === false) return 'Aktifkan perusahaan induk terlebih dahulu';
  if (tenant.branch_active === false) return 'Aktifkan cabang terlebih dahulu';
  if (tenant.db_connection_active === false) return 'Aktifkan database registry terlebih dahulu';
  return '';
}

/**
 * Tabel relasi cabang ↔ database (sub-tab "Koneksi" di TenantsTab).
 * Presentational: menerima data + callback; sorting, pagination & render murni di sini —
 * aksi (refresh skema, putus koneksi) tetap di TenantsTab.
 */
export default function TenantConnectionsTable({
  tenants,
  debouncedSearch,
  connPage,
  setConnPage,
  dbStatus,
  introspecting,
  processingKey,
  onRefreshSchema,
  onToggleActive,
  onDisconnect,
  onChangeZona,
}) {
  const [sortConfig, setSortConfig] = useState({ key: 'branch_code', direction: 'asc' });

  const handleSort = (key) => {
    let direction = 'asc';
    if (sortConfig.key === key && sortConfig.direction === 'asc') direction = 'desc';
    setSortConfig({ key, direction });
  };

  const filteredConns = useMemo(() => {
    if (!debouncedSearch) return tenants;
    const q = debouncedSearch.toLowerCase();
    return tenants.filter(t =>
      (t.branch_code || '').toLowerCase().includes(q) ||
      (t.db_name_label || '').toLowerCase().includes(q) ||
      (t.db_host || '').toLowerCase().includes(q) ||
      String(t.db_port || '').includes(q));
  }, [tenants, debouncedSearch]);

  const sortedConns = useMemo(() => {
    const sorted = [...filteredConns];
    return sorted.sort((a, b) => {
      let aVal = a[sortConfig.key] ?? '';
      let bVal = b[sortConfig.key] ?? '';

      if (sortConfig.key === 'status') {
        aVal = dbStatus[String(a.db_connection_id)]?.status || '';
        bVal = dbStatus[String(b.db_connection_id)]?.status || '';
      }
      if (sortConfig.key === 'access') {
        aVal = aksesPemetaan(a).label.toLowerCase();
        bVal = aksesPemetaan(b).label.toLowerCase();
      }

      if (typeof aVal === 'string') aVal = aVal.toLowerCase();
      if (typeof bVal === 'string') bVal = bVal.toLowerCase();

      if (aVal < bVal) return sortConfig.direction === 'asc' ? -1 : 1;
      if (aVal > bVal) return sortConfig.direction === 'asc' ? 1 : -1;
      return 0;
    });
  }, [filteredConns, sortConfig, dbStatus]);

  const connTotalPages = Math.max(1, Math.ceil(sortedConns.length / PAGE_SIZE));
  useEffect(() => { if (connPage > connTotalPages) setConnPage(connTotalPages); }, [connPage, connTotalPages, setConnPage]);
  const paginatedConns = useMemo(
    () => sortedConns.slice((connPage - 1) * PAGE_SIZE, connPage * PAGE_SIZE),
    [sortedConns, connPage]);

  if (filteredConns.length === 0) {
    return (
      <EmptyState variant="plug"
        title="Belum ada koneksi"
        description='Klik "Hubungkan" di kanan atas untuk menghubungkan cabang ke database.' />
    );
  }

  return (
    <div className="bg-surface rounded-xl border border-hairline overflow-hidden shadow-sm">
      <TabelGeser>
        <table className={`w-full min-w-205 text-left ${tabelAksiMenempel}`}>
          <thead className="bg-surface-soft text-sm text-muted">
            <tr>
              <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('branch_code')} columnKey="branch_code" sortConfig={sortConfig}>
                Cabang <SortIcon columnKey="branch_code" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('db_name_label')} columnKey="db_name_label" sortConfig={sortConfig}>
                Database <SortIcon columnKey="db_name_label" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('db_host')} columnKey="db_host" sortConfig={sortConfig}>
                Lokasi <SortIcon columnKey="db_host" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 w-40 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('access')} columnKey="access" sortConfig={sortConfig}>
                Akses efektif <SortIcon columnKey="access" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 w-44 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('zona_waktu_data')} columnKey="zona_waktu_data" sortConfig={sortConfig}>
                <span title="Dasar frasa waktu relatif pada chat, seperti tahun ini dan bulan lalu">Zona waktu data</span> <SortIcon columnKey="zona_waktu_data" sortConfig={sortConfig} />
              </SortableHeader>
              <SortableHeader className="p-3 w-36 cursor-pointer select-none hover:text-ink" onClick={() => handleSort('status')} columnKey="status" sortConfig={sortConfig}>
                Tes koneksi <SortIcon columnKey="status" sortConfig={sortConfig} />
              </SortableHeader>
              <th className="p-3 w-48 text-center">Aksi</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline">
            {paginatedConns.map((t, idx) => (
              <motion.tr key={t.branch_code} initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                transition={{ delay: idx * 0.03 }} className="hover:bg-surface-soft/50">
                <td className="p-3 text-sm font-medium">{t.branch_code}</td>
                <td className="p-3 text-sm text-body">
                  <TeksJeda className="block min-w-32 max-w-56" teks={t.db_name_label} />
                </td>
                <td className="p-3 text-sm text-muted">
                  <TeksJeda className="block min-w-36 max-w-52" teks={`${t.db_host}:${t.db_port}`} />
                </td>
                <td className="p-3">
                  {(() => {
                    const access = aksesPemetaan(t);
                    return access.label === 'Aktif' ? (
                      <span className="inline-flex items-center gap-1.5 text-success text-xs font-medium" title="Pemetaan, cabang, perusahaan, dan database registry aktif">
                        <span className="h-1.5 w-1.5 rounded-full bg-success" /> Aktif
                      </span>
                    ) : (
                      <span className="text-muted text-xs" title={access.label === 'Pemetaan dijeda' ? 'Pemetaan tetap tersimpan; chat tidak dapat menggunakannya' : `Akses terhenti karena ${access.label}`}>
                        {access.label}
                      </span>
                    );
                  })()}
                </td>
                <td className="p-3">
                  {(() => {
                    const zona = t.zona_waktu_data || 'Asia/Jakarta';
                    const pilihan = ZONA_WAKTU.some(z => z.value === zona) ? ZONA_WAKTU : [...ZONA_WAKTU, { value: zona, label: zona }];
                    return (
                      <select value={zona} onChange={e => onChangeZona(t, e.target.value)}
                        disabled={processingKey === `zona:${t.branch_code}`}
                        aria-label={`Zona waktu data ${t.branch_code}`}
                        className="min-h-11 w-full rounded-md border border-hairline bg-surface px-2 text-xs text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">
                        {pilihan.map(z => <option key={z.value} value={z.value}>{z.label}</option>)}
                      </select>
                    );
                  })()}
                </td>
                <td className="p-3">
                  {(() => {
                    const st = dbStatus[String(t.db_connection_id)];
                    if (!st || st.status === 'checking') {
                      return (
                        <span className="inline-flex items-center text-muted text-xs">
                          <Loader2 size={12} className="mr-1.5 animate-spin" /> Menguji…
                        </span>
                      );
                    }
                    return st.status === 'connected' ? (
                      <span className="inline-flex items-center gap-1.5 text-success text-xs font-medium">
                        <CheckCircle size={13} /> Terhubung
                      </span>
                    ) : st.status === 'disconnected' ? (
                      <span className="inline-flex items-center gap-1.5 text-error text-xs font-medium">
                        <XCircle size={13} /> Terputus
                      </span>
                    ) : (
                      <span className="text-muted text-xs">Belum diketahui</span>
                    );
                  })()}
                </td>
                <td className="p-3">
                  <div className="flex justify-end items-center gap-0.5">
                    <button type="button" onClick={() => onToggleActive(t)} disabled={processingKey === t.branch_code || (!t.is_active && !aksesPemetaan({ ...t, is_active: true }).canEnable)}
                      title={t.is_active ? 'Jeda pemetaan cabang' : alasanAktifkan(t) || 'Aktifkan pemetaan cabang'}
                      aria-label={t.is_active ? `Jeda pemetaan ${t.branch_code}` : `Aktifkan pemetaan ${t.branch_code}`}
                      className={`inline-flex min-h-11 min-w-11 items-center justify-center rounded-md transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50 ${t.is_active ? 'text-muted hover:bg-error/5 hover:text-error' : 'text-success hover:bg-surface-soft'}`}>
                      {processingKey === t.branch_code ? <Loader2 size={15} className="animate-spin" /> : <Power size={15} aria-hidden="true" />}
                    </button>
                    <button onClick={() => onRefreshSchema(t)} disabled={introspecting === t.branch_code}
                      title="Perbarui Skema" aria-label={`Perbarui skema ${t.branch_code}`}
                      className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-primary focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
                      {introspecting === t.branch_code ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
                    </button>
                    <button onClick={() => onDisconnect(t)} disabled={processingKey === t.branch_code}
                      title="Putuskan" aria-label={`Putuskan ${t.branch_code}`}
                      className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-error/5 hover:text-error focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
                      {processingKey === t.branch_code ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}
                    </button>
                  </div>
                </td>
              </motion.tr>
            ))}
          </tbody>
        </table>
      </TabelGeser>
      <PaginationBar page={connPage} totalPages={connTotalPages} onChange={setConnPage}
        totalItems={filteredConns.length} pageSize={PAGE_SIZE} />
    </div>
  );
}
