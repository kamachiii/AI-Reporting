import { useState, useMemo, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Search, Check, Database, Layers } from 'lucide-react';
import { STANDARD_MODULES } from './roleConstants';

export default function TableCatalogModal({ isOpen, onClose, selectedTables = [], onApply }) {
  const [activeModuleId, setActiveModuleId] = useState('all');
  const [searchTerm, setSearchTerm] = useState('');
  const [tempSelected, setTempSelected] = useState(selectedTables);

  const [prevIsOpen, setPrevIsOpen] = useState(isOpen);

  // Sinkronkan state setiap kali modal dibuka tanpa cascading renders
  if (isOpen !== prevIsOpen) {
    setPrevIsOpen(isOpen);
    if (isOpen) {
      setTempSelected([...selectedTables]);
      setSearchTerm('');
      setActiveModuleId('all');
    }
  }

  // Tangani tombol Escape untuk menutup modal
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  const allTables = useMemo(() => {
    const list = [];
    STANDARD_MODULES.forEach((mod) => {
      mod.tables.forEach((t) => {
        list.push({ ...t, moduleId: mod.id, moduleName: mod.name });
      });
    });
    return list;
  }, []);

  const filteredTables = useMemo(() => {
    const term = searchTerm.toLowerCase().trim();
    return allTables.filter((t) => {
      const matchModule = activeModuleId === 'all' || t.moduleId === activeModuleId;
      const matchSearch = !term || t.name.toLowerCase().includes(term) || t.label.toLowerCase().includes(term);
      return matchModule && matchSearch;
    });
  }, [allTables, activeModuleId, searchTerm]);

  const isSelected = (tableName) => tempSelected.includes(tableName);

  const toggleTable = (tableName) => {
    if (isSelected(tableName)) {
      setTempSelected(tempSelected.filter((t) => t !== tableName));
    } else {
      setTempSelected([...tempSelected, tableName]);
    }
  };

  const handleCardKeyDown = (e, tableName) => {
    if (e.key === ' ' || e.key === 'Enter') {
      e.preventDefault();
      toggleTable(tableName);
    }
  };

  const selectAllFiltered = () => {
    const toAdd = filteredTables.map((t) => t.name).filter((name) => !tempSelected.includes(name));
    setTempSelected([...tempSelected, ...toAdd]);
  };

  const deselectAllFiltered = () => {
    const namesToRemove = new Set(filteredTables.map((t) => t.name));
    setTempSelected(tempSelected.filter((name) => !namesToRemove.has(name)));
  };

  const handleSave = () => {
    onApply(tempSelected);
    onClose();
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4 backdrop-blur-xs"
          onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="catalog-modal-title"
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.96 }}
            transition={{ duration: 0.15 }}
            className="bg-white border border-hairline rounded-xl shadow-xl w-full max-w-3xl max-h-[85vh] flex flex-col overflow-hidden"
          >
            {/* Header */}
            <div className="px-6 py-4 border-b border-hairline flex items-center justify-between bg-canvas">
              <div className="flex items-center gap-2.5">
                <div className="p-2 rounded-lg bg-primary/10 text-primary">
                  <Database size={18} aria-hidden="true" />
                </div>
                <div>
                  <h3 id="catalog-modal-title" className="font-serif text-lg text-ink font-medium">
                    Katalog Tabel Dealership (DMS)
                  </h3>
                  <p className="text-xs text-muted">
                    Pilih tabel transaksi & master yang diizinkan untuk diakses oleh kueri AI.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="p-1.5 rounded-lg text-muted hover:text-ink hover:bg-surface-soft transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
                aria-label="Tutup katalog"
                title="Tutup (Esc)"
              >
                <X size={18} aria-hidden="true" />
              </button>
            </div>

            {/* Search & Module Filters */}
            <div className="p-4 border-b border-hairline bg-white space-y-3">
              <div className="relative">
                <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Cari tabel (cth: untt_penjualan, servis, jurnal, customer)…"
                  className="w-full pl-9 pr-9 py-2 bg-canvas border border-hairline rounded-lg text-xs text-ink placeholder:text-muted focus:outline-none focus:border-primary focus:ring-2 focus:ring-primary/30 transition-colors"
                />
                {searchTerm && (
                  <button
                    type="button"
                    onClick={() => setSearchTerm('')}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-muted hover:text-ink transition-colors cursor-pointer"
                    aria-label="Bersihkan pencarian"
                  >
                    <X size={14} />
                  </button>
                )}
              </div>

              {/* Category Tabs */}
              <div className="flex items-center gap-1.5 p-1 rounded-md bg-surface-soft border border-hairline overflow-x-auto text-xs">
                <button
                  type="button"
                  onClick={() => setActiveModuleId('all')}
                  className={`px-3 py-1.5 rounded font-medium whitespace-nowrap transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                    activeModuleId === 'all'
                      ? 'bg-primary text-white shadow-sm'
                      : 'text-muted hover:text-ink'
                  }`}
                >
                  Semua Modul <span className="font-mono tabular-nums">({allTables.length})</span>
                </button>
                {STANDARD_MODULES.map((mod) => {
                  const isCurrent = activeModuleId === mod.id;
                  return (
                    <button
                      key={mod.id}
                      type="button"
                      onClick={() => setActiveModuleId(mod.id)}
                      className={`px-3 py-1.5 rounded font-medium whitespace-nowrap transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                        isCurrent
                          ? 'bg-primary text-white shadow-sm'
                          : 'text-muted hover:text-ink'
                      }`}
                    >
                      {mod.name} <span className="font-mono tabular-nums">({mod.tables.length})</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Actions bar above table list */}
            <div className="px-6 py-2.5 bg-surface-soft border-b border-hairline flex items-center justify-between text-xs text-muted">
              <div className="flex items-center gap-2">
                <span>
                  Menampilkan <span className="font-mono tabular-nums">{filteredTables.length}</span> tabel
                </span>
                <span>•</span>
                <span className="font-semibold text-ink font-mono tabular-nums">{tempSelected.length} dipilih</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={selectAllFiltered}
                  className="text-primary hover:underline font-medium cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none rounded px-1"
                >
                  Pilih Semua Hasil
                </button>
                <span>|</span>
                <button
                  type="button"
                  onClick={deselectAllFiltered}
                  className="text-muted hover:text-ink font-medium cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none rounded px-1"
                >
                  Batal Semua
                </button>
              </div>
            </div>

            {/* Grid List */}
            <div className="flex-1 overflow-y-auto p-4 space-y-2">
              {filteredTables.length === 0 ? (
                <div className="py-12 text-center text-muted text-xs">
                  Tidak ada tabel yang cocok dengan pencarian &apos;{searchTerm}&apos;.
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  {filteredTables.map((tbl) => {
                    const checked = isSelected(tbl.name);
                    return (
                      <div
                        key={tbl.name}
                        onClick={() => toggleTable(tbl.name)}
                        onKeyDown={(e) => handleCardKeyDown(e, tbl.name)}
                        role="checkbox"
                        aria-checked={checked}
                        tabIndex={0}
                        className={`p-3 rounded-xl border transition-colors cursor-pointer flex items-start gap-3 select-none focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                          checked
                            ? 'border-primary/50 bg-primary/5 shadow-kartu'
                            : 'border-hairline bg-white hover:border-hairline-soft hover:bg-canvas'
                        }`}
                      >
                        <div
                          className={`w-4 h-4 rounded mt-0.5 flex items-center justify-center border transition-colors shrink-0 ${
                            checked
                              ? 'bg-primary border-primary text-white'
                              : 'border-hairline bg-canvas'
                          }`}
                          aria-hidden="true"
                        >
                          {checked && <Check size={11} strokeWidth={3} />}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-xs font-semibold text-ink truncate">
                              {tbl.name}
                            </span>
                          </div>
                          <p className="text-xs text-muted mt-0.5 line-clamp-1">
                            {tbl.label}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Footer */}
            <div className="px-6 py-3.5 border-t border-hairline bg-canvas flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-xs text-muted">
                <Layers size={14} aria-hidden="true" />
                <span>
                  <strong className="font-mono tabular-nums text-ink">{tempSelected.length}</strong> tabel akan diizinkan untuk role ini
                </span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="px-4 py-2 rounded-lg text-xs font-medium text-muted hover:text-ink hover:bg-surface-soft border border-hairline transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
                >
                  Batal
                </button>
                <button
                  type="button"
                  onClick={handleSave}
                  className="px-4 py-2 rounded-lg text-xs font-medium text-white bg-primary hover:bg-primary-active transition-colors shadow-kartu cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
                >
                  Terapkan Pilihan
                </button>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
