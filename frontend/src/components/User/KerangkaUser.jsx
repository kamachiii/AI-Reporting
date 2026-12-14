// Kerangka sisi pengguna saat daftar pertama dimuat. Bentuk dan jarak meniru baris aslinya
// (TemplateLibrary dan ChatHistorySidebar) supaya isi tidak melompat saat data tiba.
const bar = (kelas) => <div className={`rounded bg-surface-card ${kelas}`} />;
const LEBAR_TANYA = ['w-11/12', 'w-4/5', 'w-2/3'];
const LEBAR_JUDUL = ['w-4/5', 'w-2/3', 'w-11/12', 'w-1/2', 'w-3/4'];

export function KerangkaDaftarTemplate({ jumlah = 3 }) {
  return (
    <div role="status" aria-busy="true" className="motion-safe:animate-pulse">
      <p className="sr-only">Memuat template…</p>
      <ul className="divide-y divide-hairline border-y border-hairline">
        {Array.from({ length: jumlah }).map((_, i) => (
          <li key={i} className="grid gap-x-6 gap-y-3 py-5 sm:grid-cols-[minmax(0,1fr)_auto]">
            <div className="min-w-0">
              {bar(i % 2 ? 'h-4 w-1/2' : 'h-4 w-2/5')}
              {bar('mt-2 h-3 w-3/5')}
              <div className="mt-3 space-y-2.5">
                {LEBAR_TANYA.slice(0, i % 2 ? 2 : 3).map((lebar, k) => (
                  <div key={k} className="flex items-center gap-2.5"><div className="h-3 w-3 shrink-0 rounded bg-surface-card" />{bar(`h-3.5 ${lebar}`)}</div>
                ))}
              </div>
            </div>
            <div className="flex items-start gap-1">
              <div className="h-9 w-24 rounded-lg bg-surface-card" />
              <div className="size-9 rounded-lg bg-surface-card" />
              <div className="size-9 rounded-lg bg-surface-card" />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function KerangkaPercakapan() {
  return (
    <div role="status" aria-busy="true" className="space-y-3 motion-safe:animate-pulse">
      <p className="sr-only">Memuat daftar percakapan…</p>
      {[3, 4].map((jumlah, g) => (
        <div key={g} className="space-y-1">
          <div className="flex items-center justify-between px-2 pb-1 pt-2">{bar('h-3 w-16')}{bar('h-3 w-3')}</div>
          {Array.from({ length: jumlah }).map((_, i) => (
            <div key={i} className="flex h-9 items-center gap-2 px-2.5">
              <div className="size-3.5 shrink-0 rounded bg-surface-card" />
              {bar(`h-3 ${LEBAR_JUDUL[(i + g * 2) % LEBAR_JUDUL.length]}`)}
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
