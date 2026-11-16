import { useEffect, useId, useRef, useState } from 'react';
import { AlertCircle, Loader2, X } from 'lucide-react';

export default function RoleCreateModal({ onClose, onCreate }) {
  const dialogRef = useRef(null);
  const roleRef = useRef(null);
  const id = useId();
  const [role, setRole] = useState('');
  const [label, setLabel] = useState('');
  const [description, setDescription] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  // Dialog bawaan browser hilang seketika saat close(); kelas ini menahan
  // panelnya 180 ms lebih lama supaya animasinya sempat berjalan.
  const [menutup, setMenutup] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    const opener = document.activeElement;
    if (dialog && !dialog.open) dialog.showModal();
    roleRef.current?.focus({ preventScroll: true });
    return () => {
      if (dialog?.open) dialog.close();
      requestAnimationFrame(() => {
        if (opener?.isConnected) opener.focus({ preventScroll: true });
      });
    };
  }, []);

  const close = () => {
    if (saving || menutup) return;
    setMenutup(true);
    window.setTimeout(onClose, 180);
  };

  const submit = async (event) => {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    setError('');
    try {
      await onCreate({
        role: role.trim(),
        label: label.trim(),
        description: description.trim(),
      });
    } catch (cause) {
      setError(cause?.response?.data?.detail || 'Role belum berhasil dibuat. Periksa isian lalu coba lagi.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-description`}
      aria-busy={saving}
      onCancel={(event) => { event.preventDefault(); close(); }}
      onClick={(event) => { if (event.target === dialogRef.current) close(); }}
      className={`dialog-animasi${menutup ? ' dialog-keluar' : ''} m-auto max-h-[min(90vh,48rem)] w-[min(92vw,36rem)] overflow-y-auto rounded-lg border border-hairline bg-white p-0 text-ink shadow-xl backdrop:bg-ink/45`}
    >
      <header className="flex items-start justify-between gap-5 border-b border-hairline px-5 py-5 sm:px-7">
        <div className="min-w-0">
          <p className="mb-2 text-xs font-medium text-primary-active">AKSES DATA</p>
          <h3 id={`${id}-title`} className="font-serif text-xl leading-tight">Buat role</h3>
          <p id={`${id}-description`} className="mt-2 text-sm leading-relaxed text-body">
            Role baru belum mendapat akses database. Izin sumber perlu diatur setelah role dibuat.
          </p>
        </div>
        <button
          type="button"
          onClick={close}
          disabled={saving}
          aria-label="Tutup dialog"
          title="Tutup"
          className="inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <X size={18} aria-hidden="true" />
        </button>
      </header>

      <form onSubmit={submit} className="space-y-5 px-5 py-5 sm:px-7 sm:py-6">
        <div>
          <label htmlFor={`${id}-role`} className="block text-sm font-medium text-ink">ID role</label>
          <input
            ref={roleRef}
            id={`${id}-role`}
            required
            minLength={2}
            maxLength={30}
            pattern="[a-z][a-z0-9_]{1,29}"
            autoCapitalize="none"
            spellCheck="false"
            value={role}
            onChange={(event) => setRole(event.target.value)}
            aria-describedby={`${id}-role-help`}
            className="mt-1.5 min-h-11 w-full rounded-md border border-hairline bg-canvas px-3 font-mono text-sm focus-visible:ring-2 focus-visible:ring-primary/40"
            placeholder="contoh: analis_cabang"
          />
          <p id={`${id}-role-help`} className="mt-1.5 text-xs leading-relaxed text-muted">
            Huruf kecil, diawali huruf, gunakan angka atau garis bawah bila perlu.
          </p>
        </div>

        <div>
          <label htmlFor={`${id}-label`} className="block text-sm font-medium text-ink">Nama tampilan</label>
          <input
            id={`${id}-label`}
            required
            minLength={2}
            maxLength={80}
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            className="mt-1.5 min-h-11 w-full rounded-md border border-hairline bg-canvas px-3 text-sm focus-visible:ring-2 focus-visible:ring-primary/40"
            placeholder="contoh: Analis Cabang"
          />
        </div>

        <div>
          <label htmlFor={`${id}-description`} className="block text-sm font-medium text-ink">
            Ringkasan tugas <span className="font-normal text-muted">(opsional)</span>
          </label>
          <textarea
            id={`${id}-description`}
            maxLength={240}
            rows={3}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            className="mt-1.5 w-full resize-y rounded-md border border-hairline bg-canvas px-3 py-2 text-sm leading-relaxed focus-visible:ring-2 focus-visible:ring-primary/40"
            placeholder="Jelaskan kebutuhan data untuk role ini."
          />
          <p className="mt-1 text-right text-xs tabular-nums text-muted">{description.length}/240</p>
        </div>

        {error && (
          <div role="alert" className="flex items-start gap-2 rounded-md border border-error/30 bg-error/5 p-3 text-sm text-body">
            <AlertCircle size={16} className="mt-0.5 shrink-0 text-error" aria-hidden="true" />
            <p>{error}</p>
          </div>
        )}

        <footer className="flex flex-col-reverse gap-2 border-t border-hairline pt-4 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={close}
            disabled={saving}
            className="min-h-11 rounded-md border border-hairline bg-white px-4 text-sm text-body hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-white hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-wait disabled:opacity-60"
          >
            {saving && <Loader2 size={15} className="animate-spin" aria-hidden="true" />}
            {saving ? 'Membuat role…' : 'Buat role'}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
