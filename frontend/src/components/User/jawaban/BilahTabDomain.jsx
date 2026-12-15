import { Layers, Car, Wrench, Package, Calendar, Table2 } from 'lucide-react';
import { labelJumlahTab } from '../../../utils/kartuJawaban';

// Bilah tab multi-domain: satu tombol per tab berisi data, dengan ikon dan lencana jumlah baris.
// Hanya dirender induk bila >= 2 tab berisi data.
// Props: validTabs (tab berisi data); activeDomainTab (indeks terpilih, indeks di luar jangkauan dianggap 0);
// onPilih(indeks) memilih tab.
export default function BilahTabDomain({ validTabs, activeDomainTab, onPilih }) {
  return (
    <div className="pt-1">
      <div className="flex items-center gap-1.5 p-1 bg-surface-card rounded-md border border-hairline overflow-x-auto">
        {validTabs.map((tab, idx) => {
          const isActive = (activeDomainTab >= validTabs.length ? 0 : activeDomainTab) === idx;
          return (
            <button
              key={tab.id || idx}
              type="button"
              onClick={() => {
                onPilih(idx);
              }}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-md text-xs font-medium transition-all cursor-pointer whitespace-nowrap ${
                isActive
                  ? 'bg-canvas shadow-kartu text-primary font-medium border border-hairline'
                  : 'text-muted hover:text-ink hover:bg-surface-soft/60'
              }`}
            >
              {tab.icon === 'Car' ? <Car size={13} /> :
               tab.icon === 'Wrench' ? <Wrench size={13} /> :
               tab.icon === 'Package' ? <Package size={13} /> :
               tab.icon === 'Calendar' ? <Calendar size={13} /> :
               tab.icon === 'Table2' ? <Table2 size={13} /> :
               <Layers size={13} />}
              <span>{tab.title}</span>
              <span className={`px-1.5 py-0.2 rounded-full text-[10px] ${
                isActive ? 'bg-primary/10 text-primary' : 'bg-surface-card text-muted'
              }`}>
                {labelJumlahTab(tab)}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
