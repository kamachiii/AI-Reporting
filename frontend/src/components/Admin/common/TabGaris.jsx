import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { kelasTab } from '../../../utils/adminUi';

const tombolGeser = 'absolute top-0 bottom-px z-10 flex w-9 items-center text-muted hover:text-ink';

// Tab garis bawah untuk berpindah bagian halaman. pilihan: [{ value, label, jumlah?, judul? }].
// Bila tab lebih lebar dari wadahnya, sisi yang masih menyimpan tab diberi bayangan dan tombol geser,
// supaya tab di luar layar (mis. "Salin dari sumber lain") tidak tersembunyi tanpa tanda.
export default function TabGaris({ label, pilihan, nilai, onPilih, idDasar, kontrol, className = '' }) {
  const otomatis = useId();
  const dasar = idDasar || `tab${otomatis.replace(/:/g, '')}`;
  const refDaftar = useRef(null);
  const [sisa, setSisa] = useState({ kiri: false, kanan: false });

  const ukur = useCallback(() => {
    const el = refDaftar.current;
    if (!el) return;
    const kiri = el.scrollLeft > 1;
    const kanan = el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
    setSisa((lama) => (lama.kiri === kiri && lama.kanan === kanan ? lama : { kiri, kanan }));
  }, []);

  useEffect(() => {
    const el = refDaftar.current;
    if (!el) return undefined;
    const pengamat = new ResizeObserver(ukur);
    pengamat.observe(el);
    return () => pengamat.disconnect();
  }, [ukur, pilihan.length]);

  // Tab aktif yang berada di luar layar (dipilih lewat URL atau keyboard) digeser masuk.
  useEffect(() => {
    // Hanya scrollLeft daftar yang diubah; scrollIntoView ikut menggulir halaman bila tab di bawah layar.
    const el = refDaftar.current;
    const tab = document.getElementById(`${dasar}-${nilai}`);
    if (!el || !tab) return;
    const kiri = tab.offsetLeft - el.offsetLeft;
    if (kiri < el.scrollLeft) el.scrollLeft = kiri - 36;
    else if (kiri + tab.offsetWidth > el.scrollLeft + el.clientWidth) el.scrollLeft = kiri + tab.offsetWidth - el.clientWidth + 36;
  }, [dasar, nilai]);

  const geser = (arah) => {
    const el = refDaftar.current;
    el?.scrollBy({ left: arah * Math.max(120, el.clientWidth * 0.7), behavior: 'smooth' });
  };

  const pindah = (indeks) => {
    const tujuan = pilihan[(indeks + pilihan.length) % pilihan.length];
    onPilih(tujuan.value);
    requestAnimationFrame(() => document.getElementById(`${dasar}-${tujuan.value}`)?.focus());
  };
  return (
    <div className={`relative ${className}`}>
      <div ref={refDaftar} role="tablist" aria-label={label} onScroll={ukur}
        className="flex gap-1 overflow-x-auto border-b border-hairline [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {pilihan.map((p, indeks) => {
          const aktif = p.value === nilai;
          return (
            <button key={p.value} id={`${dasar}-${p.value}`} type="button" role="tab" tabIndex={aktif ? 0 : -1}
              aria-selected={aktif} aria-controls={kontrol} title={p.judul} onClick={() => onPilih(p.value)}
              onKeyDown={(e) => {
                if (e.key === 'ArrowRight') { e.preventDefault(); pindah(indeks + 1); }
                else if (e.key === 'ArrowLeft') { e.preventDefault(); pindah(indeks - 1); }
                else if (e.key === 'Home') { e.preventDefault(); pindah(0); }
                else if (e.key === 'End') { e.preventDefault(); pindah(pilihan.length - 1); }
              }}
              className={kelasTab(aktif)}>
              {p.label}
              {p.jumlah !== undefined && p.jumlah !== null && <span className="ml-2 font-mono text-xs tabular-nums text-muted">{p.jumlah}</span>}
            </button>
          );
        })}
      </div>
      {/* Tombol geser hanya untuk tetikus/sentuh; keyboard memakai panah kiri/kanan di antara tab. */}
      {sisa.kiri && (
        <button type="button" tabIndex={-1} aria-hidden="true" onClick={() => geser(-1)} title="Tab sebelumnya"
          className={`${tombolGeser} left-0 justify-start bg-linear-to-r from-surface via-surface/90 to-transparent`}>
          <ChevronLeft size={16} />
        </button>
      )}
      {sisa.kanan && (
        <button type="button" tabIndex={-1} aria-hidden="true" onClick={() => geser(1)} title="Tab lainnya"
          className={`${tombolGeser} right-0 justify-end bg-linear-to-l from-surface via-surface/90 to-transparent`}>
          <ChevronRight size={16} />
        </button>
      )}
    </div>
  );
}
