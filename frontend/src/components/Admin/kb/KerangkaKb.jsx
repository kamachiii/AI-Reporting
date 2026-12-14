import { Batang, Kerangka } from '../../common/kerangka';
import './tenantKb.css';

// Skeleton editor KB cabang. Memakai kelas kb-* yang sama dengan TenantKbEditor supaya jarak dan tinggi cocok,
// dan dipakai di dua tempat (memuat daftar cabang, lalu memuat isi KB) agar bentuknya tidak berganti.
export default function KerangkaKb({ label = 'Memuat pengetahuan…' }) {
  return (
    <Kerangka label={label}>
      <section className="kb-workspace" aria-hidden="true">
        <header className="kb-workspace-head">
          <div className="min-w-0 space-y-2.5"><Batang className="h-2.5 w-28" /><Batang className="h-7 w-56" /><Batang className="h-3 w-72 max-w-full" /></div>
          <Batang className="h-3 w-20" />
        </header>
        <div className="kb-categories">
          {Array.from({ length: 6 }).map((_, i) => <div key={i} className="kb-category"><Batang className="h-3 w-14" /></div>)}
        </div>
        <div className="kb-panel">
          <div className="kb-panel-title">
            <div className="space-y-2"><Batang className="h-4 w-32" /><Batang className="h-3 w-80 max-w-full" /></div>
            <div className="h-8 w-24 shrink-0 rounded-md bg-surface-card" />
          </div>
          <div className="kb-tools"><div className="h-10 flex-1 rounded-md bg-surface-card" /></div>
          <div className="kb-list">
            <div className="kb-list-caption"><Batang className="h-2.5 w-20" /><Batang className="h-2.5 w-14" /></div>
            <div>
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="kb-entry"><div className="kb-entry-main">
                  <Batang className="mt-1 h-2.5 w-5" />
                  <div className="kb-entry-text space-y-2"><Batang className={`h-4 ${i % 2 ? 'w-1/2' : 'w-2/3'}`} /><Batang className="h-3 w-5/6" /></div>
                </div></div>
              ))}
            </div>
          </div>
          <div className="pb-5" />
        </div>
      </section>
    </Kerangka>
  );
}
