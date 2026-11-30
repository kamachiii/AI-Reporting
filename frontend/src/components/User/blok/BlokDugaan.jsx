import { HelpCircle } from 'lucide-react';

/** Dugaan sebab di luar data: dibedakan jelas dari temuan agar tidak dibaca sebagai fakta. */
export default function BlokDugaan({ blok }) {
  return (
    <section aria-labelledby={`blok-${blok.id}`} className="rounded-xl border border-dashed border-hairline bg-canvas p-4 sm:p-5">
      <h3 id={`blok-${blok.id}`} className="flex items-center gap-2 font-serif text-base leading-snug text-ink">
        <HelpCircle size={16} aria-hidden="true" className="text-muted" />{blok.title}
      </h3>
      <ul className="mt-2.5 list-disc space-y-1.5 pl-5 text-sm italic text-muted marker:text-muted-soft">
        {blok.items.map((teks, i) => <li key={i} className="text-pretty">{teks}</li>)}
      </ul>
      <p className="mt-3 text-xs text-muted">Kemungkinan saja. Belum ada hasil query yang membuktikannya; perlu dikonfirmasi ke pihak terkait.</p>
    </section>
  );
}
