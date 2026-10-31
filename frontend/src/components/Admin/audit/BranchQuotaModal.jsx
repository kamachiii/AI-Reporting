import { useEffect, useRef, useState } from 'react';
import { X, Loader2, Gauge } from 'lucide-react';

const PRESETS = [25000, 50000, 100000, 250000];
const inputClass = 'w-full rounded-md border border-hairline bg-white px-3 py-2 text-sm font-mono tabular-nums text-ink focus-visible:ring-2 focus-visible:ring-primary/40';

export default function BranchQuotaModal({ isOpen, onClose, branch, onSave, isSaving }) {
  const [tokenQuota, setTokenQuota] = useState(() => branch?.daily_token_quota == null ? '' : String(branch.daily_token_quota));
  const [usdQuota, setUsdQuota] = useState(() => branch?.daily_cost_quota_usd == null ? '' : String(branch.daily_cost_quota_usd));
  const [error, setError] = useState('');
  const dialogRef = useRef(null);

  useEffect(() => {
    if (!isOpen || !branch) return undefined;
    const previousFocus = document.activeElement;
    dialogRef.current?.querySelector('input')?.focus();
    return () => {
      if (previousFocus instanceof HTMLElement) previousFocus.focus();
    };
  }, [isOpen, branch]);

  if (!isOpen || !branch) return null;

  const handleSubmit = (event) => {
    event.preventDefault();
    const tokenValue = tokenQuota.trim() === '' ? null : Number(tokenQuota);
    const usdText = usdQuota.trim();
    const usdValue = usdText === '' ? null : Number(usdText);
    const decimalPlaces = usdText.includes('.') ? usdText.split('.')[1].length : 0;

    if (tokenValue !== null && (!Number.isInteger(tokenValue) || tokenValue < 1000 || tokenValue > 2147483647)) {
      setError('Batas token harus antara 1.000 dan 2.147.483.647, atau dikosongkan.');
      return;
    }
    if (usdValue !== null && (!Number.isFinite(usdValue) || usdValue <= 0 || decimalPlaces > 8)) {
      setError('Batas USD harus lebih dari 0 dengan maksimal 8 angka desimal.');
      return;
    }

    setError('');
    onSave(branch.branch_code, {
      daily_token_quota: tokenValue,
      daily_cost_quota_usd: usdText === '' ? null : usdText,
    });
  };

  const handleDialogKeyDown = (event) => {
    if (event.key === 'Escape') {
      if (!isSaving) onClose();
      return;
    }
    if (event.key !== 'Tab' || !dialogRef.current) return;
    const controls = [...dialogRef.current.querySelectorAll('button:not([disabled]), input:not([disabled])')];
    const first = controls[0];
    const last = controls[controls.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last?.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first?.focus();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={(event) => { if (event.target === event.currentTarget && !isSaving) onClose(); }}
    >
      <section
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="branch-quota-title"
        onKeyDown={handleDialogKeyDown}
        className="relative max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-xl border border-hairline bg-white p-6 shadow-xl"
      >
        <button
          type="button"
          aria-label="Tutup pengaturan batas pemakaian"
          title="Tutup"
          onClick={onClose}
          disabled={isSaving}
          className="absolute right-4 top-4 rounded-md p-1 text-muted hover:text-ink disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary/40"
        >
          <X size={20} aria-hidden="true" />
        </button>

        <div className="mb-2 flex items-center gap-2 text-primary">
          <Gauge size={20} aria-hidden="true" />
          <h2 id="branch-quota-title" className="font-serif text-lg text-ink">Batas pemakaian harian</h2>
        </div>
        <p className="mb-5 pr-6 text-xs leading-relaxed text-muted">
          Atur batas bersama untuk tenant/cabang <strong className="text-ink">{branch.branch_name} ({branch.branch_code})</strong>. Jika salah satu batas aktif tercapai, permintaan AI baru ditolak sampai reset pukul 00.00 WIB atau admin mengubah batas. Permintaan yang sudah berjalan tetap dapat selesai dan melewati batas.
        </p>

        {error && <p role="alert" className="mb-4 rounded-md border border-error/20 bg-error/10 p-2.5 text-xs text-error">{error}</p>}

        <form onSubmit={handleSubmit} className="space-y-5">
          <fieldset className="space-y-3">
            <legend className="text-sm font-medium text-ink">Kuota token</legend>
            <label htmlFor="daily-token-quota" className="block text-xs text-muted">Batas token per hari</label>
            <input
              id="daily-token-quota"
              type="number"
              min="1000"
              max="2147483647"
              step="1"
              value={tokenQuota}
              onChange={(event) => setTokenQuota(event.target.value)}
              className={inputClass}
              placeholder="Tanpa batas token"
            />
            <div className="flex flex-wrap gap-2" aria-label="Preset kuota token">
              {PRESETS.map((preset) => (
                <button
                  type="button"
                  key={preset}
                  onClick={() => setTokenQuota(String(preset))}
                  className={`rounded border px-2.5 py-1.5 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${Number(tokenQuota) === preset ? 'border-primary bg-primary text-white' : 'border-hairline text-ink hover:bg-surface-soft'}`}
                >
                  {preset.toLocaleString('id-ID')}
                </button>
              ))}
            </div>
            <p className="text-[11px] leading-relaxed text-muted">Termasuk seluruh token provider dan perkiraan saat rincian token tidak tersedia. Kosongkan untuk menonaktifkan batas token.</p>
          </fieldset>

          <fieldset className="space-y-3 border-t border-hairline-soft pt-4">
            <legend className="text-sm font-medium text-ink">Anggaran estimasi USD</legend>
            <label htmlFor="daily-usd-quota" className="block text-xs text-muted">Batas biaya per hari (USD)</label>
            <input
              id="daily-usd-quota"
              type="number"
              min="0.00000001"

              step="any"
              value={usdQuota}
              onChange={(event) => setUsdQuota(event.target.value)}
              className={inputClass}
              placeholder="Tanpa batas USD"
            />
            <p className="text-[11px] leading-relaxed text-muted">Dihitung dari tarif manual USD yang disimpan saat panggilan. Panggilan bertarif IDR atau tanpa estimasi tidak dikonversi dan tidak masuk hitungan USD. Ini bukan tagihan aktual provider. Kosongkan untuk menonaktifkan batas USD.</p>
          </fieldset>

          <div className="flex justify-end gap-2 border-t border-hairline-soft pt-4">
            <button
              type="button"
              onClick={onClose}
              disabled={isSaving}
              className="rounded-md border border-hairline px-4 py-2 text-sm text-muted transition-colors hover:bg-surface-soft disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="inline-flex items-center gap-1.5 rounded-md bg-primary px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary/90 disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              {isSaving && <Loader2 size={14} className="animate-spin motion-reduce:animate-none" aria-hidden="true" />}
              Simpan batas
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
