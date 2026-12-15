const NADA = {
  ok: 'border-accent-teal/20 bg-accent-teal/5 text-accent-teal',
  bad: 'border-danger-700/15 bg-danger-50 text-danger-700',
  netral: 'border-hairline bg-canvas text-muted',
};

// Lencana status di tabel admin; nadanya sama dengan lencana hasil di halaman Log.
export default function LencanaStatus({ tone = 'netral', title, children }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium ${NADA[tone] || NADA.netral}`}>
      {children}
    </span>
  );
}
