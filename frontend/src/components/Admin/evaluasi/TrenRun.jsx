import { useEffect, useRef } from 'react';

const LEBAR = 640;
const TINGGI = 190;
const KIRI = 36;
const ATAS = 20;
const BAWAH = 24;

// Grafik batang akurasi per run, kiri lama ke kanan baru. Batang tembaga = run yang boleh dibaca
// sebagai akurasi; batang abu-abu bergaris = tercemar atau belum dinilai (tinggi tetap digambar
// supaya terlihat, tetapi diredam). SVG murni: tanpa pustaka grafik untuk satu deret batang.
export default function TrenRun({ data }) {
  // Di layar sempit SVG dibiarkan selebar 520 px dan digulir mendatar, bukan dikecilkan sampai
  // labelnya tak terbaca. Posisi awal di ujung kanan: run terbaru yang paling penting.
  const gulir = useRef(null);
  useEffect(() => {
    if (gulir.current) gulir.current.scrollLeft = gulir.current.scrollWidth;
  }, [data.length]);
  if (!data.length) {
    return <p className="py-8 text-center text-sm text-muted">Belum ada run untuk digambar.</p>;
  }
  const area = TINGGI - ATAS - BAWAH;
  const y = (persen) => ATAS + area * (1 - persen / 100);
  const slot = (LEBAR - KIRI) / data.length;
  const lebarBatang = Math.min(30, slot * 0.58);

  return (
    <figure className="min-w-0">
      <div ref={gulir} className="overflow-x-auto">
      <svg
        viewBox={`0 0 ${LEBAR} ${TINGGI}`} role="img" className="h-auto w-full min-w-[520px]"
        aria-label={`Akurasi ${data.length} run terakhir`}
      >
        <defs>
          <pattern id="garis-redam" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="5" height="5" fill="var(--color-chart-faded-fill)" />
            <line x1="0" y1="0" x2="0" y2="5" stroke="var(--color-chart-faded-line)" strokeWidth="2" />
          </pattern>
        </defs>
        {[0, 50, 100].map((nilai) => (
          <g key={nilai}>
            <line x1={KIRI} x2={LEBAR} y1={y(nilai)} y2={y(nilai)} className="stroke-hairline" strokeWidth="1" strokeDasharray={nilai === 0 ? undefined : '3 4'} />
            <text x={KIRI - 8} y={y(nilai) + 3} textAnchor="end" className="fill-muted font-mono text-[10px]">{nilai}%</text>
          </g>
        ))}
        {data.map((b, i) => {
          const x = KIRI + slot * i + (slot - lebarBatang) / 2;
          const tinggi = Math.max(1, area * (b.persen / 100));
          const pusat = x + lebarBatang / 2;
          return (
            <g key={b.id}>
              <title>{`Run #${b.id}: ${b.teksLulus} lulus (${b.persen}%), ${b.kesehatan.label}${b.lengkap ? '' : ', run sebagian'}`}</title>
              {!b.lengkap ? (
                <>
                  <line x1={pusat} x2={pusat} y1={y(b.persen)} y2={y(0)} stroke="var(--color-chart-faded-line)" strokeWidth="1" strokeDasharray="2 3" />
                  <circle cx={pusat} cy={y(b.persen)} r="3.5" fill="var(--color-canvas)" stroke="var(--color-chart-faded-point)" strokeWidth="1.5" />
                </>
              ) : (
              <rect
                x={x} y={y(b.persen)} width={lebarBatang} height={tinggi} rx="1.5"
                className={b.dipercaya ? 'fill-primary' : ''} fill={b.dipercaya ? undefined : 'url(#garis-redam)'}
                stroke={b.dipercaya ? undefined : 'var(--color-chart-faded-line)'} strokeWidth={b.dipercaya ? undefined : 1}
              />
              )}
              {b.dipercaya && (
                <text x={x + lebarBatang / 2} y={y(b.persen) - 5} textAnchor="middle" className="fill-ink font-mono text-[10px]">{b.persen}</text>
              )}
              <text x={x + lebarBatang / 2} y={TINGGI - 8} textAnchor="middle" className="fill-muted font-mono text-[9px]">#{b.id}</text>
            </g>
          );
        })}
      </svg>
      </div>
      <p className="mt-1 text-xs text-muted sm:hidden">Geser mendatar untuk melihat run yang lebih lama.</p>
      <table className="sr-only">
        <caption>Akurasi per run</caption>
        <thead><tr><th scope="col">Run</th><th scope="col">Lulus</th><th scope="col">Persen</th><th scope="col">Kesehatan</th></tr></thead>
        <tbody>
          {data.map((b) => (
            <tr key={b.id}><td>#{b.id}</td><td>{b.teksLulus}</td><td>{b.persen}%</td><td>{b.kesehatan.label}{b.lengkap ? '' : ' (sebagian)'}</td></tr>
          ))}
        </tbody>
      </table>
      <figcaption className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="inline-block size-2.5 rounded-sm bg-primary" />Run sah: akurasi dapat dibaca</span>
        <span className="inline-flex items-center gap-1.5">
          <svg aria-hidden="true" width="10" height="10"><rect width="10" height="10" rx="1.5" fill="url(#garis-redam)" stroke="var(--color-chart-faded-line)" /></svg>
          Tercemar atau belum dinilai
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg aria-hidden="true" width="10" height="10"><circle cx="5" cy="5" r="3.5" fill="var(--color-canvas)" stroke="var(--color-chart-faded-point)" strokeWidth="1.5" /></svg>
          Run sebagian (batas kasus)
        </span>
      </figcaption>
    </figure>
  );
}
