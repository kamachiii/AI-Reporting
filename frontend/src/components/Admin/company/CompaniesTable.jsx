import SortableHeader from '../common/SortableHeader';
import { useState } from 'react';
import { createPortal } from 'react-dom';
import { motion } from 'framer-motion';
import {
  Loader2, Trash2, Pencil, Eye,
  MoreVertical, Power
} from 'lucide-react';
import EmptyState from '../common/EmptyState';
import PaginationBar from '../common/PaginationBar';
import SortIcon from '../common/SortIcon';
import { tabelAksiMenempel } from '../../../utils/adminUi';
import TabelGeser from '../common/TabelGeser';

/**
 * Sub-tabel perusahaan.
 * Status = badge pasif (informasi saja). Aksi aktif/nonaktif pindah ke
 * dropdown ⋮ dengan konfirmasi di level tab — tidak ada lagi toggle
 * satu-klik yang mengubah banyak cabang sekaligus.
 */
export default function CompaniesTable({
  paginatedCompanies, filteredCount,
  page, totalPages, onPageChange, pageSize,
  sortConfig, onSort,
  processingCode, onToggleRequest, onEdit, onDelete, onViewDetail,
}) {
  const [menuOpenCode, setMenuOpenCode] = useState(null);
  const [menuPos, setMenuPos] = useState({ top: 0, left: 0 });

  const openMenu = (e, code) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const menuWidth = 176;
    const menuHeight = 104;
    const gap = 8;
    const left = Math.max(gap, Math.min(rect.right - menuWidth, window.innerWidth - menuWidth - gap));
    const top = rect.bottom + menuHeight + gap <= window.innerHeight
      ? rect.bottom + 2
      : Math.max(gap, rect.top - menuHeight - 2);

    setMenuPos({ top, left });
    setMenuOpenCode(menuOpenCode === code ? null : code);
  };

  const closeMenu = () => setMenuOpenCode(null);

  return (
    <div className="space-y-4">

      {filteredCount === 0 ? (
        <EmptyState
          variant="box"
          title={'Belum ada perusahaan'}
          description='Klik "Tambah Perusahaan" di kanan atas untuk mendaftarkan perusahaan pertama.'
        />
      ) : (
        <div className="bg-surface rounded-xl border border-hairline overflow-hidden shadow-sm">
          <TabelGeser>
            <table className={`w-full min-w-[640px] text-left ${tabelAksiMenempel}`}>
              <thead className="bg-surface-soft text-sm text-muted">
                <tr>
                  <SortableHeader className="p-3 w-24 cursor-pointer select-none hover:text-ink" onClick={() => onSort('code')} columnKey="code" sortConfig={sortConfig}>
                    Kode <SortIcon columnKey="code" sortConfig={sortConfig} />
                  </SortableHeader>
                  <SortableHeader className="p-3 cursor-pointer select-none hover:text-ink" onClick={() => onSort('name')} columnKey="name" sortConfig={sortConfig}>
                    Nama <SortIcon columnKey="name" sortConfig={sortConfig} />
                  </SortableHeader>
                  <th className="p-3">Alamat</th>
                  <SortableHeader className="p-3 w-28 cursor-pointer select-none hover:text-ink" onClick={() => onSort('is_active')} columnKey="is_active" sortConfig={sortConfig}>
                    Status <SortIcon columnKey="is_active" sortConfig={sortConfig} />
                  </SortableHeader>
                  <th className="p-3 w-44">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {paginatedCompanies.map((c, idx) => {
                  const isProcessing = processingCode === c.code;
                  const isMenuOpen = menuOpenCode === c.code;
                  return (
                    <motion.tr key={c.code} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.03 }} className="hover:bg-surface-soft/50 transition-colors">
                      <td className="p-3 font-medium text-sm">{c.code}</td>
                      <td className="p-3 text-body text-sm">
                        <span className="block max-w-[16rem] break-words [overflow-wrap:anywhere]">{c.name}</span>
                      </td>
                      <td className="p-3 text-muted text-sm">
                        <span className="block max-w-[18rem] break-words [overflow-wrap:anywhere]">{c.address || '-'}</span>
                      </td>
                      {/* Status = badge pasif */}
                      <td className="p-3">
                        {isProcessing ? (
                          <span className="inline-flex items-center gap-1.5 text-muted text-xs"><Loader2 size={14} className="animate-spin" /> Memproses…</span>
                        ) : c.is_active ? (
                          <span className="inline-flex items-center gap-1.5 text-success text-xs font-medium">
                            <span className="w-1.5 h-1.5 rounded-full bg-success" /> Aktif
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 text-error text-xs font-medium">
                            <span className="w-1.5 h-1.5 rounded-full bg-error opacity-70" /> Nonaktif
                          </span>
                        )}
                      </td>
                      <td className="p-3">
                        <div className="flex items-center gap-1">
                          <button onClick={() => onViewDetail(c)} disabled={isProcessing}
                            className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-primary focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50" title="Lihat Detail"
                            aria-label={`Lihat detail ${c.code}`}>
                            <Eye size={16} />
                          </button>
                          <button onClick={() => onEdit(c)} disabled={isProcessing}
                            className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50" title="Edit"
                            aria-label={`Edit ${c.code}`}>
                            <Pencil size={15} />
                          </button>

                          {/* Dropdown aksi sekunder */}
                          <div className="relative company-menu-trigger">
                            <button onClick={(e) => openMenu(e, c.code)} disabled={isProcessing}
                              className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50" title="Aksi Lainnya"
                              aria-label={`Aksi lainnya untuk ${c.code}`}>
                              <MoreVertical size={15} />
                            </button>

                            {isMenuOpen && createPortal(
                              <>
                                {/* penutup klik-luar */}
                                <div className="fixed inset-0 z-[9998]" onMouseDown={closeMenu} />
                                <div className="fixed z-[9999] w-44 bg-surface rounded-md shadow-lg border border-hairline py-1"
                                  style={{ top: menuPos.top, left: menuPos.left }}>
                                  <button
                                    onClick={() => { closeMenu(); onToggleRequest(c); }}
                                    className="flex min-h-11 items-center gap-2 w-full px-4 py-2 text-xs hover:bg-surface-soft focus-visible:bg-surface-soft focus-visible:outline-none transition-colors text-left"
                                  >
                                    {c.is_active
                                      ? <><Power size={14} className="text-error" /> <span className="text-error">Nonaktifkan…</span></>
                                      : <><Power size={14} className="text-success" /> <span className="text-success">Aktifkan…</span></>}
                                  </button>
                                  <button
                                    onClick={() => { closeMenu(); onDelete(c.code); }}
                                    className="flex min-h-11 items-center gap-2 w-full px-4 py-2 text-xs text-error hover:bg-error/5 focus-visible:bg-error/5 focus-visible:outline-none transition-colors text-left"
                                  >
                                    <Trash2 size={14} /> Hapus…
                                  </button>
                                </div>
                              </>,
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
          <PaginationBar page={page} totalPages={totalPages} onChange={onPageChange} totalItems={filteredCount} pageSize={pageSize} />
        </div>
      )}
    </div>
  );
}
