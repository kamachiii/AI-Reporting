/** Pilihan metrik untuk grafik dan tabel: tombol segmen kecil, bukan dropdown. */
export default function PilihUkuran({ ukuran, dipilih, onPilih }) {
  return (
    <div role="group" aria-label="Metrik grafik" className="mb-2 inline-flex rounded-lg bg-surface-soft p-0.5">
      {ukuran.map((u) => (
        <button
          key={u.nama} type="button" aria-pressed={u.nama === dipilih} onClick={() => onPilih(u.nama)}
          className={`min-h-8 rounded-md px-3 text-xs transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary ${
            u.nama === dipilih ? 'bg-surface text-ink shadow-kartu' : 'text-muted hover:text-ink'
          }`}
        >
          {u.label || u.nama}
        </button>
      ))}
    </div>
  );
}
