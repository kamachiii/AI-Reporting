// Satu bentuk kartu angka ringkasan untuk Dashboard, Kuota, dan Evaluasi.
// nilai boleh berupa teks atau elemen (mis. label kesehatan).
export default function KartuAngka({ label, nilai, catatan, nada = 'netral', judul }) {
  return (
    <section className={`min-w-0 rounded-xl border bg-surface px-5 py-4 ${nada === 'awas' ? 'border-warning/50' : 'border-hairline'}`}>
      <p className="text-xs text-muted">{label}</p>
      <div title={judul} className="mt-2 min-h-7 break-words font-mono text-xl tracking-tight tabular-nums text-ink">{nilai}</div>
      {catatan && <p className="mt-1.5 text-[11px] leading-relaxed text-muted text-pretty">{catatan}</p>}
    </section>
  );
}
