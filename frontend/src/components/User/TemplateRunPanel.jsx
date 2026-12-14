import { useState } from 'react';
import { CalendarDays, Check } from 'lucide-react';
import { bagiIsian, isianSah, kunciPeriodeRun, petunjukIsian, pilihanPeriodeRun, templateControl } from '../../utils/templateOptions';
import { templateVariables } from '../../utils/aiUsage';

const grains = [['question', 'Sesuai pertanyaan'], ['day', 'Per hari'], ['month', 'Per bulan'], ['year', 'Per tahun']];

function Pertanyaan({ teks }) {
  return bagiIsian(teks).map((bagian, i) => bagian.isian
    ? <span key={i} className="rounded bg-primary/10 px-1 text-primary-active">{bagian.isian}</span>
    : bagian.teks);
}

// Layar Jalankan: hanya hal yang perlu diputuskan sebelum laporan dibuat (isian, periode) dan cakupan yang
// dihitung otomatis. Pengaturan teknis ada di "Lanjutan", dan menyunting template tetap lewat Edit.
export default function TemplateRunPanel({ draft, variables, onVariablesChange, onChange, preview, previewing, galat, konflik, disabled }) {
  const keys = templateVariables(draft.questions.join('\n'));
  // Setelan tersimpan template dicatat saat layar dibuka agar tetap bisa dipilih lagi sesudah mencoba periode lain.
  const [periodeAsli] = useState(() => draft.settings.period);
  const pilihan = pilihanPeriodeRun(periodeAsli);
  const periode = draft.settings.period || { kind: 'question' };
  const aktif = kunciPeriodeRun(periode, pilihan);
  const setPeriode = (period) => onChange({ ...draft, settings: { ...draft.settings, period } });
  const bisaGanti = konflik.filter((k) => k.can_replace);
  const tetap = konflik.filter((k) => !k.can_replace);
  const adaDiganti = draft.settings.question_options.some((o) => o?.replace_explicit);
  const gantiPeriode = (nilai) => onChange({ ...draft, settings: { ...draft.settings, question_options: draft.questions.map((_, i) => {
    const lama = draft.settings.question_options[i] || {};
    return !nilai || bisaGanti.some((k) => k.index === i) ? { ...lama, replace_explicit: nilai } : lama;
  }) } });

  return <div className="mx-auto max-w-2xl space-y-9">
    <header>
      <h3 className="font-serif text-2xl leading-tight text-balance">{draft.name}</h3>
      <p className="mt-1 text-sm text-muted">Laporan ini berisi <span className="tabular-nums">{draft.questions.length}</span> pertanyaan.</p>
    </header>

    <ol aria-label="Pertanyaan dalam laporan" className="space-y-3">
      {draft.questions.map((teks, i) => <li key={i} className="flex gap-3">
        <span className="w-4 shrink-0 pt-0.5 text-right text-sm tabular-nums text-muted-soft">{i + 1}</span>
        <div className="min-w-0">
          <p className="whitespace-pre-line break-words text-sm leading-relaxed text-ink"><Pertanyaan teks={teks} /></p>
          {preview?.items[i] && <p className="mt-0.5 flex items-center gap-1.5 text-xs text-muted"><CalendarDays size={12} aria-hidden="true" className="shrink-0" /><span className="tabular-nums">{preview.items[i].scope_label}</span></p>}
        </div>
      </li>)}
    </ol>

    {keys.length > 0 && <section aria-labelledby="run-isian" className="space-y-4 border-t border-hairline pt-7">
      <div>
        <h4 id="run-isian" className="text-sm font-medium text-ink">Lengkapi dulu</h4>
        <p className="mt-0.5 text-xs text-muted">Bagian bertanda warna di atas diisi sebelum laporan dijalankan.</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">{keys.map((key) => {
        const nilai = variables[key] || '';
        const { petunjuk, contoh, galat: pesan } = petunjukIsian(key);
        const salah = nilai.trim() !== '' && !isianSah(key, nilai);
        return <label key={key} className="block text-sm text-ink">
          <span className="rounded bg-primary/10 px-1 text-primary-active">{key}</span>
          <input aria-label={`Isian ${key}`} disabled={disabled} aria-invalid={salah || undefined} aria-describedby={`${key}-info`} placeholder={contoh ? `Contoh: ${contoh}` : ''} maxLength={500} value={nilai}
            inputMode={/^tahun/i.test(key) ? 'numeric' : undefined} className={`${templateControl} mt-2 w-full ${salah ? 'border-danger-300' : ''}`} onChange={(e) => onVariablesChange({ ...variables, [key]: e.target.value })} />
          <span id={`${key}-info`} className={`mt-1 block text-xs ${salah ? 'text-danger-700' : 'text-muted'}`}>{salah ? pesan : petunjuk}</span>
        </label>;
      })}</div>
    </section>}

    <section aria-labelledby="run-periode" className="space-y-3 border-t border-hairline pt-7">
      <h4 id="run-periode" className="text-sm font-medium text-ink">Periode laporan</h4>
      <div role="group" aria-label="Periode laporan" className="flex flex-wrap gap-2">
        {[...pilihan, { kunci: 'tanggal', label: 'Pilih tanggal', period: { kind: 'custom', start: '', end: '' } }].map((p) => {
          const dipilih = aktif === p.kunci;
          return <button key={p.kunci} type="button" aria-pressed={dipilih} disabled={disabled} onClick={() => setPeriode(p.kunci === 'tanggal' && periode.kind === 'custom' ? periode : p.period)}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40 ${dipilih ? 'border-ink bg-ink text-canvas' : 'border-hairline bg-surface text-body hover:border-primary/40'}`}>
            {dipilih && <Check size={14} aria-hidden="true" />}{p.label}
          </button>;
        })}
      </div>
      {aktif === 'tanggal' && <div className="grid max-w-md gap-3 sm:grid-cols-2">{[['start', 'Dari tanggal'], ['end', 'Sampai tanggal']].map(([key, teks]) => <label key={key} className="block text-xs text-muted">{teks}
        <input type="date" aria-label={teks} disabled={disabled} className={`${templateControl} mt-1.5 block w-full tabular-nums`} value={periode[key] || ''} onChange={(e) => setPeriode({ ...periode, [key]: e.target.value })} /></label>)}</div>}
      <p className="text-xs text-muted" aria-live="polite">{previewing ? 'Menghitung cakupan…' : aktif === 'asli' && periode.kind === 'question' ? 'Tanggal mengikuti isi tiap pertanyaan.' : preview ? 'Tanggal pastinya tampil di bawah tiap pertanyaan.' : ''}</p>
    </section>

    {(galat || konflik.length > 0) && <div role="alert" className="space-y-3 rounded-lg border border-danger-200 bg-danger-50 p-3 text-sm text-danger-700">
      {tetap.length > 0 ? <>
        <p>{tetap.length === 1 ? 'Satu pertanyaan' : `${tetap.length} pertanyaan`} punya periode sendiri yang tidak bisa diganti, misalnya perbandingan dua tahun.</p>
        <ul className="space-y-1 text-xs">{tetap.map((k) => <li key={k.index}>Pertanyaan {k.index + 1}: pilih <strong className="font-medium">Sesuai pertanyaan</strong> agar periodenya dipakai apa adanya.</li>)}</ul>
      </> : <p>{galat}</p>}
      {(bisaGanti.length > 0 || adaDiganti) && <label className="flex items-start gap-2 text-xs"><input type="checkbox" className="mt-0.5 accent-primary" disabled={disabled} checked={adaDiganti} onChange={(e) => gantiPeriode(e.target.checked)} />Pakai periode yang saya pilih di sini, gantikan periode yang tertulis di pertanyaan.</label>}
    </div>}

    <details className="group border-t border-hairline pt-5">
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded text-sm text-body hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 [&::-webkit-details-marker]:hidden">
        <span aria-hidden="true" className="text-muted transition-transform group-open:rotate-90">›</span>Lanjutan
        <span className="text-muted">· hasil {grains.find(([v]) => v === (draft.settings.grain || 'question'))?.[1].toLowerCase()}</span>
      </summary>
      <div className="mt-4 space-y-2">
        <p className="text-xs text-muted">Kelompokkan hasil menurut waktu. Pilihan ini hanya berlaku untuk eksekusi sekarang.</p>
        <div role="group" aria-label="Pengelompokan hasil" className="inline-flex flex-wrap gap-1 rounded-lg bg-surface-soft p-1">{grains.map(([value, teks]) => {
          const dipilih = (draft.settings.grain || 'question') === value;
          return <button key={value} type="button" aria-pressed={dipilih} disabled={disabled} onClick={() => onChange({ ...draft, settings: { ...draft.settings, grain: value } })}
            className={`rounded-md px-3 py-1.5 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 ${dipilih ? 'bg-surface text-ink shadow-kartu' : 'text-muted hover:text-ink'}`}>{teks}</button>;
        })}</div>
      </div>
    </details>
  </div>;
}
