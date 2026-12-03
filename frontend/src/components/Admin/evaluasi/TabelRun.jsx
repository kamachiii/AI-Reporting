import { useState } from 'react';
import { filterRuns, pengujiRun, ringkasRun, runLengkap, totalAcuanRun } from '../../../utils/evaluasi';
import { FOKUS, TOMBOL_SEKUNDER, waktuTeks } from './umum';
import { LabelKesehatan, SelAkurasi } from './elemen';

const FILTER = [
  { id: 'semua', label: 'Semua' },
  { id: 'sah', label: 'Sah' },
  { id: 'bermasalah', label: 'Bermasalah' },
];

export default function TabelRun({ runs, bisaMuatLagi, memuatLagi, onMuatLagi, onBuka }) {
  const [filter, setFilter] = useState('semua');
  const tampil = filterRuns(runs, filter);
  const acuan = totalAcuanRun(runs);

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Saring riwayat run" className="inline-flex rounded-md border border-hairline bg-surface p-0.5">
          {FILTER.map((f) => (
            <button
              key={f.id} type="button" aria-pressed={filter === f.id} onClick={() => setFilter(f.id)}
              className={`rounded px-3 py-1.5 text-sm transition-colors ${FOKUS} ${filter === f.id ? 'bg-canvas font-medium text-ink' : 'text-muted hover:text-ink'}`}
            >
              {f.label}
              <span className="ml-1.5 font-mono text-xs tabular-nums text-muted">{filterRuns(runs, f.id).length}</span>
            </button>
          ))}
        </div>
        <p className="text-xs text-muted">Klik sebuah run untuk melihat kasus yang gagal dan alasannya.</p>
      </div>

      {tampil.length === 0 ? (
        <p className="rounded-lg border border-hairline bg-surface px-4 py-8 text-center text-sm text-muted">
          Tidak ada run yang cocok dengan saringan ini.
        </p>
      ) : (
        <>
        {/* Layar sempit: satu kartu per run, seluruh kartu dapat disentuh */}
        <ul className="space-y-2 md:hidden">
          {tampil.map((run) => {
            const ringkas = ringkasRun(run);
            return (
              <li key={run.id}>
                <button
                  type="button" onClick={() => onBuka(run.id)} aria-label={`Buka rincian run ${run.id}`}
                  className={`block w-full rounded-lg border border-hairline bg-surface p-4 text-left transition-colors hover:bg-canvas/70 ${FOKUS}`}
                >
                  <span className="flex items-center justify-between gap-3">
                    <span className="font-mono text-sm tabular-nums text-primary">#{run.id}</span>
                    <LabelKesehatan kesehatan={ringkas.kesehatan} />
                  </span>
                  <span className="mt-2 block text-base">
                    <SelAkurasi ringkas={ringkas} />
                    {!runLengkap(run, acuan) && <span className="ml-2 text-xs text-muted">sebagian</span>}
                  </span>
                  <span className="mt-1 block text-xs text-muted">
                    {waktuTeks(run.created_at)} · penguji {pengujiRun(run)} · ditolak verifier <span className="font-mono tabular-nums">{run.pelanggaran_verifier}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        <div className="relative hidden max-h-[32rem] overflow-auto rounded-lg border border-hairline bg-surface md:block">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 z-10 border-b border-hairline bg-surface text-xs text-muted">
              <tr>
                <th scope="col" className="px-4 py-2.5 font-medium">Run</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Waktu</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Lulus</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Kesehatan</th>
                <th scope="col" className="px-4 py-2.5 text-right font-medium">Ditolak verifier</th>
                <th scope="col" className="px-4 py-2.5 font-medium" title="Akun yang menjawab pertanyaan pada run ini">Penguji</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {tampil.map((run) => {
                const ringkas = ringkasRun(run);
                return (
                  <tr key={run.id} onClick={() => onBuka(run.id)} className="cursor-pointer transition-colors hover:bg-canvas/70">
                    <td className="px-4 py-2.5">
                      <button
                        type="button" onClick={(e) => { e.stopPropagation(); onBuka(run.id); }}
                        aria-label={`Buka rincian run ${run.id}`}
                        className={`font-mono tabular-nums text-primary hover:underline ${FOKUS}`}
                      >
                        #{run.id}
                      </button>
                    </td>
                    <td className="whitespace-nowrap px-4 py-2.5 text-body">{waktuTeks(run.created_at)}</td>
                    <td className="whitespace-nowrap px-4 py-2.5">
                      <SelAkurasi ringkas={ringkas} />
                      {!runLengkap(run, acuan) && (
                        <span className="ml-2 text-xs text-muted" title="Run dengan batas kasus: bukan ukuran mutu">sebagian</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5"><LabelKesehatan kesehatan={ringkas.kesehatan} /></td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-body">{run.pelanggaran_verifier}</td>
                    <td className="px-4 py-2.5 text-body">{pengujiRun(run)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        </>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted">
        <p>Menampilkan <span className="font-mono tabular-nums">{tampil.length}</span> dari <span className="font-mono tabular-nums">{runs.length}</span> run yang dimuat.</p>
        {bisaMuatLagi && (
          <button type="button" onClick={onMuatLagi} disabled={memuatLagi} className={`${TOMBOL_SEKUNDER} min-h-9 py-1.5`}>
            {memuatLagi ? 'Memuat…' : 'Muat lebih banyak'}
          </button>
        )}
      </div>
      <p className="max-w-3xl text-xs text-muted text-pretty">
        Run berstatus Diragukan atau Tidak sah dicoret karena angkanya tercemar gangguan penyedia AI, bukan jawaban salah. Run tanpa status dibuat sebelum penilaian ini ada.
      </p>
    </section>
  );
}
