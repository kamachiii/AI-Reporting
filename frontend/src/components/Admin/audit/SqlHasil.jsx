import {sqlRowView} from '../../../utils/auditLog';

const NADA={ok:'border-accent-teal/20 bg-accent-teal/5 text-accent-teal',ditolak:'border-caution-600/20 bg-caution-50 text-caution-800',gagal:'border-danger-700/15 bg-danger-50 text-danger-700',netral:'border-hairline bg-canvas text-muted'};
export const Kosong=({teks='Belum tercatat'})=><span className="font-normal text-muted" title={teks}><span aria-hidden="true">—</span><span className="sr-only">{teks}</span></span>;

// Lencana hasil percobaan SQL (Lolos / Ditolak gerbang / Gagal eksekusi); nilai tak dikenal tampil mentah.
export default function SqlHasil({row}) {
  const {hasil}=sqlRowView(row);
  return hasil.label ? <span className={`inline-flex items-center whitespace-nowrap rounded-md border px-2 py-1 text-[10px] font-medium ${NADA[hasil.nada]}`}>{hasil.label}</span> : <Kosong/>;
}
