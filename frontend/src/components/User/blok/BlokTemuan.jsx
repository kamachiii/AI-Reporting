import { CalendarX, CircleSlash, TrendingDown, TrendingUp } from 'lucide-react';

const IKON = { lonjakan: TrendingUp, penurunan: TrendingDown, nol: CircleSlash, celah: CalendarX };

/** Daftar temuan anomali: kalimat dari detektor, dengan bukti baris pada tabel yang disorot. */
export function DaftarTemuan({ items }) {
  return (
    <ul className="space-y-2">
      {items.map((t, i) => {
        const Ikon = IKON[t.jenis] || TrendingUp;
        return (
          <li key={i} className="flex items-start gap-2.5 text-sm text-body">
            <Ikon size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-primary" />
            <span className="text-pretty">{t.text}</span>
          </li>
        );
      })}
    </ul>
  );
}

/** Blok temuan: berasal dari penghitungan aplikasi atas baris hasil, bukan tulisan model. */
export default function BlokTemuan({ blok }) {
  return (
    <section aria-labelledby={`blok-${blok.id}`} className="rounded-xl border border-hairline border-l-4 border-l-primary bg-surface p-4 sm:p-5">
      <h3 id={`blok-${blok.id}`} className="font-serif text-base leading-snug text-ink">{blok.title}</h3>
      <div className="mt-2.5"><DaftarTemuan items={blok.items} /></div>
      <p className="mt-3 text-xs text-muted">Dihitung dari baris hasil di atas. Menunjukkan penyimpangan, belum menjelaskan sebabnya.</p>
    </section>
  );
}
