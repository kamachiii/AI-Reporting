import { useState, useRef } from 'react';
import { X, Plus, ShieldAlert, Check, AlertCircle, Trash2, Lock } from 'lucide-react';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import { SECURITY_PRESETS, validateColumnPattern } from './roleConstants';

export default function ColumnChipInput({ deniedColumns = [], onChange }) {
  const { tanya, dialog } = useKonfirmasi();
  const [inputValue, setInputValue] = useState('');
  const [inputError, setInputError] = useState(null);
  const inputRef = useRef(null);

  const addColumns = (rawInput) => {
    if (!rawInput) return;
    const tokens = rawInput
      .split(/[\s,]+/)
      .map((s) => s.trim())
      .filter(Boolean);

    if (tokens.length === 0) return;

    const newCols = [...deniedColumns];
    const invalidTokens = [];
    const duplicateTokens = [];
    let addedCount = 0;

    tokens.forEach((tok) => {
      if (newCols.includes(tok)) {
        duplicateTokens.push(tok);
        return;
      }
      const val = validateColumnPattern(tok);
      if (!val.valid) {
        invalidTokens.push(tok);
        return;
      }
      newCols.push(tok);
      addedCount += 1;
    });

    if (addedCount > 0) {
      onChange(newCols);
      setInputValue('');
    }

    if (invalidTokens.length > 0) {
      setInputError(
        `Format kolom tidak valid: ${invalidTokens.slice(0, 3).join(', ')}${
          invalidTokens.length > 3 ? '…' : ''
        }. Gunakan 'tabel.kolom' atau 'prefix_*'.`
      );
    } else if (duplicateTokens.length > 0 && addedCount === 0) {
      setInputError(`Pengecualian '${duplicateTokens.join(', ')}' sudah ada di daftar.`);
    } else {
      setInputError(null);
    }
  };

  const removeColumn = (col) => {
    onChange(deniedColumns.filter((c) => c !== col));
  };

  const clearAllColumns = async () => {
    const ya = await tanya({
      judul: 'Hapus batasan kolom',
      pesan: 'Semua batasan kolom sensitif untuk role ini akan dihapus,'
        + ' sehingga kolom tersebut kembali terlihat oleh role ini.',
      teksYa: 'Hapus batasan',
    });
    if (ya) onChange([]);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      addColumns(inputValue);
    } else if (e.key === 'Backspace' && !inputValue && deniedColumns.length > 0) {
      removeColumn(deniedColumns[deniedColumns.length - 1]);
    }
  };

  const handlePaste = (e) => {
    const pasteData = e.clipboardData.getData('text');
    if (!pasteData) return;
    e.preventDefault();
    addColumns(pasteData);
  };

  // Toggle Preset keamanan
  const isPresetActive = (preset) => {
    return preset.columns.every((col) => deniedColumns.includes(col));
  };

  const togglePreset = (preset) => {
    const active = isPresetActive(preset);
    if (active) {
      // Hapus seluruh kolom milik preset ini
      const toRemove = new Set(preset.columns);
      onChange(deniedColumns.filter((c) => !toRemove.has(c)));
    } else {
      // Tambahkan kolom yang belum ada
      const toAdd = preset.columns.filter((col) => !deniedColumns.includes(col));
      onChange([...deniedColumns, ...toAdd]);
    }
  };

  return (
    <div className="space-y-2.5">
      {/* Label and Count */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <label className="text-xs font-medium text-ink flex flex-wrap items-center gap-1.5">
          <ShieldAlert size={14} className="text-primary" aria-hidden="true" />
          <span>Kolom Sensitif Dibatasi (Deny List)</span>
          <span className="text-xs font-mono tabular-nums px-1.5 py-0.5 rounded bg-surface-soft text-muted border border-hairline">
            {deniedColumns.length} dibatasi
          </span>
        </label>
        <div className="flex flex-wrap items-center gap-2">
          {deniedColumns.length > 0 && (
            <button
              type="button"
              onClick={clearAllColumns}
              className="inline-flex min-h-11 items-center gap-1 rounded-md px-2 text-xs text-muted hover:text-error transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
              title="Hapus semua batasan kolom"
            >
              <Trash2 size={12} />
              <span>Hapus Semua</span>
            </button>
          )}
          <span className="text-[11px] text-muted hidden sm:inline">
            Format: <code className="font-mono">tabel.kolom</code> atau <code className="font-mono">prefix_*</code>
          </span>
        </div>
      </div>

      {/* Preset Keamanan Bisnis Cepat */}
      <div className="space-y-1.5">
        <div className="text-[11px] font-medium text-muted">Preset Keamanan 1-Klik:</div>
        <div className="flex flex-wrap gap-1.5">
          {SECURITY_PRESETS.map((preset) => {
            const active = isPresetActive(preset);
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => togglePreset(preset)}
                title={`${preset.desc}\n\nKolom: ${preset.columns.join(', ')}`}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-colors flex items-center gap-1.5 cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                  active
                    ? 'bg-primary/10 border-primary/30 text-primary shadow-kartu'
                    : 'bg-surface border-hairline text-body hover:border-hairline-soft hover:bg-surface-soft'
                }`}
              >
                <div
                  className={`w-3.5 h-3.5 rounded flex items-center justify-center border transition-colors shrink-0 ${
                    active
                      ? 'bg-primary border-primary text-on-primary'
                      : 'border-hairline bg-canvas'
                  }`}
                  aria-hidden="true"
                >
                  {active && <Check size={10} strokeWidth={3} />}
                </div>
                <span>{preset.title}</span>
                <span className={`font-mono tabular-nums text-[10px] font-normal ${active ? 'text-primary' : 'text-muted'}`}>
                  ({preset.columns.length})
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Active Denied Columns Tag Container */}
      <div className="p-2.5 bg-canvas border border-hairline rounded-xl focus-within:border-primary/60 focus-within:ring-1 focus-within:ring-primary/20 transition-colors min-h-14 flex flex-wrap gap-1.5 items-center">
        {deniedColumns.map((col) => (
          <span
            key={col}
            className="inline-flex max-w-full min-w-0 items-center gap-1.5 px-2.5 py-1 rounded-md bg-surface-card border border-hairline text-ink font-mono text-xs shadow-kartu group"
          >
            <Lock size={10} className="text-muted-soft shrink-0" aria-hidden="true" />
            <span className="min-w-0 break-all">{col}</span>
            <button
              type="button"
              onClick={() => removeColumn(col)}
              className="text-muted hover:text-error p-0.5 rounded-xs transition-colors cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
              aria-label={`Hapus proteksi kolom ${col}`}
            >
              <X size={12} aria-hidden="true" />
            </button>
          </span>
        ))}

        {/* Input inline */}
        <div className="flex-1 min-w-36">
          <input
            ref={inputRef}
            type="text"
            value={inputValue}
            onChange={(e) => {
              setInputValue(e.target.value);
              setInputError(null);
            }}
            onKeyDown={handleKeyDown}
            onPaste={handlePaste}
            placeholder={
              deniedColumns.length === 0
                ? 'Ketik tabel.kolom (cth: untt_penjualan.hjpokok) atau prefix_*…'
                : '+ Tambah kolom (bisa dipisah koma)…'
            }
            className="w-full py-1 px-1.5 text-xs text-ink placeholder:text-muted bg-transparent focus:outline-none font-mono"
          />
        </div>

        {inputValue.trim() && (
          <button
            type="button"
            onClick={() => addColumns(inputValue)}
            className="px-2.5 py-1 rounded-md bg-primary text-on-primary text-xs font-medium hover:bg-primary-active transition-colors flex items-center gap-1 cursor-pointer focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
          >
            <Plus size={12} aria-hidden="true" />
            <span>Tambah</span>
          </button>
        )}
      </div>

      {/* Error message */}
      {inputError && (
        <div className="flex items-center gap-1.5 text-xs text-error animate-fade-in" role="alert">
          <AlertCircle size={13} className="shrink-0" aria-hidden="true" />
          <span>{inputError}</span>
        </div>
      )}

      {deniedColumns.length === 0 && (
        <p className="text-[11px] text-muted italic">
          Tidak ada batasan kolom aktif (seluruh kolom pada tabel diizinkan dapat diakses oleh role ini).
        </p>
      )}
      {dialog}
    </div>
  );
}
