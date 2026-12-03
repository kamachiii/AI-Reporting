import { useMemo, useState } from 'react';
import GrafikBlok from './GrafikBlok';
import UnduhBlok from './UnduhBlok';
import PilihUkuran from './PilihUkuran';
import {
  dataGrafikHasil, kolomKonstan, kunciBlok, labelKunci, layakGrafik, nilaiBerjenis, ukuranAwal, ukuranBlok,
} from '../../../utils/formatBlok';

/** Satu hasil: judul, ringkasan, lalu grafik dan tabel berdampingan bila lebar mencukupi. */
export default function BlokHasil({ blok, konteks, disorot }) {
  const ukuran = useMemo(() => ukuranBlok(blok), [blok]);
  const kunci = useMemo(() => kunciBlok(blok), [blok]);
  const [dipilih, setDipilih] = useState(() => ukuranAwal(ukuran));
  const meta = blok.column_metadata || {};
  const grafik = layakGrafik(blok, ukuran, kunci);
  const info = ukuran.find((u) => u.nama === dipilih) || ukuran[0];
  const data = useMemo(() => (grafik ? dataGrafikHasil(blok, dipilih, kunci) : []), [grafik, blok, dipilih, kunci]);
  const satuBaris = blok.rows.length === 1 && ukuran.length > 0;
  const konstan = useMemo(() => kolomKonstan(blok), [blok]);
  const tampil = blok.columns.map((nama, indeks) => ({ nama, indeks })).filter((k) => !konstan.has(k.nama));

  return (
    <section aria-labelledby={`blok-${blok.id}`} className="@container rounded-xl border border-hairline bg-surface p-4 sm:p-5">
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 id={`blok-${blok.id}`} className="font-serif text-lg leading-snug text-ink">{blok.title}</h3>
          {blok.ringkasan && <p className="mt-1 text-sm text-muted text-pretty">{blok.ringkasan}</p>}
        </div>
        <UnduhBlok blok={blok} konteks={konteks} />
      </header>

      {satuBaris ? (
        <dl className="mt-4 grid grid-cols-2 gap-3 @xl:grid-cols-3">
          {ukuran.map((u) => (
            <div key={u.nama} className="rounded-lg bg-canvas px-3 py-2.5">
              <dt className="text-xs text-muted">{u.label || u.nama}</dt>
              <dd className="mt-0.5 font-mono text-lg tabular-nums text-ink">{nilaiBerjenis(blok.rows[0][u.indeks], u.kind, true)}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <div className={`mt-4 grid gap-4 ${grafik ? '@2xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]' : ''}`}>
          {grafik && (
            <div className="min-w-0">
              {ukuran.length > 1 && <PilihUkuran ukuran={ukuran} dipilih={dipilih} onPilih={setDipilih} />}
              <GrafikBlok
                data={data} seri={[{ key: 'v', label: info?.label || dipilih }]} kind={info?.kind}
                ringkasLabel={`Grafik ${info?.label || dipilih} per ${kunci?.nama}`}
              />
            </div>
          )}
          <div className="min-w-0 overflow-auto rounded-lg border border-hairline" style={{ maxHeight: '18rem' }}>
            <table className="w-full border-collapse text-xs">
              <thead className="sticky top-0 bg-surface-soft text-left text-muted">
                <tr>
                  {tampil.map(({ nama }) => (
                    <th key={nama} scope="col" className={`px-3 py-2 font-medium ${ukuran.some((u) => u.nama === nama) ? 'text-right' : ''}`}>
                      {meta[nama]?.label || nama}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {blok.rows.map((baris, i) => (
                  <tr key={i} className={`border-t border-hairline-soft ${disorot?.has(i) ? 'bg-primary/10' : ''}`}
                    aria-label={disorot?.has(i) ? 'Baris yang menyimpang' : undefined}>
                    {tampil.map(({ indeks }) => {
                      const nilai = baris[indeks];
                      const u = ukuran.find((x) => x.indeks === indeks);
                      return (
                        <td
                          key={indeks} className={`whitespace-nowrap px-3 py-1.5 ${u ? 'text-right font-mono text-xs tabular-nums' : ''}`}
                          title={u ? nilaiBerjenis(nilai, u.kind) : undefined}
                        >
                          {u ? nilaiBerjenis(nilai, u.kind, u.kind === 'money') : labelKunci(nilai, blok.columns[indeks])}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {blok.truncated && (
        <p className="mt-2 text-xs text-muted">Hasil dibatasi 500 baris; tabel dan ekspor memuat yang tersedia.</p>
      )}
    </section>
  );
}
