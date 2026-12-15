import { BookOpen, Code2, Edit2, FileText, Trash2 } from 'lucide-react';
import SortableHeader from '../common/SortableHeader';
import SortIcon from '../common/SortIcon';
import { KerangkaPanelDaftar } from '../common/KerangkaAdmin';

// Isi daftar Global KB: kerangka saat memuat, keadaan kosong, atau tabel item dengan kepala yang bisa diurut.
// Props: loading; items (daftar mentah dari server, hanya untuk menentukan kosong); sortedItems (urutan tampil);
// search dan kindFilter (hanya memilih teks keadaan kosong); sortConfig {key, direction} dan onSort(key);
// onUbah(item) membuka form ubah; onHapus(id) membuka dialog hapus.
export default function GlobalKbTabel({ loading, items, sortedItems, search, kindFilter, sortConfig, onSort, onUbah, onHapus }) {
  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-2 max-h-[62vh]">
      {loading ? (
        <KerangkaPanelDaftar label="Memuat KB global…" baris={5} />
      ) : items.length === 0 ? (
        <div className="h-full flex flex-col items-center justify-center text-muted gap-2 border border-dashed border-hairline rounded-lg p-8">
          <BookOpen size={32} className="text-muted/60" />
          <p className="text-sm font-medium text-ink">Tidak ada item ditemukan</p>
          <p className="text-xs">
            {search || kindFilter
              ? 'Coba ganti kata kunci pencarian atau filter'
              : 'Klik tombol "+ Tambah Item" untuk mengisi KB'}
          </p>
        </div>
      ) : (
        <div className="border border-hairline rounded-lg overflow-hidden bg-surface shadow-kartu">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
                <tr className="sticky top-0 z-10 bg-surface-soft border-b border-hairline text-muted font-medium shadow-kartu">
                <SortableHeader className="py-2.5 px-3 cursor-pointer select-none hover:text-ink" onClick={() => onSort('content')} columnKey="content" sortConfig={sortConfig}>
                  Konten / Aturan / Contoh SQL <SortIcon columnKey="content" sortConfig={sortConfig} />
                </SortableHeader>
                <SortableHeader className="py-2.5 px-3 w-32 cursor-pointer select-none hover:text-ink" onClick={() => onSort('kind')} columnKey="kind" sortConfig={sortConfig}>
                  Jenis <SortIcon columnKey="kind" sortConfig={sortConfig} />
                </SortableHeader>
                <SortableHeader className="py-2.5 px-3 w-20 cursor-pointer select-none hover:text-ink" onClick={() => onSort('id')} columnKey="id" sortConfig={sortConfig}>
                  ID <SortIcon columnKey="id" sortConfig={sortConfig} />
                </SortableHeader>
                <th className="py-2.5 px-3 w-24 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {sortedItems.map((item) => (
                <tr key={item.id} className="hover:bg-surface-soft/30 transition-colors group">
                  {/* Content / Question / SQL */}
                  <td className="py-2.5 px-3">
                    {item.kind === 'example' ? (
                      <div className="space-y-1">
                        {item.question && (
                          <p className="font-medium text-ink text-xs flex items-center gap-1.5">
                            <span className="text-positive-600 font-semibold">Q:</span> {item.question}
                          </p>
                        )}
                        {item.sql_example && (
                          <pre className="p-1.5 bg-inert-900 text-inert-100 rounded text-[11px] font-mono overflow-x-auto max-h-24 whitespace-pre-wrap">
                            {item.sql_example}
                          </pre>
                        )}
                        {item.content && (
                          <p className="text-muted text-[11px] line-clamp-1">{item.content}</p>
                        )}
                      </div>
                    ) : (
                      <div>
                        <p className="text-ink text-xs whitespace-pre-wrap line-clamp-3 leading-relaxed">
                          {item.content}
                        </p>
                      </div>
                    )}
                  </td>

                  {/* Kind Badge */}
                  <td className="py-2.5 px-3">
                    {item.kind === 'example' ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-positive-50 text-positive-700 border border-positive-200">
                        <Code2 size={11} /> Example
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-info-50 text-info-700 border border-info-200">
                        <FileText size={11} /> Text/Rule
                      </span>
                    )}
                  </td>

                  {/* ID */}
                  <td className="py-2.5 px-3 text-muted font-mono text-[11px]">
                    #{item.id}
                  </td>

                  {/* Actions */}
                  <td className="py-2.5 px-3 text-right">
                    <div className="flex items-center justify-end gap-1 opacity-80 group-hover:opacity-100 transition-opacity">
                      <button
                        onClick={() => onUbah(item)}
                        className="p-1.5 text-muted hover:text-primary hover:bg-primary/10 rounded transition-colors cursor-pointer"
                        title="Edit Item"
                        aria-label={`Edit item #${item.id}`}
                      >
                        <Edit2 size={13} />
                      </button>
                      <button
                        onClick={() => onHapus(item.id)}
                        className="p-1.5 text-muted hover:text-danger-600 hover:bg-danger-50 rounded transition-colors cursor-pointer"
                        title="Hapus Item"
                        aria-label={`Hapus item #${item.id}`}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
