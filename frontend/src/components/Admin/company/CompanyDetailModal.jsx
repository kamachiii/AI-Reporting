import { X, Building2, CheckCircle, XCircle, MinusCircle } from 'lucide-react';

import ModalFrame from '../common/ModalFrame';
import useTerakhir from '../../../hooks/useTerakhir';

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
 * Modal detail informasi perusahaan: identitas + ringkasan cabang
 * di bawahnya (termasuk status koneksi DB tiap cabang).
 * Semua data dari props (frontend sudah memilikinya via useCompanyBranchData).
 */
export default function CompanyDetailModal({ isOpen, onClose, company, branches, connectionStatus }) {
  // Modal selalu ter-mount demi animasi keluar, jadi data terakhir ditahan
  // sendiri: pemanggil mengosongkan `company` begitu modal ditutup.
  const data = useTerakhir(company);
  if (!data) return null;

  const companyBranches = branches.filter(b => b.company_code === data.code);
  const activeCount = companyBranches.filter(b => b.is_active).length;
  const availableCount = data.is_active ? activeCount : 0;
  const connectedCount = companyBranches.filter(b => connectionStatus[b.code] === 'connected').length;

  return (
    <ModalFrame
      open={isOpen}
      onClose={onClose}
      labelId="detail-perusahaan-judul"
      panelClassName="max-w-md"
    >
      <div className="relative max-h-[85dvh] overflow-y-auto rounded-xl border border-hairline bg-surface shadow-xl">
        <button type="button" onClick={onClose} aria-label="Tutup detail perusahaan" title="Tutup" className="absolute right-3 top-3 inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
          <X size={20} aria-hidden="true" />
        </button>

        {/* Header */}
        <div className="p-6 pb-4 flex items-start gap-3">
          <span className="w-10 h-10 rounded-full bg-primary/10 text-primary flex items-center justify-center shrink-0">
            <Building2 size={20} />
          </span>
          <div className="min-w-0 flex-1 pr-8">
            <h3 className="break-words font-serif text-lg text-ink leading-snug [overflow-wrap:anywhere]">{data.name}</h3>
            <span className="text-xs text-muted">Kode: {data.code}</span>
          </div>
        </div>

        {/* Identitas */}
        <div className="px-6">
          <DetailRow label="Status">
            {data.is_active
              ? <span className="inline-flex items-center gap-1.5 text-success font-medium"><span className="w-1.5 h-1.5 rounded-full bg-success" /> Aktif</span>
              : <span className="inline-flex items-center gap-1.5 text-error font-medium"><span className="w-1.5 h-1.5 rounded-full bg-error" /> Nonaktif</span>}
          </DetailRow>
          <DetailRow label="Alamat">{data.address || '-'}</DetailRow>
          <DetailRow label="Cabang dapat diakses">{availableCount} dari {companyBranches.length}</DetailRow>
          <DetailRow label="Tes koneksi berhasil">{connectedCount} dari {companyBranches.length}</DetailRow>
        </div>

        {/* Daftar cabang */}
        <div className="p-6 pt-4">
          <p className="text-xs font-medium text-muted uppercase tracking-wide mb-2">Cabang</p>
          {companyBranches.length === 0 ? (
            <p className="text-sm text-muted italic">Belum ada cabang terdaftar.</p>
          ) : (
            <ul className="space-y-1.5">
              {companyBranches.map((b) => {
                const st = connectionStatus[b.code];
                return (
                  <li key={b.code} className="flex min-w-0 items-start justify-between gap-3 text-sm bg-surface-soft rounded-md px-3 py-2">
                    <span className="min-w-0 flex-1 break-words text-body [overflow-wrap:anywhere]"><strong className="text-ink">{b.code}</strong> · {b.name}</span>
                    {st === 'connected' ? (
                      <CheckCircle size={15} className="text-success shrink-0" />
                    ) : st === 'checking' ? (
                      <MinusCircle size={15} className="text-muted shrink-0" />
                    ) : (
                      <XCircle size={15} className="text-hairline text-muted shrink-0 opacity-50" />
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </ModalFrame>
  );
}
