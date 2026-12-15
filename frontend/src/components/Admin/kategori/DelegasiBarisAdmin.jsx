// Satu baris admin di panel Delegasi (dipindah apa adanya dari DelegasiTab.jsx).
// Props: username, meta (keterangan), badge (opsional), saya (lencana "Anda"), onCabut (tombol Cabut hanya bila ada),
// sibuk, labelCabut (label aksesibel tombol).
import { Trash2 } from 'lucide-react';

import { inisial, warnaAvatar } from '../../../utils/inisial';
import Lencana from '../../ui/Lencana';

export default function DelegasiBarisAdmin({ username, meta, badge, saya, onCabut, sibuk, labelCabut }) {
  const awal = inisial(username);
  return (
    <li className="flex items-center gap-3 px-4 py-3 transition-colors hover:bg-canvas/50">
      <span
        aria-hidden="true"
        style={warnaAvatar(username)}
        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full font-mono text-[11px] font-semibold"
      >
        {awal}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="truncate text-sm font-medium text-ink">{username}</p>
          {saya && (
            <Lencana nada="garis" className="border-primary/30 bg-primary/5 text-primary">Anda</Lencana>
          )}
          {badge && (
            <Lencana nada="garis" className="border-hairline bg-surface-soft text-muted">{badge}</Lencana>
          )}
        </div>
        <p className="mt-0.5 truncate text-xs text-muted">{meta}</p>
      </div>
      {onCabut && (
        <button
          type="button"
          onClick={onCabut}
          disabled={sibuk}
          aria-label={labelCabut}
          title={labelCabut}
          className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-md border border-hairline px-2 text-xs text-muted transition-colors hover:border-error/40 hover:bg-error/5 hover:text-error disabled:opacity-50 sm:px-2.5"
        >
          <Trash2 size={14} aria-hidden="true" />
          <span className="hidden sm:inline">Cabut</span>
        </button>
      )}
    </li>
  );
}
