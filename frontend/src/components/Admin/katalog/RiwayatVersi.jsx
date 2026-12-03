import { useEffect, useState } from 'react';
import { Loader2, X } from 'lucide-react';

import { api } from '../../../services/api';
import { pesanGalatApi } from '../../../utils/katalogData';
import ModalFrame from '../common/ModalFrame';
import { TOMBOL_IKON } from './gaya';

function formatWaktu(iso) {
  try {
    return new Date(iso).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' });
  } catch {
    return iso;
  }
}

function IsiRiwayat({ entitas, id, judul, onTutup }) {
  const [items, setItems] = useState(null);
  const [galat, setGalat] = useState('');

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKatalogRiwayat(entitas, id, ctrl.signal)
      .then((data) => setItems(data.items || []))
      .catch((error) => {
        if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Riwayat gagal dimuat.'));
      });
    return () => ctrl.abort();
  }, [entitas, id]);

  return (
    <div className="w-full rounded-lg bg-surface p-5 shadow-lg">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <h3 id="judul-riwayat-katalog" className="text-sm font-semibold text-ink">Riwayat versi · {judul}</h3>
          <p className="mt-1 text-xs text-muted">Salinan definisi setiap versi. Tetap tersimpan walau entitasnya dihapus.</p>
        </div>
        <button type="button" onClick={onTutup} className={TOMBOL_IKON} aria-label="Tutup riwayat"><X size={15} /></button>
      </div>
      {galat && <p role="alert" className="text-xs text-error">{galat}</p>}
      {!galat && items === null && (
        <p className="flex items-center gap-2 text-xs text-muted"><Loader2 size={13} className="animate-spin" aria-hidden="true" /> Memuat riwayat</p>
      )}
      {items?.length === 0 && <p className="text-xs text-muted">Belum ada versi tercatat.</p>}
      <ol className="space-y-3">
        {(items || []).map((v) => (
          <li key={v.versi} className="rounded-md border border-hairline">
            <p className="flex flex-wrap items-center gap-2 border-b border-hairline px-3 py-2 text-xs">
              <span className="font-semibold text-ink tabular-nums">v{v.versi}</span>
              <span className="text-muted">{formatWaktu(v.dibuat_pada)}</span>
              <span className="text-muted">{v.dibuat_oleh || 'tanpa pengguna'}</span>
            </p>
            <pre className="max-h-56 overflow-auto whitespace-pre-wrap break-all p-3 font-mono text-[11px] text-ink">
              {JSON.stringify(v.definisi, null, 2)}
            </pre>
          </li>
        ))}
      </ol>
    </div>
  );
}

export default function RiwayatVersi({ target, onTutup }) {
  return (
    <ModalFrame open={Boolean(target)} onClose={onTutup} labelId="judul-riwayat-katalog"
      panelClassName="max-w-2xl max-h-[calc(100vh-2rem)] overflow-y-auto">
      {target && <IsiRiwayat key={`${target.entitas}-${target.id}`} {...target} onTutup={onTutup} />}
    </ModalFrame>
  );
}
