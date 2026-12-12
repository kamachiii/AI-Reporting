import { useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react';
import { MoveHorizontal } from 'lucide-react';
import { hitungKolomTersembunyi } from '../../../utils/kolomTabel';

// Wadah tabel yang bisa digeser ke samping. Bila ada kolom yang berada di luar layar (atau tertutup kolom aksi
// yang menempel), di bawah tabel muncul keterangan berapa kolom yang belum terlihat. Tanpa ini tabel lebar di
// layar sempit tampak lengkap padahal sebagian kolomnya tersembunyi.
export default function TabelGeser({ children, ref }) {
  const wadah = useRef(null);
  const [tersembunyi, setTersembunyi] = useState(0);
  const ukur = useCallback(() => setTersembunyi(hitungKolomTersembunyi(wadah.current)), []);
  useImperativeHandle(ref, () => wadah.current, []);

  useEffect(() => {
    const el = wadah.current;
    if (!el || typeof ResizeObserver === 'undefined') return undefined;
    // ResizeObserver memanggil ukur sekali saat mulai mengamati, lalu tiap ukuran wadah atau tabel berubah
    // (data termuat, layar diputar).
    const pengamat = new ResizeObserver(ukur);
    pengamat.observe(el);
    if (el.firstElementChild) pengamat.observe(el.firstElementChild);
    return () => pengamat.disconnect();
  }, [ukur]);

  return (
    <>
      <div ref={wadah} onScroll={ukur} className="relative overflow-x-auto">{children}</div>
      {tersembunyi > 0 && (
        <p aria-hidden="true" className="flex items-center gap-1.5 border-t border-hairline-soft px-4 py-2 text-xs text-muted">
          <MoveHorizontal size={13} /> Geser tabel ke samping untuk {tersembunyi} kolom lain
        </p>
      )}
    </>
  );
}
