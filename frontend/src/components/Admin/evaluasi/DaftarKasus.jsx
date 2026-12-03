import { useMemo, useState } from 'react';
import { Pencil, Plus, Search, Trash2 } from 'lucide-react';
import { indeksKasus, labelJenisKasus, perubahanSejakRun, saringKasus } from '../../../utils/evaluasi';
import { FOKUS, KELAS_INPUT, KELAS_PILIH, TOMBOL_UTAMA } from './umum';

const JENIS = [
  ['semua', 'Semua jenis'], ['data', 'Data'], ['lanjutan', 'Lanjutan'],
  ['klarifikasi', 'Klarifikasi'], ['penolakan', 'Penolakan'],
];
const STATUS = [['semua', 'Semua status'], ['aktif', 'Aktif'], ['nonaktif', 'Nonaktif']];

// Sakelar aktif/nonaktif: satu klik, langsung tersimpan. Statusnya dibaca lewat aria-checked
// dan teks tersembunyi, bukan hanya posisi dan warna.
function Sakelar({ aktif, sibuk, label, onUbah }) {
  return (
    <button
      type="button" role="switch" aria-checked={aktif} aria-label={label} title={label}
      disabled={sibuk} onClick={onUbah}
      className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors before:absolute before:-inset-2.5 before:content-[''] ${FOKUS} disabled:cursor-not-allowed disabled:opacity-50 ${aktif ? 'border-primary bg-primary' : 'border-switch-off-line bg-switch-off'}`}
    >
      <span
        aria-hidden="true"
        className={`inline-block size-3.5 rounded-full bg-surface shadow-[0_1px_2px_color-mix(in_srgb,var(--color-scrim)_25%,transparent)] transition-transform ${aktif ? 'translate-x-[18px]' : 'translate-x-0.5'}`}
      />
    </button>
  );
}

// Hasil milik kasus pada saat run. Bila isi kasus berubah sesudahnya, hasilnya diredam dan diberi
// keterangan: itu hasil kasus yang dulu, bukan yang sekarang.
function HasilTerakhir({ hasil, usang }) {
  if (!hasil) return <span className="text-xs text-muted">—</span>;
  const teks = hasil === 'lulus' ? 'Lulus' : 'Gagal';
  if (usang) {
    return (
      <span className="text-xs text-muted" title="Kasus ini diubah setelah run sah terakhir, jadi hasilnya milik kasus yang dulu.">
        <span className="line-through decoration-muted/60">{teks}</span> · diubah
      </span>
    );
  }
  return <span className={`text-xs ${hasil === 'lulus' ? 'text-positive-800' : 'text-alert-800'}`}>{teks}</span>;
}

export default function DaftarKasus({
  kasus, hasilPerKasus, waktuRunSah, sibukId, terkunci, pesan, onTambah, onUbah, onGantiStatus, onHapus,
}) {
  const [q, setQ] = useState('');
  const [jenis, setJenis] = useState('semua');
  const [status, setStatus] = useState('semua');
  const tampil = useMemo(() => saringKasus(kasus, { q, jenis, status }), [kasus, q, jenis, status]);
  const disaring = q.trim() !== '' || jenis !== 'semua' || status !== 'semua';

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <label className="relative min-w-52 flex-1 sm:max-w-sm">
          <span className="sr-only">Cari pertanyaan uji</span>
          <Search size={15} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Cari pertanyaan atau catatan…"
            className={`${KELAS_INPUT} pl-9`}
          />
        </label>
        <select aria-label="Saring menurut jenis" value={jenis} onChange={(e) => setJenis(e.target.value)} className={KELAS_PILIH}>
          {JENIS.map(([nilai, label]) => <option key={nilai} value={nilai}>{label}</option>)}
        </select>
        <select aria-label="Saring menurut status" value={status} onChange={(e) => setStatus(e.target.value)} className={KELAS_PILIH}>
          {STATUS.map(([nilai, label]) => <option key={nilai} value={nilai}>{label}</option>)}
        </select>
        <button type="button" onClick={onTambah} disabled={terkunci} className={`${TOMBOL_UTAMA} ml-auto`}>
          <Plus size={15} aria-hidden="true" />Tambah pertanyaan
        </button>
      </div>

      <div aria-live="polite" className="min-h-5">
        {pesan && (
          <p role={pesan.galat ? 'alert' : 'status'} className={`max-w-3xl text-sm ${pesan.galat ? 'rounded-md border border-error/20 bg-error/5 px-3 py-2 text-ink' : 'text-positive-800'}`}>
            {pesan.teks}
          </p>
        )}
      </div>

      {kasus.length === 0 ? (
        <div className="rounded-lg border border-dashed border-hairline bg-surface px-6 py-10 text-center">
          <h3 className="font-serif text-lg text-ink">Belum ada pertanyaan uji</h3>
          <p className="mx-auto mt-1 max-w-md text-sm text-muted text-pretty">
            Tambahkan pertanyaan beserta SQL acuannya. Evaluasi menilai jawaban AI terhadap acuan itu.
          </p>
        </div>
      ) : tampil.length === 0 ? (
        <p className="rounded-lg border border-hairline bg-surface px-4 py-8 text-center text-sm text-muted">
          Tidak ada pertanyaan yang cocok dengan pencarian atau saringan.
        </p>
      ) : (
        <>
        {/* Layar sempit: satu kartu per kasus dengan aksi yang selalu terlihat dan mudah disentuh */}
        <ul className="space-y-2 md:hidden">
          {tampil.map((k) => (
            <li key={k.id} className={`rounded-lg border border-hairline p-4 ${k.aktif ? 'bg-surface' : 'bg-canvas/60'}`}>
              <p className={`text-sm text-pretty ${k.aktif ? 'text-ink' : 'text-muted'}`}>{k.pertanyaan}</p>
              {Array.isArray(k.giliran_awal) && k.giliran_awal.length > 0 && (
                <p className="mt-1 text-xs text-muted text-pretty">Didahului: {k.giliran_awal.join(' › ')}</p>
              )}
              {k.catatan && <p title={k.catatan} className="mt-1 line-clamp-2 text-xs text-muted text-pretty">Catatan: {k.catatan}</p>}
              <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                <span>{labelJenisKasus(k)}</span>
                <span>Run sah terakhir: <HasilTerakhir hasil={hasilPerKasus?.get(k.id)} usang={perubahanSejakRun(k.id, indeksKasus([k]), waktuRunSah) === 'diubah'} /></span>
              </p>
              <div className="mt-3 flex items-center justify-between gap-3 border-t border-hairline pt-3">
                <span className="flex items-center gap-2 text-sm text-ink">
                  <Sakelar
                    aktif={k.aktif} sibuk={terkunci || sibukId !== null}
                    label={`${k.aktif ? 'Nonaktifkan' : 'Aktifkan'} kasus ${k.id}`}
                    onUbah={() => onGantiStatus(k)}
                  />
                  {k.aktif ? 'Aktif' : 'Nonaktif'}
                </span>
                <span className="flex items-center gap-2">
                  <button
                    type="button" onClick={() => onUbah(k)} disabled={terkunci || sibukId !== null} aria-label={`Ubah kasus ${k.id}`}
                    className={`inline-flex min-h-10 items-center gap-1.5 rounded-md border border-hairline bg-surface px-3 text-sm text-ink ${FOKUS} disabled:cursor-not-allowed disabled:opacity-40`}
                  >
                    <Pencil size={15} aria-hidden="true" />Ubah
                  </button>
                  <button
                    type="button" onClick={() => onHapus(k)} disabled={terkunci || sibukId !== null} aria-label={`Hapus kasus ${k.id}`}
                    className={`inline-flex min-h-10 items-center gap-1.5 rounded-md border border-hairline bg-surface px-3 text-sm text-error ${FOKUS} disabled:cursor-not-allowed disabled:opacity-40`}
                  >
                    <Trash2 size={15} aria-hidden="true" />Hapus
                  </button>
                </span>
              </div>
            </li>
          ))}
        </ul>
        <div className="relative hidden max-h-[36rem] overflow-auto rounded-lg border border-hairline bg-surface md:block">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 z-10 border-b border-hairline bg-surface text-xs text-muted">
              <tr>
                <th scope="col" className="px-4 py-2.5 font-medium">Pertanyaan</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Jenis</th>
                <th scope="col" className="px-4 py-2.5 font-medium" title="Hasil pada run sah terakhir">Run sah terakhir</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Aktif</th>
                <th scope="col" className="px-4 py-2.5 text-right font-medium"><span className="sr-only">Aksi</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {tampil.map((k) => {
                const sibuk = sibukId === k.id;
                const label = labelJenisKasus(k);
                return (
                  <tr key={k.id} className={`transition-colors hover:bg-canvas/70 ${k.aktif ? '' : 'bg-canvas/40'}`}>
                    <td className="min-w-0 max-w-xl px-4 py-3">
                      <p className={`text-pretty ${k.aktif ? 'text-ink' : 'text-muted'}`}>{k.pertanyaan}</p>
                      {Array.isArray(k.giliran_awal) && k.giliran_awal.length > 0 && (
                        <p className="mt-0.5 text-xs text-muted text-pretty">Didahului: {k.giliran_awal.join(' › ')}</p>
                      )}
                      {k.catatan && <p title={k.catatan} className="mt-0.5 line-clamp-2 text-xs text-muted text-pretty">Catatan: {k.catatan}</p>}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-body">{label}</td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <HasilTerakhir hasil={hasilPerKasus?.get(k.id)} usang={perubahanSejakRun(k.id, indeksKasus([k]), waktuRunSah) === 'diubah'} />
                    </td>
                    <td className="px-4 py-3">
                      <Sakelar
                        aktif={k.aktif} sibuk={terkunci || sibukId !== null}
                        label={`${k.aktif ? 'Nonaktifkan' : 'Aktifkan'} kasus ${k.id}`}
                        onUbah={() => onGantiStatus(k)}
                      />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <button
                        type="button" onClick={() => onUbah(k)} disabled={terkunci || sibukId !== null}
                        aria-label={`Ubah kasus ${k.id}`} title="Ubah"
                        className={`rounded p-1.5 text-muted transition-colors hover:text-ink ${FOKUS} disabled:cursor-not-allowed disabled:opacity-40`}
                      >
                        <Pencil size={16} aria-hidden="true" />
                      </button>
                      <button
                        type="button" onClick={() => onHapus(k)} disabled={terkunci || sibukId !== null}
                        aria-label={`Hapus kasus ${k.id}`} title="Hapus"
                        className={`rounded p-1.5 text-muted transition-colors hover:text-error ${FOKUS} disabled:cursor-not-allowed disabled:opacity-40`}
                      >
                        <Trash2 size={16} aria-hidden="true" />
                      </button>
                      {sibuk && <span className="sr-only">Memproses…</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        </>
      )}

      <p className="text-xs text-muted">
        Menampilkan <span className="font-mono tabular-nums">{tampil.length}</span> dari <span className="font-mono tabular-nums">{kasus.length}</span> pertanyaan{disaring ? ' (disaring)' : ''}.
        {' '}Kolom Run sah terakhir menunjukkan hasil kasus pada run sah terbaru.
      </p>
    </section>
  );
}
