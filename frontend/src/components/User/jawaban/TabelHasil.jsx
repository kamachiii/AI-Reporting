import { Check, ChevronRight, ChevronLeft, X, Loader2, FileSpreadsheet, ArrowUpDown, ArrowUp, ArrowDown, Copy, Search, Info } from 'lucide-react';
import { periodLabelForRow, isMonthColumn } from '../../../utils/periodLabels';
import { formatSel, formatHeaderKolom, formatTanggalWaktu } from './formatJawaban';

export default function TabelHasil({ tabel, currentTab, answer, activeRows, activeColumns, showExportExcel, handleExportExcel, isExporting, handleCopyTable, isCopied }) {
  const { tableSearch, setTableSearch, sortCol, sortDir, tablePage, setTablePage, pageSize, setPageSize, handleSort, filteredRows, sortedRows, totalPages, paginatedRows } = tabel;
  return (
              <div className="space-y-2">
                {/* Banner Transparan Pratinjau Terpotong (Preview Alert Banner) */}
                {Boolean(
                  currentTab?.is_truncated ||
                  currentTab?.truncated ||
                  answer?.is_truncated ||
                  answer?.truncated ||
                  (currentTab?.total_full_count && currentTab.total_full_count > activeRows.length)
                ) && (
                  <div
                    data-testid="preview-alert-banner"
                    className="flex items-start gap-2.5 px-3.5 py-2.5 rounded-lg bg-surface-soft border border-hairline text-ink text-xs"
                  >
                    <Info size={15} className="text-primary mt-0.5 shrink-0" />
                    <div className="flex-1 space-y-0.5">
                      <p className="font-medium text-ink">
                        Menampilkan pratinjau {activeRows.length.toLocaleString('id-ID')} data transaksi pertama
                        {currentTab?.total_full_count
                          ? ` dari total ${currentTab.total_full_count.toLocaleString('id-ID')} data terdaftar.`
                          : ' (data dipangkas demi performa respon).'}
                      </p>
                      <p className="text-muted text-[11px] leading-relaxed">
                        Ekspor <span className="font-medium text-ink">Unduh Excel</span> di bawah mengikuti batas aman 500 baris per kueri. Untuk rentang data lebih besar, persempit periode atau tambahkan filter agar hasilnya terbagi ke beberapa ekspor.
                      </p>
                    </div>
                  </div>
                )}

                {/* Filter pencarian cepat & pemilih limit per halaman hanya bila tabel
                    tidak muat dalam satu halaman bawaan (> 25 baris). */}
                {activeRows.length > 25 && (
              <div className="flex items-center justify-between gap-2 pb-0.5 text-xs flex-wrap">
                <div className="relative flex-1 min-w-[180px] max-w-xs">
                  <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
                  <input
                    type="text"
                    id="table-filter"
                    name="table-filter"
                    aria-label="Saring baris tabel"
                    placeholder="Saring baris tabel..."
                    value={tableSearch}
                    onChange={(e) => {
                      setTableSearch(e.target.value);
                      setTablePage(1);
                    }}
                    className="w-full pl-8 pr-3 py-1.5 text-xs bg-canvas border border-hairline rounded-md focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary text-ink placeholder:text-muted"
                  />
                  {tableSearch && (
                    <button
                      type="button"
                      onClick={() => setTableSearch('')}
                      className="absolute right-2 top-1/2 -translate-y-1/2 text-muted hover:text-ink cursor-pointer"
                    >
                      <X size={12} />
                    </button>
                  )}
                </div>
                <div className="flex items-center gap-1.5 text-muted ml-auto">
                  <span>Baris per halaman:</span>
                  <select
                    id="table-pagesize"
                    name="table-pagesize"
                    aria-label="Jumlah baris per halaman"
                    value={pageSize}
                    onChange={(e) => {
                      setPageSize(e.target.value === 'all' ? 'all' : Number(e.target.value));
                      setTablePage(1);
                    }}
                    className="bg-canvas border border-hairline rounded-md px-2 py-1 text-xs text-ink focus:outline-none cursor-pointer"
                  >
                    <option value={10}>10</option>
                    <option value={25}>25</option>
                    <option value={50}>50</option>
                    <option value="all">Semua ({activeRows.length})</option>
                  </select>
                </div>
              </div>
            )}

            <div className="relative border border-hairline rounded-lg overflow-x-auto" tabIndex={0} aria-label="Tabel hasil analitik, dapat digeser mendatar">
              <table className="w-full text-left text-xs">
                <thead className="bg-surface-card text-[11px] text-muted font-medium border-b border-hairline">
                  <tr>
                    {activeColumns.map((col, j) => {
                      const isSorted = sortCol === col;
                      const sampleCell = activeRows?.[0] ? (Array.isArray(activeRows[0]) ? activeRows[0][j] : activeRows[0][col]) : null;
                      const isNum = !isMonthColumn(col) && (typeof sampleCell === 'number' || (!Number.isNaN(Number(sampleCell)) && sampleCell !== null && sampleCell !== '' && typeof sampleCell !== 'boolean'));
                      return (
                        <th
                          key={col}
                          scope="col"
                          aria-sort={isSorted ? sortDir==='asc' ? 'ascending' : 'descending' : 'none'}
                          className={`p-0 whitespace-nowrap ${
                            j === 0 ? 'sticky left-0 bg-surface-card z-10 shadow-[1px_0_0_0_color-mix(in_srgb,var(--color-scrim)_8%,transparent)]' : ''
                          } ${isNum ? 'text-right' : 'text-left'}`}
                        >
                          <button type="button" onClick={() => handleSort(col)}
                          className={`block w-full px-3 py-2 font-medium select-none transition-colors hover:bg-surface-cream-strong/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/50 ${isNum ? 'text-right' : 'text-left'}`}
                          title={`Klik untuk mengurutkan data berdasarkan ${col}`}
                        >
                          <span className={`inline-flex items-center gap-1 ${isNum ? 'justify-end w-full' : ''}`}>
                            <span>{(currentTab.column_metadata || answer.column_metadata)?.[col]?.label || formatHeaderKolom(col)}</span>
                            {isSorted ? (
                              sortDir === 'asc' ? (
                                <ArrowUp size={12} className="text-primary" />
                              ) : (
                                <ArrowDown size={12} className="text-primary" />
                              )
                            ) : (
                              <ArrowUpDown size={11} className="text-muted" />
                            )}
                          </span>
                          </button>
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline">
                  {paginatedRows.length === 0 ? (
                    <tr>
                      <td colSpan={activeColumns.length} className="px-3 py-4 text-center text-xs text-muted">
                        Tidak ada data yang cocok dengan pencarian "{tableSearch}".
                      </td>
                    </tr>
                  ) : (
                    paginatedRows.map((row, i) => {
                      const cells = Array.isArray(row) ? row : activeColumns.map((column) => row?.[column]);
                      return (
                        <tr key={i} className="hover:bg-surface-card/40 transition-colors group">
                          {cells.map((cell, j) => {
                                const period = periodLabelForRow(activeColumns, row, j, currentTab.column_metadata || answer.column_metadata);
                            const isDateOrTime = period !== null || formatTanggalWaktu(cell) !== null;
                            const isNum = !isDateOrTime && (typeof cell === 'number' || (typeof cell === 'string' && cell.trim() !== '' && !Number.isNaN(Number(cell))));
                            return (
                              <td
                                key={j}
                                className={`px-3 py-2 whitespace-nowrap ${
                                  j === 0
                                    ? 'sticky left-0 bg-canvas group-hover:bg-surface-card z-10 shadow-[1px_0_0_0_color-mix(in_srgb,var(--color-scrim)_8%,transparent)] text-ink font-medium'
                                    : isNum
                                      ? 'text-right font-mono tabular-nums text-ink'
                                      : isDateOrTime
                                        ? 'text-left font-mono tabular-nums text-body'
                                        : 'text-body'
                                }`}
                              >
                                {period ?? formatSel(cell, activeColumns?.[j], (currentTab.column_metadata || answer.column_metadata)?.[activeColumns?.[j]]?.kind)}
                              </td>
                            );
                          })}
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
            {activeColumns.length > 4 && (
              <p className="text-[11px] text-muted px-1">Geser tabel ke samping untuk melihat seluruh kolom.</p>
            )}

            {/* Kontrol Paginasi */}
            {sortedRows.length > 0 && pageSize !== 'all' && (
              <div className="flex items-center justify-between text-xs text-muted pt-1 px-1">
                <span>
                  Menampilkan {Math.min((tablePage - 1) * pageSize + 1, sortedRows.length)}–
                  {Math.min(tablePage * pageSize, sortedRows.length)} dari {sortedRows.length} data
                  {currentTab.total_full_count && currentTab.total_full_count > activeRows.length && (
                    <span className="text-primary font-medium ml-1">
                      (Total: {currentTab.total_full_count.toLocaleString('id-ID')} transaksi)
                    </span>
                  )}
                  {filteredRows.length !== activeRows.length && ` (disaring dari ${activeRows.length})`}
                </span>
                {totalPages > 1 && (
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      disabled={tablePage <= 1}
                      onClick={() => setTablePage((p) => Math.max(1, p - 1))}
                      className="p-1 rounded-md border border-hairline bg-canvas hover:bg-surface-soft disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer"
                      title="Halaman sebelumnya"
                    >
                      <ChevronLeft size={13} />
                    </button>
                    <span className="px-1.5 font-medium text-ink font-mono text-[11px]">
                      {tablePage} / {totalPages}
                    </span>
                    <button
                      type="button"
                      disabled={tablePage >= totalPages}
                      onClick={() => setTablePage((p) => Math.min(totalPages, p + 1))}
                      className="p-1 rounded-md border border-hairline bg-canvas hover:bg-surface-soft disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer"
                      title="Halaman berikutnya"
                    >
                      <ChevronRight size={13} />
                    </button>
                  </div>
                )}
              </div>
            )}
          <div className="flex items-center justify-end gap-1 -mt-1">
        {/* Tombol Unduh Excel Format Akuntansi (Fitur di-hold sementara sesuai arahan user) */}
              {showExportExcel && (
                <button
                  type="button"
                  onClick={handleExportExcel}
                  disabled={isExporting}
                  title="Unduh Spreadsheet Excel (.xlsx) Lengkap dengan Format Akuntansi & Grafik Asli"
                  className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md text-xs text-muted hover:text-ink hover:bg-surface-soft transition-colors cursor-pointer disabled:opacity-50"
                >
                  {isExporting ? (
                    <Loader2 size={12} className="animate-spin text-primary" />
                  ) : (
                    <FileSpreadsheet size={13} className="text-primary" />
                  )}
                  <span>{isExporting ? 'Mengekspor...' : 'Unduh Excel'}</span>
                </button>
              )}
              {/* Tombol Salin Tabel ke Clipboard */}
              <button
                type="button"
                onClick={handleCopyTable}
                title="Salin seluruh data tabel ke clipboard (format TSV/Excel)"
                className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md text-xs text-muted hover:text-ink hover:bg-surface-soft transition-colors cursor-pointer"
              >
                {isCopied ? (
                  <Check size={13} className="text-positive-700" />
                ) : (
                  <Copy size={13} className="text-muted" />
                )}
                <span>{isCopied ? 'Tersalin!' : 'Salin Tabel'}</span>
              </button>
          </div>
          </div>
        
  );
}
