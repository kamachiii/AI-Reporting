import { ArrowLeft } from 'lucide-react';
import KepalaCabangKuota from './KepalaCabangKuota';
import RingkasanCabangKuota from './RingkasanCabangKuota';
import FormKuota from './FormKuota';
import FormLangganan from './FormLangganan';
import { zonaPerangkat } from '../../../utils/aiQuotaTampil';

const SECTIONS = [
  { id: 'overview', label: 'Ringkasan' },
  { id: 'quota', label: 'Kuota & reset' },
  { id: 'subscription', label: 'Langganan AI' },
];

// Detail satu cabang: tombol kembali, kepala, tab seksi, dan isi seksi (ringkasan / kuota / langganan).
// Props: tenant, section, draft, formError, message, saving, resetting,
// onKembali, onPilihSeksi(id), setField, onSimpan, onMulaiReset.
export default function DetailCabangKuota({
  tenant, section, draft, formError, message, saving, resetting,
  onKembali, onPilihSeksi, setField, onSimpan, onMulaiReset,
}) {
  const localTimezone = zonaPerangkat();
  const tabPanelId = `ai-quota-panel-${section}`;
  const tabId = `ai-quota-tab-${section}`;
  return (
    <div className="min-w-0 space-y-5">
      <button type="button" onClick={onKembali} className="inline-flex min-h-10 items-center gap-2 rounded-md px-1 text-sm font-medium text-primary hover:underline focus-visible:ring-2 focus-visible:ring-primary/40">
        <ArrowLeft size={15} aria-hidden="true" />Semua cabang
      </button>
      <KepalaCabangKuota tenant={tenant} localTimezone={localTimezone} />

      <div role="tablist" aria-label="Informasi dan pengaturan cabang" className="flex gap-1 overflow-x-auto border-b border-hairline">
        {SECTIONS.map((item, index) => {
          const selected = item.id === section;
          const moveFocus = nextIndex => {
            const next = SECTIONS[(nextIndex + SECTIONS.length) % SECTIONS.length];
            onPilihSeksi(next.id);
            document.getElementById(`ai-quota-tab-${next.id}`)?.focus();
          };
          return <button key={item.id} id={`ai-quota-tab-${item.id}`} type="button" role="tab" tabIndex={selected ? 0 : -1} aria-selected={selected} aria-controls={`ai-quota-panel-${item.id}`} onClick={() => onPilihSeksi(item.id)} onKeyDown={event => {
            if (event.key === 'ArrowRight') { event.preventDefault(); moveFocus(index + 1); }
            else if (event.key === 'ArrowLeft') { event.preventDefault(); moveFocus(index - 1); }
            else if (event.key === 'Home') { event.preventDefault(); moveFocus(0); }
            else if (event.key === 'End') { event.preventDefault(); moveFocus(SECTIONS.length - 1); }
          }} className={`min-h-11 shrink-0 border-b-2 px-3 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 sm:px-4 ${selected ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}>
            {item.label}
          </button>;
        })}
      </div>

      <section id={tabPanelId} role="tabpanel" aria-labelledby={tabId} tabIndex={0} className="min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40">
        {section === 'overview' && <RingkasanCabangKuota tenant={tenant} message={message} saving={saving} resetting={resetting} onMulaiReset={onMulaiReset} />}
        {section === 'quota' && <FormKuota draft={draft} setField={setField} formError={formError} message={message} saving={saving} resetting={resetting} onSimpan={onSimpan} />}
        {section === 'subscription' && <FormLangganan draft={draft} setField={setField} formError={formError} message={message} saving={saving} resetting={resetting} onSimpan={onSimpan} localTimezone={localTimezone} />}
      </section>
    </div>
  );
}
