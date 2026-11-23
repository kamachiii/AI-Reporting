import { Check, Database } from 'lucide-react';
import WorkspaceModal from './WorkspaceModal';
import { kelompokCabangChat } from '../../utils/cabangChat';

// Pemilih cabang = pemilih database tenant yang ditanya chat. Satu baris per
// cabang, dikelompokkan per perusahaan; cabang tanpa koneksi aktif tidak bisa
// dipilih karena server pasti menolaknya.
export default function BranchPickerModal({ open, onClose, kodeTersedia, cabangServer, aktif, onPilih }) {
  const grup = kelompokCabangChat(kodeTersedia, cabangServer);
  return (
    <WorkspaceModal open={open} onClose={onClose} title="Pilih sumber data" compact narrow
      subtitle="Setiap cabang terhubung ke database masing-masing. Pertanyaan berikutnya dijawab dari cabang yang dipilih."
      contentClassName="px-5 py-4 sm:px-8 space-y-5">
      {grup.map(g => (
        <section key={g.company_code || '-'} aria-label={g.company_name || 'Cabang'}>
          {g.company_name && <h3 className="mb-2 text-xs font-medium text-muted">{g.company_name}</h3>}
          <ul className="space-y-1.5">
            {g.cabang.map(c => {
              const dipilih = c.code === aktif;
              const mati = c.connected === false;
              return (
                <li key={c.code}>
                  <button type="button" disabled={mati} aria-pressed={dipilih}
                    onClick={() => { onPilih(c.code); onClose(); }}
                    className={`flex min-h-12 w-full items-center gap-3 rounded-lg border px-3 py-2.5 text-left transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-55 ${
                      dipilih ? 'border-primary/50 bg-primary/5' : 'border-hairline bg-surface-card hover:border-primary/40'}`}>
                    <Database size={16} aria-hidden="true" className={dipilih ? 'shrink-0 text-primary' : 'shrink-0 text-muted'} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium text-ink">{c.name || c.code}</span>
                      <span className="block truncate text-xs text-muted">
                        {[c.name && c.name !== c.code ? c.code : null, c.source_engine, mati ? 'belum terhubung' : null].filter(Boolean).join(' · ')}
                      </span>
                    </span>
                    {dipilih && <Check size={16} aria-label="Sedang dipakai" className="shrink-0 text-primary" />}
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </WorkspaceModal>
  );
}
