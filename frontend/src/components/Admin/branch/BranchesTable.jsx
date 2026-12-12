import SortableHeader from '../common/SortableHeader';
import { createPortal } from 'react-dom';
import { motion } from 'framer-motion';
import {
  CheckCircle, XCircle, Loader2, Trash2, Pencil,
  Link, MoreVertical, Database, Wifi, Eye, Power, Unlink
} from 'lucide-react';
import { notify } from '../../../utils/notification';
import EmptyState from '../common/EmptyState';
import PaginationBar from '../common/PaginationBar';
import SortIcon from '../common/SortIcon';
import { tabelAksiMenempel } from '../../../utils/adminUi';
import TabelGeser from '../common/TabelGeser';

/**
 * Sub-tabel cabang.
 * Kolom: Status cabang (badge pasif) + Database (nama registry yang dipilih
 * + status koneksi nyata). Aksi: hubungkan DB, dropdown (detail/edit/status/
 * hapus). Toggle status cabang memakai endpoint khusus + konfirmasi di tab.
 */
export default function BranchesTable({
  paginatedBranches, filteredBranches, companiesByCode,
  connectionStatus, tenantData, dbConnectionsById,
  page, totalPages, onPageChange, pageSize,
  sortConfig, onSort,
  processingCode, tableContainerRef,
  onTestConnection, onConnectDb, onDisconnectDb,
  onViewDetail, onEditBranch, onDeleteBranch,
  onToggleStatusRequest,
  dropdownOpen, setDropdownOpen, dropdownPos, setDropdownPos,
}) {
  return (
    <div className="space-y-4">

      {paginatedBranches.length === 0 ? (
        <EmptyState
          variant="plug"
          title={'Belum ada cabang'}
          description='Klik "Tambah Cabang" di kanan atas untuk mendaftarkan cabang pertama. Cabang terhubung database lewat panel Database Terdaftar di bawah.'
        />
      ) : (
        <div className="bg-surface rounded-xl border border-hairline overflow-hidden shadow-sm">
          <TabelGeser ref={tableContainerRef}>
            <table className={`w-full min-w-[900px] text-left ${tabelAksiMenempel}`}>
              <thead className="bg-surface-soft text-sm text-muted">
                <tr>
                  <SortableHeader className="p-3 w-24 cursor-pointer select-none hover:text-ink" onClick={() => onSort('code')} columnKey="code" sortConfig={sortConfig}>
                    Kode <SortIcon columnKey="code" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => onSort('name')} columnKey="name" sortConfig={sortConfig}>
                    Nama Cabang <SortIcon columnKey="name" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => onSort('company_code')} columnKey="company_code" sortConfig={sortConfig}>
                    Perusahaan <SortIcon columnKey="company_code" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 w-28 cursor-pointer select-none hover:text-ink" onClick={() => onSort('status_branch')} columnKey="status_branch" sortConfig={sortConfig}>
                    Status <SortIcon columnKey="status_branch" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink min-w-[180px]" onClick={() => onSort('db')} columnKey="db" sortConfig={sortConfig}>
                    Database <SortIcon columnKey="db" sortConfig={sortConfig} />
                  </SortableHeader>
                  <th className="p-3 w-80 text-right pr-5">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {paginatedBranches.map((b, idx) => {
                  const isProcessing = processingCode === b.code;
                  const tenant = tenantData[b.code];
                  const companyIsActive = companiesByCode[b.company_code]?.is_active !== false;
                  const dbLabel = tenant ? (dbConnectionsById[tenant.db_connection_id]?.name || tenant.db_name_label || `#${tenant.db_connection_id}`) : null;
                  const connState = connectionStatus[b.code]; // connected | disconnected | checking | undefined

                  const isDropdownOpen = dropdownOpen === b.code;
                  const toggleDropdown = () => setDropdownOpen(isDropdownOpen ? null : b.code);

                  return (
                    <motion.tr key={b.code} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.03 }} className="hover:bg-surface-soft/50 transition-colors relative">
                      <td className="p-3 font-medium text-sm">{b.code}</td>
                      <td className="p-3 text-body text-sm">
                        <span className="block max-w-[16rem] break-words [overflow-wrap:anywhere]">{b.name}</span>
                      </td>
                      <td className="p-3 text-muted text-sm">
                        <span className="block max-w-[16rem] break-words [overflow-wrap:anywhere]">{companiesByCode[b.company_code]?.name || b.company_code}</span>
                      </td>

                      {/* Status cabang: badge pasif */}
                      <td className="p-3">
                        {isProcessing ? (
                          <span className="inline-flex items-center gap-1.5 text-muted text-xs"><Loader2 size={13} className="animate-spin" /> Memproses…</span>
                        ) : !companyIsActive ? (
                          <span className="text-muted text-xs" title={b.is_active ? 'Status cabang aktif, tetapi perusahaan induk dijeda' : 'Status cabang dan perusahaan induk nonaktif'}>
                            {b.is_active ? 'Perusahaan dijeda' : 'Cabang & perusahaan nonaktif'}
                          </span>
                        ) : b.is_active ? (
                          <span className="inline-flex items-center gap-1.5 text-success text-xs font-medium">
                            <span className="w-1.5 h-1.5 rounded-full bg-success" /> Aktif
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 text-error text-xs font-medium">
                            <span className="w-1.5 h-1.5 rounded-full bg-error opacity-70" /> Nonaktif
                          </span>
                        )}
                      </td>

                      {/* Database: nama pilihan + status koneksi nyata */}
                      <td className="p-3">
                        {tenant ? (
                          <div className="flex flex-col gap-0.5">
                            <span className="block max-w-[16rem] min-w-0 break-words text-sm text-body font-medium [overflow-wrap:anywhere]">{dbLabel}</span>
                            {connState === 'checking' || !connState ? (
                              <span className="inline-flex items-center text-muted text-xs">
                                <Loader2 size={11} className="mr-1 animate-spin" /> Menguji…
                              </span>
                            ) : connState === 'connected' ? (
                              <span className="inline-flex items-center text-success text-xs">
                                <CheckCircle size={12} className="mr-1" /> Terhubung
                              </span>
                            ) : connState === 'disconnected' ? (
                              <span className="inline-flex items-center text-error text-xs">
                                <XCircle size={12} className="mr-1" /> Terputus
                              </span>
                            ) : (
                              <span className="text-muted text-xs">Belum diketahui</span>
                            )}
                          </div>
                        ) : (
                          <button type="button" onClick={() => onConnectDb(b)} disabled={isProcessing || !companyIsActive || !b.is_active}
                            title={!companyIsActive ? 'Aktifkan perusahaan induk terlebih dahulu' : !b.is_active ? 'Aktifkan cabang terlebih dahulu' : 'Hubungkan database'}
                            className="inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-md border border-primary/30 px-3 py-2 text-sm text-primary transition-colors hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
                            <Link size={12} aria-hidden="true" /> Hubungkan Database
                          </button>
                        )}
                      </td>

                      {/* Kolom aksi */}
                      <td className="p-3">
                        <div className="flex justify-end">
                          {tenant && (
                            <>
                              <button
                                onClick={async () => {
                                  const result = await onTestConnection(b.code);
                                  if (result.status === 'connected') notify.success('Koneksi berhasil!');
                                  else notify.error(`Koneksi gagal: ${result.message || ''}`);
                                }}
                                disabled={isProcessing}
                                className="inline-flex min-h-11 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md border border-hairline px-3 text-xs font-medium text-body transition-colors hover:bg-surface-soft hover:text-primary focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50 mr-1"
                                aria-label={`Uji koneksi ${b.code}`}
                              >
                                <Wifi size={14} aria-hidden="true" />
                                Uji koneksi
                              </button>
                              <button type="button"
                                onClick={() => onConnectDb(b)}
                                disabled={isProcessing || !companyIsActive || !b.is_active}
                                className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-primary focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50"
                                title={!companyIsActive ? 'Aktifkan perusahaan induk sebelum mengganti database' : !b.is_active ? 'Aktifkan cabang sebelum mengganti database' : 'Ganti Database'}
                                aria-label={`Ganti database ${b.code}`}
                              >
                                <Database size={16} />
                              </button>
                              {onDisconnectDb && (
                                <button
                                  onClick={() => onDisconnectDb(b)}
                                  disabled={isProcessing}
                                  className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-error/5 hover:text-error focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50"
                                  title="Putuskan Koneksi Database"
                                  aria-label={`Putuskan koneksi database ${b.code}`}
                                >
                                  <Unlink size={16} />
                                </button>
                              )}
                            </>
                          )}

                          {/* Dropdown aksi sekunder (portal ke body) */}
                          <div className="relative dropdown-trigger">
                            <button
                              onClick={(e) => {
                                const rect = e.currentTarget.getBoundingClientRect();
                                const menuWidth = 192;
                                const menuHeight = tenant && onDisconnectDb ? 272 : 228;
                                const gap = 8;
                                const left = Math.max(gap, Math.min(rect.right - menuWidth, window.innerWidth - menuWidth - gap));
                                const top = rect.bottom + menuHeight + gap <= window.innerHeight
                                  ? rect.bottom + 2
                                  : Math.max(gap, rect.top - menuHeight - 2);
                                setDropdownPos({ top, left });
                                toggleDropdown();
                              }}
                              className="dropdown-trigger inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40"
                              title="Aksi Lainnya"
                              aria-label={`Aksi lainnya untuk ${b.code}`}
                            >
                              <MoreVertical size={16} />
                            </button>

                            {isDropdownOpen && createPortal(
                              <div
                                className="fixed z-[9999] w-48 bg-surface rounded-md shadow-lg border border-hairline py-1"
                                style={{ top: dropdownPos.top, left: dropdownPos.left }}
                              >
                                <button
                                  type="button"
                                  onClick={() => { setDropdownOpen(null); onViewDetail(b); }}
                                  className="flex min-h-11 items-center gap-2 w-full px-4 py-2 text-xs text-ink hover:bg-surface-soft focus-visible:bg-surface-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 transition-colors text-left cursor-pointer"
                                >
                                  <Eye size={14} /> Lihat Detail
                                </button>

                                <button
                                  type="button"
                                  onClick={() => { setDropdownOpen(null); onEditBranch(b); }}
                                  className="flex min-h-11 items-center gap-2 w-full px-4 py-2 text-xs text-ink hover:bg-surface-soft focus-visible:bg-surface-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 transition-colors text-left cursor-pointer"
                                >
                                  <Pencil size={14} /> Edit Cabang
                                </button>

                                <button
                                  type="button"
                                  onClick={() => { setDropdownOpen(null); onToggleStatusRequest(b); }}
                                  className="flex min-h-11 items-center gap-2 w-full px-4 py-2 text-xs hover:bg-surface-soft focus-visible:bg-surface-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 transition-colors text-left cursor-pointer"
                                >
                                  <Power size={14} className={b.is_active ? 'text-error' : 'text-success'} />
                                  {b.is_active
                                    ? <span className="text-error">Nonaktifkan Cabang…</span>
                                    : <span className="text-success">Aktifkan Cabang…</span>}
                                </button>

                                {tenant && onDisconnectDb && (
                                  <button
                                    type="button"
                                    onClick={() => { setDropdownOpen(null); onDisconnectDb(b); }}
                                    className="flex min-h-11 items-center gap-2 w-full px-4 py-2 text-xs text-error hover:bg-error/5 focus-visible:bg-error/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-error/40 transition-colors text-left cursor-pointer"
                                  >
                                    <Unlink size={14} /> Putuskan Koneksi DB…
                                  </button>
                                )}

                                <button
                                  type="button"
                                  onClick={() => { setDropdownOpen(null); onDeleteBranch(b.code); }}
                                  className="flex min-h-11 items-center gap-2 w-full px-4 py-2 text-xs text-error hover:bg-error/5 focus-visible:bg-error/5 focus-visible:outline-none transition-colors text-left cursor-pointer"
                                >
                                  <Trash2 size={14} /> Hapus Cabang…
                                </button>
                              </div>,
                              document.body
                            )}
                          </div>
                        </div>
                      </td>
                    </motion.tr>
                  );
                })}
              </tbody>
            </table>
          </TabelGeser>
          <PaginationBar page={page} totalPages={totalPages} onChange={onPageChange} totalItems={filteredBranches.length} pageSize={pageSize} />
        </div>
      )}
    </div>
  );
}
