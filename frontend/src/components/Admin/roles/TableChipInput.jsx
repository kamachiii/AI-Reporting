import { useState, useRef } from 'react';
import { X, Plus, Database, AlertCircle, Trash2 } from 'lucide-react';
import { TABLE_LABEL_MAP, validateTableName, STANDARD_MODULES } from './roleConstants';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import TableCatalogModal from './TableCatalogModal';

const ALL_KNOWN_TABLES = STANDARD_MODULES.flatMap((mod) => mod.tables);

export default function TableChipInput({ tables = [], onChange, label = 'Tabel Diizinkan' }) {
  const { tanya, dialog } = useKonfirmasi();
  const [inputValue, setInputValue] = useState('');
  const [inputError, setInputError] = useState(null);
  const [showCatalog, setShowCatalog] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(-1);
  const inputRef = useRef(null);

  const suggestions = inputValue.trim()
    ? ALL_KNOWN_TABLES.filter(
        (t) =>
          !tables.includes(t.name) &&
          (t.name.toLowerCase().includes(inputValue.toLowerCase()) ||
            t.label.toLowerCase().includes(inputValue.toLowerCase()))
      ).slice(0, 6)
    : [];

  const addTables = (rawInput) => {
    if (!rawInput) return;
    // Dukung pemisahan berdasarkan koma, baris baru, atau spasi
    const tokens = rawInput
      .split(/[\s,]+/)
      .map((s) => s.trim())
      .filter(Boolean);

    if (tokens.length === 0) return;

    const newTables = [...tables];
    const invalidTokens = [];
    const duplicateTokens = [];
    let addedCount = 0;

    tokens.forEach((tok) => {
      if (newTables.includes(tok)) {
        duplicateTokens.push(tok);
        return;
      }
      const val = validateTableName(tok);
      if (!val.valid) {
        invalidTokens.push(tok);
        return;
      }
      newTables.push(tok);
      addedCount += 1;
    });

    if (addedCount > 0) {
      onChange(newTables);
      setInputValue('');
      setShowSuggestions(false);
      setHighlightedIndex(-1);
    }

    if (invalidTokens.length > 0) {
      setInputError(
        `Format tabel tidak valid: ${invalidTokens.slice(0, 3).join(', ')}${
          invalidTokens.length > 3 ? '…' : ''
        }. Hanya huruf, angka, dan underscore (_).`
      );
    } else if (duplicateTokens.length > 0 && addedCount === 0) {
      setInputError(`Tabel '${duplicateTokens.join(', ')}' sudah ada di daftar.`);
    } else {
      setInputError(null);
    }
  };

  const removeTable = (tableName) => {
    onChange(tables.filter((t) => t !== tableName));
  };

  const clearAllTables = async () => {
    const ya = await tanya({
      judul: 'Kosongkan daftar',
      pesan: `Seluruh isi daftar ${label.toLowerCase()} untuk role ini akan dihapus.`,
      teksYa: 'Kosongkan',
    });
    if (ya) onChange([]);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      if (suggestions.length > 0) {
        e.preventDefault();
        setShowSuggestions(true);
        setHighlightedIndex((prev) => (prev < suggestions.length - 1 ? prev + 1 : 0));
      }
    } else if (e.key === 'ArrowUp') {
      if (suggestions.length > 0) {
        e.preventDefault();
        setShowSuggestions(true);
        setHighlightedIndex((prev) => (prev > 0 ? prev - 1 : suggestions.length - 1));
      }
    } else if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      if (showSuggestions && highlightedIndex >= 0 && highlightedIndex < suggestions.length) {
        addTables(suggestions[highlightedIndex].name);
      } else {
        addTables(inputValue);
      }
    } else if (e.key === 'Tab' && showSuggestions && highlightedIndex >= 0) {
      e.preventDefault();
      addTables(suggestions[highlightedIndex].name);
    } else if (e.key === 'Backspace' && !inputValue && tables.length > 0) {
      removeTable(tables[tables.length - 1]);
    } else if (e.key === 'Escape') {
      setShowSuggestions(false);
      setHighlightedIndex(-1);
    }
  };

  const handlePaste = (e) => {
    const pasteData = e.clipboardData.getData('text');
    if (!pasteData) return;
    e.preventDefault();
    addTables(pasteData);
  };

  return (
    <div className="space-y-2">
      {/* Top action bar */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <label className="text-xs font-medium text-ink flex flex-wrap items-center gap-1.5">
          <span>{label}</span>
          <span className="text-xs font-mono tabular-nums px-1.5 py-0.5 rounded bg-surface-soft text-muted border border-hairline">
            {tables.length} tabel
          </span>
        </label>
        <div className="flex flex-wrap items-center gap-2">
          {tables.length > 2 && (
            <button
              type="button"
              onClick={clearAllTables}
              className="inline-flex min-h-11 items-center gap-1 rounded-md px-2 text-xs text-muted hover:text-error transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
              title={`Hapus semua ${label.toLowerCase()}`}
            >
              <Trash2 size={12} />
              <span>Kosongkan</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowCatalog(true)}
            className="inline-flex min-h-11 items-center gap-1 rounded-md px-2 text-xs text-primary hover:text-primary-active font-medium hover:underline cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
          >
            <Database size={13} aria-hidden="true" />
            <span>Katalog Tabel</span>
          </button>
        </div>
      </div>

      {/* Interactive Tag Container */}
      <div className="p-2.5 bg-canvas border border-hairline rounded-xl focus-within:border-primary/60 focus-within:ring-1 focus-within:ring-primary/20 transition-colors min-h-16 flex flex-wrap gap-1.5 items-center">
        {tables.map((tbl) => {
          const label = TABLE_LABEL_MAP[tbl];
          return (
            <span
              key={tbl}
              title={label ? `${tbl} (${label})` : tbl}
              className="inline-flex max-w-full min-w-0 items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-hairline text-ink font-mono text-xs shadow-kartu group hover:border-hairline-soft transition-colors"
            >
              <span className="min-w-0 break-all">{tbl}</span>
              {label && (
                <span className="font-sans text-[10px] text-muted max-w-28 truncate hidden sm:inline">
                  • {label}
                </span>
              )}
              <button
                type="button"
                onClick={() => removeTable(tbl)}
                className="text-muted hover:text-error p-0.5 rounded-xs transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
                aria-label={`Hapus tabel ${tbl}`}
              >
                <X size={12} aria-hidden="true" />
              </button>
            </span>
          );
        })}

        {/* Input inline */}
        <div className="relative flex-1 min-w-36">
          <input
            ref={inputRef}
            type="text"
            value={inputValue}
            onChange={(e) => {
              setInputValue(e.target.value);
              setInputError(null);
              setShowSuggestions(true);
              setHighlightedIndex(-1);
            }}
            onFocus={() => {
              setShowSuggestions(true);
              setHighlightedIndex(-1);
            }}
            onBlur={() => {
              setTimeout(() => setShowSuggestions(false), 200);
            }}
            onKeyDown={handleKeyDown}
            onPaste={handlePaste}
            placeholder={
              tables.length === 0
                ? 'Ketik nama tabel lalu tekan Enter…'
                : '+ Tambah tabel (bisa dipisah koma)…'
            }
            className="w-full py-1 px-1.5 text-xs text-ink placeholder:text-muted bg-transparent focus:outline-none font-mono"
            role="combobox"
            aria-expanded={showSuggestions && suggestions.length > 0}
            aria-autocomplete="list"
          />

          {/* Autocomplete Suggestions Popup */}
          {showSuggestions && suggestions.length > 0 && (
            <div
              className="absolute left-0 top-full mt-1.5 w-72 bg-white border border-hairline rounded-xl shadow-lg z-30 py-1.5 overflow-hidden"
              role="listbox"
            >
              <div className="px-3 py-1 text-[10px] uppercase font-semibold text-muted tracking-wider border-b border-hairline bg-surface-soft flex items-center justify-between">
                <span>Saran Tabel Standar</span>
                <span className="font-normal lowercase text-[9px] text-muted">↑↓ pilih · enter tambah</span>
              </div>
              {suggestions.map((s, idx) => {
                const isHighlighted = idx === highlightedIndex;
                return (
                  <button
                    key={s.name}
                    type="button"
                    role="option"
                    aria-selected={isHighlighted}
                    onMouseEnter={() => setHighlightedIndex(idx)}
                    onMouseDown={(e) => {
                      e.preventDefault();
                      addTables(s.name);
                    }}
                    className={`w-full text-left px-3 py-1.5 flex flex-col text-xs transition-colors cursor-pointer ${
                      isHighlighted
                        ? 'bg-primary/10 border-l-2 border-primary text-ink'
                        : 'hover:bg-surface-soft text-body'
                    }`}
                  >
                    <span className="font-mono font-medium text-ink">{s.name}</span>
                    <span className="text-[10px] text-muted truncate">{s.label}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {inputValue.trim() && (
          <button
            type="button"
            onClick={() => addTables(inputValue)}
            className="px-2.5 py-1 rounded-md bg-primary text-white text-xs font-medium hover:bg-primary-active transition-colors flex items-center gap-1 cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
          >
            <Plus size={12} aria-hidden="true" />
            <span>Tambah</span>
          </button>
        )}
      </div>

      {/* Validation or format errors */}
      {inputError && (
        <div className="flex items-center gap-1.5 text-xs text-error animate-fade-in" role="alert">
          <AlertCircle size={13} className="shrink-0" aria-hidden="true" />
          <span>{inputError}</span>
        </div>
      )}

      {tables.length === 0 && (
        <div className="flex items-center gap-2 text-xs text-body-strong bg-surface-card border border-hairline p-3 rounded-xl">
          <AlertCircle size={14} className="shrink-0 text-warning" aria-hidden="true" />
          <span>Izin role memerlukan minimal 1 tabel diizinkan agar kueri AI dapat bekerja.</span>
        </div>
      )}

      {/* Catalog Modal */}
      <TableCatalogModal
        isOpen={showCatalog}
        onClose={() => setShowCatalog(false)}
        selectedTables={tables}
        onApply={(newTables) => onChange(newTables)}
      />
      {dialog}
    </div>
  );
}
