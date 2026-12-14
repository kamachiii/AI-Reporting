import { dashboardSparkPoints } from '../../../utils/adminDashboard';

const WARNA_NADA = { baik: 'text-success', buruk: 'text-error', netral: 'text-muted' };
const PANAH = { naik: '▲', turun: '▼', tetap: '■' };

// Satu panel, beberapa angka pendukung dipisah garis tipis (bukan kartu kembar).
// Garis dibuat dari celah antar sel (gap-px di atas latar garis), jadi tetap rapi berapa pun kolomnya
// dan kartu ketiga yang melebar tidak kehilangan pemisahnya.
// Jumlah kolom mengikuti lebar panel (container query), bukan lebar layar: sidebar admin memakan ruang.
// Tiap angka: nilai, perubahan terhadap periode pembanding, catatan, dan grafik mini perjalanan periode ini.
// Alasan "belum bisa dibandingkan" ditulis sekali di bawah panel, bukan diulang di tiap kartu.
export default function StripMetrik({ metrik, pembanding }) {
  const alasan = [...new Set(metrik.map((item) => (item.perubahan ? null : item.tanpaBanding)).filter(Boolean))];
  const tigaKolom = metrik.length > 2;
  return (
    <section aria-label="Angka pendukung" className="@container min-w-0 overflow-hidden rounded-xl border border-hairline bg-hairline">
      <div className={`grid min-w-0 gap-px @xl:grid-cols-2 ${tigaKolom ? '@5xl:grid-cols-3' : ''}`}>
        {metrik.map((item, indeks) => {
          const titik = dashboardSparkPoints(item.seri || [], 120, 32);
          const tanpaPembanding = !item.perubahan;
          return (
            <div key={item.label}
              className={`flex min-w-0 flex-col bg-surface px-6 py-5 ${tigaKolom && indeks === 2 ? '@xl:col-span-2 @5xl:col-span-1' : ''}`}>
              <h3 className="text-sm font-medium text-body">{item.label}</h3>
              <div className="mt-3 flex flex-wrap items-end gap-x-5 gap-y-2">
                <p title={item.judul} className="font-serif text-[2.5rem] leading-none tracking-tight text-ink lining-nums tabular-nums">{item.nilai}</p>
                {titik && (
                  <svg viewBox="0 0 120 32" preserveAspectRatio="none" className="mb-1 h-8 w-28 shrink-0 overflow-visible" role="img" aria-label={`Perjalanan ${item.label.toLowerCase()} dalam periode ini`}>
                    <polyline points={titik} fill="none" stroke="var(--color-chart-stone)" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
                  </svg>
                )}
              </div>
              <p className="mt-2 min-h-5 text-xs">
                {!tanpaPembanding ? (
                  <>
                    <span className={`font-medium tabular-nums ${WARNA_NADA[item.perubahan.nada]}`}>
                      <span aria-hidden="true">{PANAH[item.perubahan.arah]} </span>{item.perubahan.teks}
                    </span>
                    <span className="text-muted"> {pembanding}</span>
                  </>
                ) : <span className="text-muted">{item.tanpaBanding ? 'Belum bisa dibandingkan' : 'Tanpa pembanding untuk periode ini'}</span>}
              </p>
              {item.catatan && <p className="mt-3 max-w-[52ch] text-xs leading-relaxed text-muted text-pretty">{item.catatan}</p>}
            </div>
          );
        })}
      </div>
      {alasan.length > 0 && (
        <div className="border-t border-hairline bg-surface-soft px-6 py-3 text-xs leading-relaxed text-muted">
          {alasan.map((teks) => <p key={teks}>{teks}.</p>)}
        </div>
      )}
    </section>
  );
}
