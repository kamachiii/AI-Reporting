// Kartu "Admin sistem" di tab Delegasi (dipindah apa adanya dari DelegasiTab.jsx).
// Props: platform (baris admin sistem), root (boleh mengangkat/mencabut), adaKandidat (ada akun yang bisa diangkat),
// idSaya, sibuk, onAngkat() membuka modal, onCabut(row).
import { ShieldCheck, ShieldPlus } from 'lucide-react';

import Tombol from '../../ui/Tombol';
import Lencana from '../../ui/Lencana';
import DelegasiBarisAdmin from './DelegasiBarisAdmin';

export default function DelegasiPanelPlatform({ platform, root, adaKandidat, idSaya, sibuk, onAngkat, onCabut }) {
  return (
    <section className="flex min-w-0 flex-col rounded-xl border border-hairline bg-surface">
      <header className="flex flex-wrap items-start gap-x-3 gap-y-3 border-b border-hairline px-4 py-4">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surface-soft text-muted">
          <ShieldCheck size={16} aria-hidden="true" />
        </span>
        <div className="min-w-[12rem] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-ink">Admin sistem</h3>
            <Lencana nada="garis" className="border-hairline text-muted">{platform.length} akun</Lencana>
          </div>
          <p className="mt-0.5 text-xs leading-relaxed text-muted">
            Akses penuh ke semua perusahaan: kategori, pemetaan objek, dan delegasi.
          </p>
        </div>
        {root && (
          <Tombol
            type="button"
            onClick={onAngkat}
            disabled={!adaKandidat}
            title={adaKandidat ? 'Angkat admin sistem' : 'Semua akun aktif sudah menjadi admin'}
            variasi="utama" ukuran="kecil" className="shrink-0"
          >
            <ShieldPlus size={13} aria-hidden="true" /> Angkat admin sistem
          </Tombol>
        )}
      </header>
      {platform.length ? (
        <ul className="divide-y divide-hairline">
          {platform.map((row) => (
            <DelegasiBarisAdmin
              key={row.user_id}
              username={row.username}
              saya={row.user_id === idSaya}
              meta="Akses penuh ke semua perusahaan"
              labelCabut={`Cabut ${row.username} dari admin sistem`}
              sibuk={sibuk}
              onCabut={root ? () => onCabut(row) : undefined}
            />
          ))}
        </ul>
      ) : (
        <div className="px-4 py-10 text-center">
          <ShieldCheck size={20} className="mx-auto text-muted" aria-hidden="true" />
          <p className="mt-2 text-sm font-medium text-ink">Belum ada admin sistem tambahan</p>
          <p className="mt-1 text-xs text-muted">Akun admin utama tetap memegang akses ini.</p>
        </div>
      )}
      {!root && (
        <p className="border-t border-hairline px-4 py-3 text-xs text-muted">
          Hanya akun admin utama yang bisa mengangkat atau mencabut admin sistem.
        </p>
      )}
    </section>
  );
}
