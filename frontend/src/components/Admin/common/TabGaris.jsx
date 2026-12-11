import { useId } from 'react';
import { kelasTab } from '../../../utils/adminUi';

// Tab garis bawah untuk berpindah bagian halaman. pilihan: [{ value, label, jumlah?, judul? }].
export default function TabGaris({ label, pilihan, nilai, onPilih, idDasar, kontrol, className = '' }) {
  const otomatis = useId();
  const dasar = idDasar || `tab${otomatis.replace(/:/g, '')}`;
  const pindah = (indeks) => {
    const tujuan = pilihan[(indeks + pilihan.length) % pilihan.length];
    onPilih(tujuan.value);
    requestAnimationFrame(() => document.getElementById(`${dasar}-${tujuan.value}`)?.focus());
  };
  return (
    <div role="tablist" aria-label={label} className={`flex gap-1 overflow-x-auto border-b border-hairline ${className}`}>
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
  );
}
