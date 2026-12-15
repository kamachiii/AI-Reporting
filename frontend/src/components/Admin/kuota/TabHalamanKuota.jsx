// Tab "Kuota saat ini" / "Riwayat pemakaian" di tampilan semua cabang.
// Props: halaman (id aktif), onPilih(id), daftar ([{ id, label, deskripsi }]).
export default function TabHalamanKuota({ halaman, onPilih, daftar }) {
  return (
    <div role="tablist" aria-label="Jenis tampilan kuota" className="flex gap-1 overflow-x-auto border-b border-hairline">
      {daftar.map((item, indeks) => {
        const aktif = item.id === halaman;
        const pindah = (tujuan) => {
          const berikut = daftar[(tujuan + daftar.length) % daftar.length];
          onPilih(berikut.id);
          document.getElementById(`tab-kuota-${berikut.id}`)?.focus();
        };
        return <button key={item.id} id={`tab-kuota-${item.id}`} type="button" role="tab" tabIndex={aktif ? 0 : -1} aria-selected={aktif} aria-controls="panel-kuota" title={item.deskripsi}
          onClick={() => onPilih(item.id)}
          onKeyDown={event => {
            if (event.key === 'ArrowRight') { event.preventDefault(); pindah(indeks + 1); }
            else if (event.key === 'ArrowLeft') { event.preventDefault(); pindah(indeks - 1); }
          }}
          className={`min-h-11 shrink-0 border-b-2 px-4 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${aktif ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}>
          {item.label}
        </button>;
      })}
    </div>
  );
}
