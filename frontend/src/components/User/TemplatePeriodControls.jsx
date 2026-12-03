import { useId } from 'react';
import { CalendarDays, ChevronDown } from 'lucide-react';
import { templateControl, templatePeriodLabel } from '../../utils/templateOptions';

const presets = [['question','Sesuai pertanyaan'],['today','Hari ini'],['month','Bulan ini'],['3_months','3 bulan'],['6_months','6 bulan'],['12_months','12 bulan'],['relative','Rentang berkala'],['custom','Tanggal tetap']];
const grains = [['question','Sesuai pertanyaan'],['day','Harian'],['month','Bulanan'],['year','Tahunan']];
const periodHelp = {
  inherit:'Mengikuti periode bersama di atas.',
  question:'Tanggal mengikuti isi pertanyaan; tidak menambah filter otomatis.',
  today:'Tanggal hari ini, berdasarkan WIB.',
  month:'Tanggal 1 bulan ini sampai hari ini.',
  '3_months':'Bulan ini dan dua bulan sebelumnya, sampai hari ini.',
  '6_months':'Bulan ini dan lima bulan sebelumnya, sampai hari ini.',
  '12_months':'Bulan ini dan sebelas bulan sebelumnya, sampai hari ini.',
  custom:'Tanggal disimpan persis dan tidak bergeser saat dijalankan ulang. Untuk periode terbaru, pilih Rentang berkala.',
  relative:'Rentang dihitung ulang saat template dijalankan, berdasarkan WIB.',
};

export default function TemplatePeriodControls({ label, period, grain, onPeriod, onGrain, inherit=false, disabled=false }) {
  const id = useId();
  const kind = period?.kind || (inherit ? 'inherit' : 'question');
  const grainValue = grain || (inherit ? 'inherit' : 'question');
  const choices = inherit ? [['inherit','Ikuti bersama'],...presets] : presets;
  const grainChoices = inherit ? [['inherit','Ikuti bersama'],...grains] : grains;
  const options = <div className="space-y-5">
    <fieldset>
      <legend className="mb-2.5 text-xs font-medium text-body">Periode</legend>
      <div className="flex flex-wrap gap-2">{choices.map(([value,text]) => <label key={value} className="relative cursor-pointer">
        <input type="radio" name={`${id}-period`} aria-label={`Periode ${label}: ${text}`} className="peer sr-only" value={value} checked={kind===value} disabled={disabled} onChange={() => onPeriod(value==='inherit' ? null : value==='relative' ? {kind:value,amount:2,unit:'month',complete:false} : {kind:value})} />
        <span className="block rounded-lg border border-hairline bg-surface px-3 py-2 text-xs text-muted transition-colors hover:border-primary/40 peer-checked:border-primary/50 peer-checked:bg-primary/8 peer-checked:text-primary-active peer-checked:font-medium peer-focus-visible:ring-2 peer-focus-visible:ring-primary/40 peer-disabled:opacity-40 peer-disabled:cursor-not-allowed">{text}</span>
      </label>)}</div>
      <p className="mt-2.5 text-[11px] text-muted leading-relaxed" aria-live="polite">{periodHelp[kind]}</p>
    </fieldset>
    {kind==='relative' && <div className="rounded-lg border border-primary/20 bg-primary/5 p-4 space-y-3">
      <div className="flex items-end gap-3"><label className="min-w-0 w-24 text-xs text-body">Jumlah<input aria-label={`Jumlah periode ${label}`} type="number" min={1} max={3660} step={1} value={period.amount ?? 2} disabled={disabled} className={`${templateControl} mt-1.5 w-full font-mono tabular-nums`} onChange={e=>onPeriod({...period,amount:e.target.value==='' ? '' : Number(e.target.value)})} /></label><label className="min-w-0 flex-1 text-xs text-body">Satuan<select aria-label={`Satuan periode ${label}`} value={period.unit || 'month'} disabled={disabled} className={`${templateControl} mt-1.5 w-full`} onChange={e=>onPeriod({...period,unit:e.target.value,complete:['month','year'].includes(e.target.value) ? !!period.complete : false})}><option value="day">Hari terakhir</option><option value="week">Minggu terakhir</option><option value="month">Bulan terakhir</option><option value="year">Tahun kalender</option></select></label></div>
      {['month','year'].includes(period.unit || 'month') && <label className="flex items-start gap-2 text-xs text-body"><input type="checkbox" aria-label={`Hanya periode lengkap ${label}`} checked={!!period.complete} disabled={disabled} className="mt-0.5 accent-primary focus-visible:ring-2 focus-visible:ring-primary/40" onChange={e=>onPeriod({...period,complete:e.target.checked})} />Hanya {period.unit==='year' ? 'tahun' : 'bulan'} yang sudah lengkap</label>}
      <p className="text-[11px] leading-relaxed text-muted">{period.unit==='day' ? `${period.amount || 2} hari, termasuk hari ini.` : period.unit==='week' ? `${period.amount || 2} minggu × 7 hari, sampai hari ini.` : period.complete ? `${period.amount || 2} ${period.unit==='year' ? 'tahun kalender' : 'bulan'} penuh sebelum periode berjalan.` : `${period.amount || 2} ${period.unit==='year' ? 'tahun kalender' : 'bulan'}, termasuk periode berjalan sampai hari ini.`} Tanggal konkretnya tampil di pratinjau.</p>
    </div>}
    {kind==='custom' && <div className="grid gap-3" style={{gridTemplateColumns:'repeat(auto-fit, minmax(min(100%, 12rem), 1fr))'}}>{[['start','Tanggal mulai'],['end','Tanggal akhir (termasuk)']].map(([key,text]) => <label key={key} className="min-w-0 text-xs text-body">{text}<input aria-label={`${text} ${label}`} type="date" disabled={disabled} className={`${templateControl} block w-full mt-1.5 font-mono tabular-nums`} value={period[key] || ''} onChange={(e) => onPeriod({...period,[key]:e.target.value})} /></label>)}</div>}
    <fieldset className="border-t border-hairline-soft pt-4">
      <legend className="text-xs font-medium text-body">Pengelompokan hasil</legend>
      <div className="mt-2 flex flex-wrap gap-1 rounded-lg bg-surface-soft p-1 w-fit">{grainChoices.map(([value,text]) => <label key={value} className="relative cursor-pointer">
        <input type="radio" name={`${id}-grain`} aria-label={`Rincian ${label}: ${text}`} className="peer sr-only" value={value} checked={grainValue===value} disabled={disabled} onChange={() => onGrain(value==='inherit' ? null : value)} />
        <span className="block rounded-md px-3 py-2 text-[11px] text-muted transition-colors hover:text-ink peer-checked:bg-surface peer-checked:text-ink peer-checked:shadow-kartu peer-focus-visible:ring-2 peer-focus-visible:ring-primary/40 peer-disabled:opacity-40">{text}</span>
      </label>)}</div>
      <p className="mt-2 text-[11px] leading-relaxed text-muted">Harian mengelompokkan berdasarkan tanggal, bulanan berdasarkan bulan, tahunan berdasarkan tahun. Rentang data, metrik, dan dimensi lain seperti model tetap dipertahankan.</p>
    </fieldset>
  </div>;
  if (inherit) return <details className="group border-t border-hairline-soft pt-3">
    <summary className="flex cursor-pointer items-center justify-between gap-3 rounded-md py-1 text-xs text-muted list-none focus-visible:ring-2 focus-visible:ring-primary/40 [&::-webkit-details-marker]:hidden">
      <span className="flex min-w-0 items-center gap-2"><CalendarDays size={14} className="shrink-0" aria-hidden="true" /><span>Periode khusus<span className="ml-2 text-[11px] text-muted-soft">{kind==='custom' && period.start && period.end ? `${period.start} – ${period.end}` : kind==='relative' ? templatePeriodLabel(period) : choices.find(([v]) => v===kind)?.[1]} · {grainChoices.find(([v]) => v===grainValue)?.[1]}</span></span></span>
      <ChevronDown size={14} className="shrink-0 transition-transform group-open:rotate-180 motion-reduce:transition-none" aria-hidden="true" />
    </summary><div className="pt-4">{options}</div>
  </details>;
  return <section aria-label="Periode dan rincian bersama" className="rounded-xl border border-hairline bg-surface p-5">
    <div className="mb-4 flex items-start gap-3"><CalendarDays size={18} className="mt-0.5 text-primary shrink-0" aria-hidden="true" /><div><h4 className="text-sm font-medium">Cakupan laporan</h4><p className="mt-1 text-xs text-muted">Berlaku untuk semua pertanyaan. Setiap pertanyaan bisa memiliki pengecualian.</p></div></div>{options}
  </section>;
}
