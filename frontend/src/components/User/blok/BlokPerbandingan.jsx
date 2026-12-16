import { useMemo, useState } from 'react';
import GrafikBlok from './GrafikMalas';
import UnduhBlok from './UnduhBlok';
import PilihUkuran from './PilihUkuran';
import {
  dataPerbandingan, nilaiBerjenis, persenTeks, selisihTeks, ukuranAwal, ukuranPerbandingan,
} from '../../../utils/formatBlok';

function warnaArah(nilai) {
  return nilai > 0 ? 'text-success' : nilai < 0 ? 'text-error' : 'text-muted';
}

/** Perbandingan dua sisi: total di atas, lalu grafik dua seri dan tabel selisih untuk satu metrik. */
export default function BlokPerbandingan({ blok, konteks }) {
  const ukuran = useMemo(() => ukuranPerbandingan(blok), [blok]);
  const [dipilih, setDipilih] = useState(() => ukuranAwal(ukuran));
  const info = ukuran.find((u) => u.nama === dipilih) || ukuran[0];
  const [la, lb] = blok.sides || [];
  const baris = useMemo(() => dataPerbandingan(blok, dipilih), [blok, dipilih]);
  const adaKunci = (blok.keys || []).length > 0;

  return (
    <section aria-labelledby={`blok-${blok.id}`} className="@container rounded-xl border border-hairline bg-surface p-4 sm:p-5">
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 id={`blok-${blok.id}`} className="font-serif text-lg leading-snug text-ink">{blok.title}</h3>
          {blok.ringkasan && <p className="mt-1 text-sm text-muted text-pretty">{blok.ringkasan}</p>}
        </div>
        <UnduhBlok blok={blok} konteks={konteks} />
      </header>

      {blok.totals?.length > 0 && (
        <dl className="mt-4 grid gap-3 @xl:grid-cols-2">
          {blok.totals.map((t) => (
            <div key={t.measure} className="rounded-lg bg-canvas px-3 py-2.5">
              <dt className="text-xs text-muted">{t.label}</dt>
              <dd className="mt-1 grid grid-cols-[auto_1fr_auto] items-baseline gap-x-3 gap-y-0.5 font-mono tabular-nums">
                <span className="text-xs text-muted">{la}</span>
                <span className="text-right text-base text-ink">{nilaiBerjenis(t.left, t.kind, true)}</span>
                <span />
                <span className="text-xs text-muted">{lb}</span>
                <span className="text-right text-base text-ink">{nilaiBerjenis(t.right, t.kind, true)}</span>
                <span className={`text-sm ${warnaArah(t.selisih)}`}>{persenTeks(t.persen)}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}

      {adaKunci && (
      <div className="mt-4 grid gap-4 @4xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0">
          {ukuran.length > 1 && <PilihUkuran ukuran={ukuran} dipilih={dipilih} onPilih={setDipilih} />}
            <GrafikBlok
            data={baris}
            seri={[{ key: 'kiri', label: String(la) }, { key: 'kanan', label: String(lb) }]}
            kind={info?.kind} ringkasLabel={`Grafik ${info?.label} ${la} dibanding ${lb}`}
          />
        </div>
        <div className="min-w-0 overflow-auto rounded-lg border border-hairline" style={{ maxHeight: '18rem' }}>
          <table className="w-full border-collapse text-xs">
            <thead className="sticky top-0 bg-surface-soft text-right text-muted">
              <tr>
                {adaKunci && <th scope="col" className="px-3 py-2 text-left font-medium">{blok.column_metadata?.[blok.keys[0]]?.label || blok.keys[0]}</th>}
                <th scope="col" className="px-3 py-2 font-medium">{la}</th>
                <th scope="col" className="px-3 py-2 font-medium">{lb}</th>
                <th scope="col" className="px-3 py-2 font-medium">Selisih</th>
                <th scope="col" className="px-3 py-2 font-medium">%</th>
              </tr>
            </thead>
            <tbody>
              {baris.map((r, i) => (
                <tr key={i} className="border-t border-hairline-soft">
                  {adaKunci && <td className="px-3 py-1.5 text-left">{r.k}</td>}
                  <td className="whitespace-nowrap px-3 py-1.5 text-right font-mono text-xs tabular-nums">{nilaiBerjenis(r.kiri, info?.kind, info?.kind === 'money')}</td>
                  <td className="whitespace-nowrap px-3 py-1.5 text-right font-mono text-xs tabular-nums">{nilaiBerjenis(r.kanan, info?.kind, info?.kind === 'money')}</td>
                  <td className={`whitespace-nowrap px-3 py-1.5 text-right font-mono text-xs tabular-nums ${warnaArah(r.selisih)}`}>{selisihTeks(r.selisih, info?.kind, info?.kind === 'money')}</td>
                  <td className={`whitespace-nowrap px-3 py-1.5 text-right font-mono text-xs tabular-nums ${warnaArah(r.selisih)}`}>{persenTeks(r.persen)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      )}
    </section>
  );
}
