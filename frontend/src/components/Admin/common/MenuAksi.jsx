import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { MoreVertical } from 'lucide-react';
import TombolIkon from './TombolIkon';
import { posisiMenu } from '../../../utils/tabel';

const TINGGI_ITEM = 44;
const NADA_ITEM = {
  biasa: 'text-ink hover:bg-surface-soft focus-visible:bg-surface-soft',
  bahaya: 'text-error hover:bg-error/5 focus-visible:bg-error/5',
};
const NADA_IKON = { biasa: '', sukses: 'text-success', bahaya: 'text-error' };

/**
 * Menu aksi sekunder (⋮) yang melayang di atas tabel lewat portal, supaya tidak terpotong kotak gulir.
 * `item`: `{ teks, ikon, nada: 'biasa'|'bahaya', nadaIkon, onPilih, tampil }`. Menutup lewat Escape, klik di luar,
 * pilihan, atau saat layar digulir/diubah ukurannya (posisinya tetap, jadi akan melenceng bila dibiarkan).
 */
export default function MenuAksi({ label, item, lebar = 176, disabled = false }) {
  const [posisi, setPosisi] = useState(null);
  const daftar = item.filter((x) => x.tampil !== false);
  const buka = posisi !== null;
  const tutup = () => setPosisi(null);

  useEffect(() => {
    if (!buka) return undefined;
    const saatKunci = (e) => { if (e.key === 'Escape') tutup(); };
    window.addEventListener('keydown', saatKunci);
    window.addEventListener('resize', tutup);
    window.addEventListener('scroll', tutup, true);
    return () => {
      window.removeEventListener('keydown', saatKunci);
      window.removeEventListener('resize', tutup);
      window.removeEventListener('scroll', tutup, true);
    };
  }, [buka]);

  const alihkan = (e) => {
    if (buka) { tutup(); return; }
    setPosisi(posisiMenu({
      rect: e.currentTarget.getBoundingClientRect(),
      lebarMenu: lebar,
      tinggiMenu: daftar.length * TINGGI_ITEM + 16,
      layar: { lebar: window.innerWidth, tinggi: window.innerHeight },
    }));
  };

  return (
    <>
      <TombolIkon onClick={alihkan} disabled={disabled} aria-haspopup="menu" aria-expanded={buka} title="Aksi lainnya" aria-label={label}>
        <MoreVertical size={15} aria-hidden="true" />
      </TombolIkon>
      {buka && createPortal(
        <>
          <div className="fixed inset-0 z-[9998]" onMouseDown={tutup} aria-hidden="true" />
          <div role="menu" className="fixed z-[9999] rounded-md border border-hairline bg-surface py-1 shadow-lg" style={{ top: posisi.top, left: posisi.left, width: lebar }}>
            {daftar.map(({ teks, ikon: Ikon, nada = 'biasa', nadaIkon, onPilih }, urutan) => (
              <button
                key={`${urutan}-${teks}`}
                type="button"
                role="menuitem"
                onClick={() => { tutup(); onPilih(); }}
                className={`flex min-h-11 w-full cursor-pointer items-center gap-2 px-4 py-2 text-left text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/40 ${NADA_ITEM[nada]}`}
              >
                {Ikon && <Ikon size={14} aria-hidden="true" className={NADA_IKON[nadaIkon || nada]} />}
                {teks}
              </button>
            ))}
          </div>
        </>,
        document.body,
      )}
    </>
  );
}
