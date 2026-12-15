import { Building2 } from 'lucide-react';
import PemilihData from '../common/PemilihData';
import { cabangPerusahaan, perusahaanDipakaiLain, pilihanPerusahaanPenugasan } from '../../../utils/userForm';

// Satu penugasan role di satu perusahaan: pemilih perusahaan, role, cabang yang boleh diakses, tombol hapus.
// Props: assignment, index, form (untuk penugasan lain), activeCompanies, selectableRoles, branches,
// setCompanyRole(index, patch), toggleCompanyBranch(index, kode), onHapus(index).
export default function PenugasanPerusahaanUser({ assignment, index, form, activeCompanies, selectableRoles, branches, setCompanyRole, toggleCompanyBranch, onHapus }) {
  const company = activeCompanies.find(item => item.code === assignment.company_code);
  const roleInfo = selectableRoles.find(item => item.role === assignment.role);
  const companyBranches = cabangPerusahaan(branches, assignment.company_code);
  const assignedCompanies = perusahaanDipakaiLain(form.company_roles, index);
  return (
    <fieldset className="min-w-0 space-y-3 rounded-md border border-hairline p-3">
      <legend className="sr-only">Penugasan role perusahaan {company?.name || assignment.company_code}</legend>
      <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
        <div className="min-w-0 text-xs font-medium text-body">
          <span className="block">Perusahaan</span>
          <PemilihData
            label="Perusahaan"
            judul="Pilih perusahaan"
            nilai={assignment.company_code}
            cadangan={company ? `${company.name} (${company.code})` : 'Pilih perusahaan'}
            ikon={Building2}
            pilihan={pilihanPerusahaanPenugasan(company, activeCompanies, assignedCompanies, assignment.company_code)}
            onPilih={(nilai) => setCompanyRole(index, { company_code: nilai, branch_codes: [] })}
            cariPlaceholder="Cari nama atau kode perusahaan"
            kelasTombol="mt-1 min-h-11 w-full font-normal"
          />
        </div>
        <label className="min-w-0 text-xs font-medium text-body">
          Role
          <select value={assignment.role} onChange={event => setCompanyRole(index, { role: event.target.value, branch_codes: [] })}
            className="mt-1 min-h-11 w-full rounded-md border border-hairline bg-surface px-2.5 text-sm text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
            {selectableRoles.map(item => <option key={item.role} value={item.role}>{item.label || item.role}</option>)}
          </select>
        </label>
        <button type="button" onClick={() => onHapus(index)}
          aria-label={`Hapus role perusahaan ${company?.name || assignment.company_code}`}
          className="min-h-11 min-w-11 self-end rounded-md text-muted hover:bg-surface-soft hover:text-error focus-visible:ring-2 focus-visible:ring-primary/40">Hapus</button>
      </div>
      {assignment.role === 'user' && <p role="note" className="text-xs leading-relaxed text-warning">Role User tidak membatasi tabel atau kolom. Cakupan hanya dibatasi oleh cabang yang dipilih.</p>}
      {roleInfo?.allowed_branches_mode === 'all' ? (
        <p className="text-xs leading-relaxed text-body">Role ini mencakup semua cabang aktif di perusahaan tersebut.</p>
      ) : (
        <div>
          <p className="mb-1.5 text-xs font-medium text-body">Cabang yang boleh diakses</p>
          {companyBranches.length === 0 ? <p className="text-xs text-muted">Tidak ada cabang aktif di perusahaan ini. Akses belum diberikan.</p> : (
            <div className="grid max-h-40 gap-1 overflow-y-auto sm:grid-cols-2">
              {companyBranches.map(branch => <label key={branch.code} className="flex min-h-11 min-w-0 items-center gap-2 rounded-md px-2 text-xs hover:bg-surface-soft focus-within:ring-2 focus-within:ring-primary/40">
                <input type="checkbox" checked={(assignment.branch_codes || []).includes(branch.code)} onChange={() => toggleCompanyBranch(index, branch.code)} className="h-4 w-4 shrink-0 accent-primary" />
                <span className="shrink-0">{branch.code}</span><span className="min-w-0 truncate text-muted">{branch.name}</span>
              </label>)}
            </div>
          )}
          {companyBranches.length > 0 && !(assignment.branch_codes || []).length && <p className="mt-1 text-xs text-warning">Belum ada cabang dipilih, jadi role ini belum memberi akses chat.</p>}
        </div>
      )}
    </fieldset>
  );
}
