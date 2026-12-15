// Formulir seksi "Langganan AI". Props: draft, setField(field, nilai), formError, message, saving, resetting,
// onSimpan (onSubmit form), localTimezone (zona perangkat admin, untuk catatan tanggal).
export default function FormLangganan({ draft, setField, formError, message, saving, resetting, onSimpan, localTimezone }) {
  return (
    <form onSubmit={onSimpan} className="space-y-5">
      <div>
        <h3 className="font-serif text-lg text-ink">Masa langganan AI</h3>
        <p className="mt-1 text-sm leading-relaxed text-muted">Pengaturan ini hanya membatasi permintaan AI baru. Riwayat dan fitur non-AI tetap dapat digunakan.</p>
      </div>
      <fieldset disabled={saving || resetting} className="grid min-w-0 gap-x-5 gap-y-4 sm:grid-cols-2 xl:grid-cols-3">
        <label className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Mulai pada</span>
          <input type="text" inputMode="text" maxLength={16} autoComplete="off" spellCheck="false" value={draft.startsAt} onChange={event => setField('startsAt', event.target.value)} placeholder="DD/MM/YYYY HH:mm" aria-describedby="subscription-start-hint subscription-timezone-note" className="min-h-11 w-full rounded-md border border-hairline bg-surface px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
          <span id="subscription-start-hint" className="mt-1 block text-xs text-muted">Format DD/MM/YYYY HH:mm. Kosongkan untuk tanpa tanggal mulai.</span>
        </label>
        <label className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Berakhir pada</span>
          <input type="text" inputMode="text" maxLength={16} autoComplete="off" spellCheck="false" value={draft.endsAt} onChange={event => setField('endsAt', event.target.value)} placeholder="DD/MM/YYYY HH:mm" aria-describedby="subscription-end-hint subscription-timezone-note" className="min-h-11 w-full rounded-md border border-hairline bg-surface px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
          <span id="subscription-end-hint" className="mt-1 block text-xs text-muted">Format DD/MM/YYYY HH:mm. Kosongkan untuk tanpa tanggal berakhir.</span>
        </label>
        <label className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Masa tenggang (hari)</span>
          <input type="number" min="0" max="30" step="1" required value={draft.graceDays} onChange={event => setField('graceDays', event.target.value)} className="min-h-11 w-full rounded-md border border-hairline bg-surface px-3 py-2 font-mono text-sm tabular-nums text-ink focus-visible:ring-2 focus-visible:ring-primary/40" />
          <span className="mt-1 block text-xs text-muted">Akses AI berlanjut selama masa tenggang.</span>
        </label>
      </fieldset>
      <p id="subscription-timezone-note" className="rounded-md border border-hairline bg-surface-soft px-3 py-2.5 text-xs leading-relaxed text-body">Waktu tanggal mengikuti zona perangkat admin: <span className="font-medium text-ink">{localTimezone}</span>.</p>
      <label className="flex min-h-12 items-center gap-3 rounded-md border border-hairline bg-surface px-3 py-2.5 text-sm text-body">
        <input type="checkbox" checked={draft.suspended} onChange={event => setField('suspended', event.target.checked)} className="size-4 accent-primary focus-visible:ring-2 focus-visible:ring-primary/40" />
        <span><span className="block font-medium text-ink">Tangguhkan langganan AI</span><span className="mt-0.5 block text-xs text-muted">Menghentikan permintaan AI baru tanpa menonaktifkan fitur aplikasi lainnya.</span></span>
      </label>
      {formError && <p role="alert" className="rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-sm text-ink">{formError}</p>}
      {message && <p role={message.type === 'error' ? 'alert' : 'status'} aria-live="polite" className={`rounded-md border px-3 py-2.5 text-sm ${message.type === 'error' ? 'border-error/30 bg-error/5 text-ink' : 'border-success/30 bg-success/10 text-ink'}`}>{message.text}</p>}
      <div className="flex justify-end border-t border-hairline pt-4">
        <button type="submit" disabled={saving || resetting} className="min-h-11 rounded-md bg-primary-active px-5 py-2 text-sm font-semibold text-on-primary transition-colors hover:brightness-95 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-60">{saving ? 'Menyimpan…' : 'Simpan langganan'}</button>
      </div>
    </form>
  );
}
