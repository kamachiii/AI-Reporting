// Bagian tab Kategori (dipindah apa adanya dari KategoriTab.jsx, review 4.4).
import { Database, ShieldCheck } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';
import { LABEL_BADGE } from './gayaKategori';

export default function KategoriSumberData({ setBukaSumber, bukaSumber, sumber, bukaPemetaan, sibuk, ubahMode, mintaAktivasi }) {
  return (
      <section className="rounded-lg border border-hairline">
        <header className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-ink">Sumber data & status pemetaan</h3>
            <p className="text-xs text-muted">Migrasi bertahap per sumber: mode “lama” memakai izin role lama; mode “kategori” menutup objek yang belum dipetakan.</p>
          </div>
          <button
            type="button"
            onClick={() => setBukaSumber((sekarang) => !sekarang)}
            aria-expanded={bukaSumber}
            className="rounded-md border border-hairline px-3 py-1.5 text-xs text-body hover:bg-surface-soft"
          >
            {bukaSumber ? 'Sembunyikan' : `Tampilkan ${sumber.length} sumber`}
          </button>
        </header>
        {bukaSumber && (
        <div className="divide-y divide-hairline border-t border-hairline">
          {sumber.map((item) => {
            const ringkas = item.ringkasan || {};
            const belum = ringkas.belum_dipetakan ?? 0;
            const adaKatalog = ringkas.katalog_tersedia !== false && (ringkas.katalog_tabel ?? 0) > 0;
            const bisaAktivasi = adaKatalog && belum === 0;
            return (
              <div key={item.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <Database size={16} className="text-muted" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink">{item.name}</p>
                  <p className="text-xs text-muted">{item.db_engine} · {item.db_name} · {formatAngka(ringkas.tabel_dipetakan ?? 0)}/{formatAngka(ringkas.katalog_tabel ?? 0)} objek dipetakan</p>
                </div>
                <span className={`${LABEL_BADGE} ${item.mode === 'kategori' ? 'border-primary/30 bg-primary/5 text-primary' : 'border-hairline text-muted'}`}>
                  <ShieldCheck size={12} /> mode {item.mode}
                </span>
                <span className={`${LABEL_BADGE} ${!adaKatalog ? 'border-warning/40 text-warning' : belum ? 'border-warning/40 text-warning' : 'border-success/30 text-success'}`}>
                  {!adaKatalog ? 'katalog belum tersedia' : belum ? `${formatAngka(belum)} belum` : 'tuntas'}
                </span>
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick={() => bukaPemetaan(item)} className="rounded-md border border-hairline px-3 py-1.5 text-xs hover:bg-surface-soft">Kelola pemetaan</button>
                  {item.mode === 'kategori' ? (
                    <button type="button" disabled={sibuk} onClick={() => ubahMode(item, 'lama')} className="rounded-md border border-hairline px-3 py-1.5 text-xs text-muted hover:bg-surface-soft disabled:opacity-50">Kembalikan ke lama</button>
                  ) : (
                    <button
                      type="button"
                      disabled={sibuk || !bisaAktivasi}
                      title={!adaKatalog ? 'Katalog skema belum tersedia. Panen skema dulu' : belum ? 'Lengkapi pemetaan dulu' : 'Aktifkan mode kategori'}
                      onClick={() => mintaAktivasi(item)}
                      className={`rounded-md border px-3 py-1.5 text-xs font-semibold ${sibuk || !bisaAktivasi ? 'cursor-not-allowed border-hairline bg-surface-soft text-muted' : 'border-primary bg-primary text-on-primary hover:bg-primary/90'}`}
                    >
                      Aktifkan kategori
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        )}
      </section>
  );
}
