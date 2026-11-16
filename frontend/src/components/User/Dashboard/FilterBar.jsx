import { CalendarDays, Building2, RotateCcw, Layers } from 'lucide-react';
import { awalTahunBerjalan, awalTahunBerikutnya, rentangTahun, duaBelasBulanTerakhir } from './formatka';

const OPSI_DIVISI = [
  { id: 'semua', label: 'Semua' },
  { id: 'unit', label: 'Unit' },
  { id: 'bengkel', label: 'Bengkel' },
];

export default function FilterBar({
  divisi, onDivisi,
  dari, sampai, onDari, onSampai,
  opsiCabang, cabangDipilih, onCabang,
  onTerapkan, memuat,
}) {
  const tahunKini = new Date().getFullYear();
  const preset = [
    { label: 'Tahun ini', rentang: () => ({ dari: awalTahunBerjalan(), sampai: awalTahunBerikutnya() }) },
    { label: String(tahunKini - 1), rentang: () => rentangTahun(tahunKini - 1) },
    { label: '12 bulan terakhir', rentang: duaBelasBulanTerakhir },
  ];

  const toggleCabang = (kode) => {
    if (cabangDipilih.includes(kode)) {
      onCabang(cabangDipilih.filter((k) => k !== kode));
    } else {
      onCabang([...cabangDipilih, kode]);
    }
  };

  const rentangValid = dari && sampai && dari < sampai;

  return (
    <div className="bg-surface-card border border-hairline rounded-lg p-3 sm:p-4 shadow-kartu space-y-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] font-mono text-muted uppercase tracking-wider mr-1 flex items-center gap-1">
          <Layers size={12} className="text-primary" />
          Divisi:
        </span>
        {OPSI_DIVISI.map((o) => (
          <button
            key={o.id}
            type="button"
            onClick={() => onDivisi(o.id)}
            aria-pressed={divisi === o.id}
            className={`px-2.5 py-1 rounded-full text-xs font-medium border transition-colors cursor-pointer ${
              divisi === o.id
                ? 'bg-primary/10 text-primary border-primary/40'
                : 'bg-canvas border-hairline text-body hover:text-ink hover:border-primary/40'
            }`}
          >
            {o.label}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] font-mono text-muted uppercase tracking-wider mr-1 flex items-center gap-1">
          <CalendarDays size={12} className="text-primary" />
          Periode:
        </span>
        {preset.map((p) => (
          <button
            key={p.label}
            type="button"
            onClick={() => {
              const r = p.rentang();
              onDari(r.dari);
              onSampai(r.sampai);
            }}
            className="px-2.5 py-1 rounded-full text-xs font-medium bg-canvas border border-hairline text-body hover:text-ink hover:border-primary/40 transition-colors cursor-pointer"
          >
            {p.label}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-end gap-2.5">
        <label className="flex flex-col gap-1 text-xs font-medium text-body">
          Dari
          <input
            type="date"
            value={dari}
            onChange={(e) => onDari(e.target.value)}
            className="h-9 px-2.5 rounded-md bg-canvas border border-hairline text-ink text-sm font-sans focus:outline-none focus:border-primary focus:ring-3 focus:ring-primary/15"
          />
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-body">
          Sampai
          <input
            type="date"
            value={sampai}
            onChange={(e) => onSampai(e.target.value)}
            className="h-9 px-2.5 rounded-md bg-canvas border border-hairline text-ink text-sm font-sans focus:outline-none focus:border-primary focus:ring-3 focus:ring-primary/15"
          />
        </label>
        <button
          type="button"
          onClick={onTerapkan}
          disabled={memuat || !rentangValid}
          className="h-9 px-4 rounded-md bg-primary hover:bg-primary-active text-on-primary text-sm font-medium transition-colors disabled:bg-primary-disabled disabled:text-muted disabled:cursor-not-allowed cursor-pointer shadow-kartu"
        >
          {memuat ? 'Memuat…' : 'Terapkan'}
        </button>
        <span className="text-[11px] text-muted-soft pb-2">
          Tanggal akhir eksklusif (data s.d. sehari sebelumnya)
        </span>
      </div>

      {opsiCabang.length > 1 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-hairline/60">
          <span className="text-[11px] font-mono text-muted uppercase tracking-wider mr-1 flex items-center gap-1 mt-2">
            <Building2 size={12} className="text-primary" />
            Cabang:
          </span>
          <button
            type="button"
            onClick={() => onCabang([])}
            title="Semua cabang"
            className="mt-2 inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-canvas border border-hairline text-body hover:text-ink hover:border-primary/40 transition-colors cursor-pointer"
          >
            <RotateCcw size={11} />
            Semua
          </button>
          {opsiCabang.map((c) => {
            const aktif = cabangDipilih.includes(c.kode);
            return (
              <button
                key={c.kode}
                type="button"
                onClick={() => toggleCabang(c.kode)}
                aria-pressed={aktif}
                title={c.nama}
                className={`mt-2 px-2.5 py-1 rounded-full text-xs font-medium border transition-colors cursor-pointer ${
                  aktif
                    ? 'bg-primary/10 text-primary border-primary/40'
                    : 'bg-canvas border-hairline text-body hover:text-ink hover:border-primary/40'
                }`}
              >
                {c.nama}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
