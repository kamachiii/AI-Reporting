import { motion } from 'framer-motion';
import { X, CheckCircle, XCircle } from 'lucide-react';

/** Baris label:nilai untuk modal detail (didefinisikan di luar render). */
function DetailRow({ label, children }) {
  return (
    <div className="grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)] items-start gap-x-3 py-2 border-b border-hairline last:border-b-0 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-x-4">
      <span className="min-w-0 text-xs text-muted break-words">{label}</span>
      <span className="min-w-0 text-sm text-body sm:text-right [overflow-wrap:anywhere]">{children}</span>
    </div>
  );
}

/**
 * Modal detail informasi cabang: identitas + status koneksi database.
 * Data dari props (sudah tersedia di useCompanyBranchData).
 */
export default function BranchDetailModal({ isOpen, onClose, branch, companyName, companyActive = true, tenantData, connectionStatus }) {
  if (!isOpen || !branch) return null;

  const tenant = tenantData[branch.code];
  const st = connectionStatus[branch.code];

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <motion.div
        initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
        transition={{ type: 'spring', damping: 20, stiffness: 300 }}
        className="bg-white rounded-xl max-w-md w-full shadow-xl border border-hairline relative max-h-[85dvh] overflow-y-auto"
      >
        <button type="button" onClick={onClose} aria-label="Tutup detail cabang" title="Tutup" className="absolute right-3 top-3 inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
          <X size={20} aria-hidden="true" />
        </button>

        {/* Header */}
        <div className="min-w-0 p-6 pb-4 pr-14">
          <h3 className="break-words font-serif text-lg text-ink leading-snug [overflow-wrap:anywhere]">{branch.name}</h3>
          <span className="text-xs text-muted">Kode: {branch.code}</span>
        </div>

        <div className="px-6 pb-6">
          <DetailRow label="Perusahaan">{companyName || branch.company_code}</DetailRow>
          <DetailRow label="Akses Cabang">
            {!companyActive ? (
              <span className="text-muted">Dijeda oleh perusahaan induk</span>
            ) : branch.is_active ? (
              <span className="inline-flex items-center gap-1.5 text-success font-medium"><span className="w-1.5 h-1.5 rounded-full bg-success" /> Aktif</span>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-error font-medium"><span className="w-1.5 h-1.5 rounded-full bg-error" /> Nonaktif</span>
            )}
          </DetailRow>
          <DetailRow label="Alamat">{branch.address || '-'}</DetailRow>

          <p className="text-xs font-medium text-muted uppercase tracking-wide mt-5 mb-1">Database (Tenant)</p>

          {tenant ? (
            <>
              <DetailRow label="Status Koneksi">
                {st === 'connected' ? (
                  <span className="inline-flex items-center gap-1.5 text-success font-medium"><CheckCircle size={14} /> Connected</span>
                ) : st === 'checking' ? (
                  <span className="text-muted italic">Memeriksa…</span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-error font-medium"><XCircle size={14} /> Disconnected</span>
                )}
              </DetailRow>
              <DetailRow label="Host">{tenant.db_host}</DetailRow>
              <DetailRow label="Port">{tenant.db_port}</DetailRow>
              <DetailRow label="Nama Database">{tenant.db_name || '-'}</DetailRow>
              <DetailRow label="Username DB">{tenant.db_username || '-'}</DetailRow>
            </>
          ) : (
            <p className="text-sm text-muted italic mt-2">
              Belum ada database yang dihubungkan ke cabang ini.
            </p>
          )}
        </div>
      </motion.div>
    </div>
  );
}
