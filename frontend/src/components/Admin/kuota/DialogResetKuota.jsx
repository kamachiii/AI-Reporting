import { useEffect, useRef } from 'react';

// Dialog konfirmasi "Mulai jendela kuota baru". Selalu ter-mount: kalau dilepas kondisional, animasi keluarnya
// tidak pernah sempat berjalan. Props: terbuka (confirmReset), tenant, message, resetting, onTutup, onReset.
export default function DialogResetKuota({ terbuka, tenant, message, resetting, onTutup, onReset }) {
  const dialogRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    if (terbuka) {
      dialog.classList.remove('dialog-keluar');
      if (!dialog.open) dialog.showModal();
      return undefined;
    }
    if (!dialog.open) return undefined;
    dialog.classList.add('dialog-keluar');
    const jeda = window.setTimeout(() => {
      dialog.classList.remove('dialog-keluar');
      if (dialog.open) dialog.close();
    }, 180);
    return () => window.clearTimeout(jeda);
  }, [terbuka]);

  return (
    <dialog ref={dialogRef} onClose={onTutup} aria-labelledby="quota-reset-title" aria-describedby="quota-reset-description" className="dialog-animasi m-auto w-[min(92vw,30rem)] rounded-lg border border-hairline bg-surface p-0 text-ink backdrop:bg-ink/40">
      <div className="space-y-4 p-5 sm:p-6">
        <div>
          <h2 id="quota-reset-title" className="font-serif text-xl">Mulai jendela kuota baru?</h2>
          <p id="quota-reset-description" className="mt-2 text-sm leading-relaxed text-muted">Pemakaian sejak sekarang dihitung pada jendela baru untuk {tenant?.branch_name || tenant?.branch_code}. Riwayat pemakaian tidak dihapus.</p>
        </div>
        {message?.type === 'error' && <p role="alert" className="text-sm text-error">{message.text}</p>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button type="button" onClick={onTutup} disabled={resetting} className="min-h-11 rounded-md border border-muted-soft px-4 py-2 text-sm font-medium hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">Batal</button>
          <button type="button" onClick={onReset} disabled={resetting} className="min-h-11 rounded-md bg-primary-active px-4 py-2 text-sm font-semibold text-on-primary hover:brightness-95 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">{resetting ? 'Memulai…' : 'Mulai jendela baru'}</button>
        </div>
      </div>
    </dialog>
  );
}
