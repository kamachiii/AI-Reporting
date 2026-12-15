import PemilihData from '../common/PemilihData';

// Formulir seksi "Kuota & reset". Props: draft (isian), setField(field, nilai), formError, message, saving,
// resetting, onSimpan (onSubmit form).
export default function FormKuota({ draft, setField, formError, message, saving, resetting, onSimpan }) {
  return (
    <form onSubmit={onSimpan} className="space-y-5">
      <div>
        <h3 className="font-serif text-lg text-ink">Kuota & jadwal reset</h3>
        <p className="mt-1 text-sm leading-relaxed text-muted">Kosongkan batas yang tidak ingin digunakan. Batas biaya memakai estimasi tarif yang tercatat, bukan tagihan aktual provider.</p>
      </div>
      <fieldset disabled={saving || resetting} className="grid min-w-0 gap-x-5 gap-y-4 sm:grid-cols-2 xl:grid-cols-3">
        <label className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Batas token per periode</span>
          <input type="number" inputMode="numeric" min="1000" max="2147483647" step="1" value={draft.dailyTokenQuota} onChange={event => setField('dailyTokenQuota', event.target.value)} placeholder="Tanpa batas token" className="min-h-11 w-full rounded-md border border-hairline bg-surface px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
          <span className="mt-1 block text-xs text-muted">Kosongkan jika tidak ingin membatasi token.</span>
        </label>
        <label className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Batas biaya per periode (USD)</span>
          <input type="number" inputMode="decimal" min="0.00000001" step="any" value={draft.cycleCostQuota} onChange={event => setField('cycleCostQuota', event.target.value)} placeholder="Tanpa batas" className="min-h-11 w-full rounded-md border border-hairline bg-surface px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
        </label>
        <label className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Batas biaya bulanan (USD)</span>
          <input type="number" inputMode="decimal" min="0.00000001" step="any" value={draft.monthlyCostQuota} onChange={event => setField('monthlyCostQuota', event.target.value)} placeholder="Tanpa batas" className="min-h-11 w-full rounded-md border border-hairline bg-surface px-3 py-2 font-mono text-sm tabular-nums text-ink placeholder:font-sans placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
        </label>
        <div className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Periode kuota token & biaya siklus</span>
          <PemilihData
            label="Periode kuota"
            judul="Pilih periode kuota"
            nilai={draft.period}
            cadangan="Pilih periode"
            pilihan={[{ value: 'daily', label: 'Harian' }, { value: 'weekly', label: 'Mingguan' }, { value: 'monthly', label: 'Bulanan' }]}
            onPilih={(nilai) => setField('period', nilai)}
            cariPlaceholder="Cari periode"
            kelasTombol="min-h-11 w-full"
          />
        </div>
        <label className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Jam reset</span>
          <input type="time" step="60" required value={draft.resetTime} onChange={event => setField('resetTime', event.target.value)} className="min-h-11 w-full rounded-md border border-hairline bg-surface px-3 py-2 font-mono text-sm tabular-nums text-ink focus-visible:ring-2 focus-visible:ring-primary/40" />
        </label>
        <label className="block min-w-0">
          <span className="mb-1.5 block text-sm font-medium text-body">Zona waktu reset</span>
          <input type="text" required value={draft.timezone} onChange={event => setField('timezone', event.target.value)} placeholder="Asia/Jakarta" autoComplete="off" spellCheck="false" className="min-h-11 w-full rounded-md border border-hairline bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40" />
          <span className="mt-1 block text-xs text-muted">Contoh: Asia/Jakarta (WIB).</span>
        </label>
      </fieldset>
      {formError && <p role="alert" className="rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-sm text-ink">{formError}</p>}
      {message && <p role={message.type === 'error' ? 'alert' : 'status'} aria-live="polite" className={`rounded-md border px-3 py-2.5 text-sm ${message.type === 'error' ? 'border-error/30 bg-error/5 text-ink' : 'border-success/30 bg-success/10 text-ink'}`}>{message.text}</p>}
      <div className="flex justify-end border-t border-hairline pt-4">
        <button type="submit" disabled={saving || resetting} className="min-h-11 rounded-md bg-primary-active px-5 py-2 text-sm font-semibold text-on-primary transition-colors hover:brightness-95 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-60">{saving ? 'Menyimpan…' : 'Simpan kuota'}</button>
      </div>
    </form>
  );
}
