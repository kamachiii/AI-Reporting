// Kerangka dashboard saat data pertama dimuat. Bentuknya mengikuti RingkasanKesehatan dan StripMetrik
// (termasuk kolom berdasarkan lebar panel), supaya halaman tidak melompat saat data tiba.
const bar = (kelas) => <div className={`rounded bg-surface-card ${kelas}`} />;

export default function DashboardSkeleton() {
  return (
    <div role="status" aria-busy="true" className="space-y-5 motion-safe:animate-pulse">
      <p className="sr-only">Memuat dashboard…</p>
      <div className="grid overflow-hidden rounded-xl border border-hairline bg-surface lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <div className="space-y-4 px-6 py-6">{bar('h-3 w-28')}{bar('h-14 w-40')}{bar('h-3')}{bar('h-3 w-3/4')}</div>
        <div className="space-y-4 border-t border-hairline bg-surface-soft/60 px-6 py-6 lg:border-l lg:border-t-0">
          {[1, 2, 3, 4].map((i) => <div key={i} className="h-3 rounded bg-surface-cream-strong/60" />)}
        </div>
      </div>
      <div className="@container overflow-hidden rounded-xl border border-hairline bg-hairline">
        <div className="grid gap-px @xl:grid-cols-2 @5xl:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className={`space-y-3 bg-surface px-6 py-5 ${i === 3 ? '@xl:col-span-2 @5xl:col-span-1' : ''}`}>
              {bar('h-3 w-28')}{bar('h-10 w-36')}{bar('h-3 w-40')}{bar('h-3 w-3/4')}
            </div>
          ))}
        </div>
      </div>
      <div className="rounded-xl border border-hairline bg-surface px-6 py-5">{bar('h-3 w-32')}<div className="mt-4 h-44 rounded bg-surface-card" /></div>
    </div>
  );
}
