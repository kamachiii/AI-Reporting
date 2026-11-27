import { kelasNada } from '../../../utils/evaluasi';

// Status kesehatan ditulis dengan kata, bukan hanya warna, supaya terbaca tanpa membedakan warna.
export function LabelKesehatan({ kesehatan }) {
  return (
    <span
      title={kesehatan.arti}
      className={`inline-block rounded-md border px-2 py-0.5 text-xs font-medium ${kelasNada(kesehatan.nada)}`}
    >
      {kesehatan.label}
    </span>
  );
}

// Angka lulus tetap tampil, tetapi dicoret bila run tidak boleh dibaca sebagai akurasi, agar
// 24% dari run yang tercemar tidak dibandingkan dengan 80% dari run bersih.
export function SelAkurasi({ ringkas }) {
  const redam = ringkas.dipercaya === false;
  return (
    <span className={redam ? 'text-muted line-through decoration-muted/60' : 'text-ink'}>
      <span className="font-mono tabular-nums">{ringkas.teksLulus}</span>
      {ringkas.persen !== null && (
        <span className="ml-2 font-mono text-xs tabular-nums text-muted">{ringkas.persen}%</span>
      )}
    </span>
  );
}
