import { dashboardSparkPoints } from '../../../utils/adminDashboard';

const WARNA_NADA = { baik: 'text-success', buruk: 'text-error', netral: 'text-muted' };
const PANAH = { naik: '▲', turun: '▼', tetap: '■' };

// Satu panel, beberapa angka pendukung dipisah garis tipis (bukan kartu kembar).
// Tiap angka: nilai, perubahan terhadap periode pembanding, catatan, dan grafik mini perjalanan periode ini.
export default function StripMetrik({ metrik, pembanding }) {
  return (
    <section aria-label="Angka pendukung" className={`grid min-w-0 rounded-xl border border-hairline bg-surface sm:grid-cols-2 ${metrik.length > 2 ? 'xl:grid-cols-3' : ''}`}>
      {metrik.map((item, indeks) => {
        const titik = dashboardSparkPoints(item.seri || [], 120, 32);
        return (
          <div key={item.label}
            className={`flex min-w-0 flex-col px-6 py-5 ${indeks ? 'border-t border-hairline sm:border-t-0 sm:border-l' : ''} ${indeks === 2 ? 'sm:col-span-2 sm:border-l-0 sm:border-t xl:col-span-1 xl:border-l xl:border-t-0' : ''}`}>
            <h3 className="text-sm font-medium text-body">{item.label}</h3>
            <div className="mt-3 flex items-end justify-between gap-4">
              <p title={item.judul} className="font-serif text-[2.5rem] leading-none tracking-tight text-ink lining-nums tabular-nums">{item.nilai}</p>
              {titik && (
                <svg viewBox="0 0 120 32" preserveAspectRatio="none" className="mb-1 h-8 w-28 shrink-0 overflow-visible" role="img" aria-label={`Perjalanan ${item.label.toLowerCase()} dalam periode ini`}>
                  <polyline points={titik} fill="none" stroke="var(--color-chart-stone)" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
                </svg>
              )}
            </div>
            <p className="mt-2 min-h-5 text-xs">
              {item.perubahan ? (
                <>
                  <span className={`font-medium tabular-nums ${WARNA_NADA[item.perubahan.nada]}`}>
                    <span aria-hidden="true">{PANAH[item.perubahan.arah]} </span>{item.perubahan.teks}
                  </span>
                  <span className="text-muted"> {pembanding}</span>
                </>
              ) : <span className="text-muted">{item.tanpaBanding || 'Tanpa pembanding untuk periode ini'}</span>}
            </p>
            {item.catatan && <p className="mt-auto pt-3 text-xs leading-relaxed text-muted text-pretty">{item.catatan}</p>}
          </div>
        );
      })}
    </section>
  );
}
