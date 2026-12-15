import PenugasanPerusahaanUser from './PenugasanPerusahaanUser';

// Bagian "Role per perusahaan" di modal pengguna: tombol tambah, role yang sama untuk semua, daftar penugasan.
// Props: idPrefix, user, form, branches, activeCompanies, selectableRoles, allCompanyRole, setAllCompanyRole,
// onTambah, onSamakan(role), setCompanyRole, toggleCompanyBranch, onHapus(index).
export default function BagianRolePerusahaanUser({
  idPrefix, user, form, branches, activeCompanies, selectableRoles, allCompanyRole, setAllCompanyRole,
  onTambah, onSamakan, setCompanyRole, toggleCompanyBranch, onHapus,
}) {
  return (
    <section aria-labelledby={`${idPrefix}-company-roles-title`} className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h4 id={`${idPrefix}-company-roles-title`} className="text-sm font-semibold text-ink">Role per perusahaan</h4>
          <p className="mt-1 text-xs leading-relaxed text-muted">Setiap perusahaan memakai role dan cakupan cabangnya sendiri.</p>
        </div>
        <button type="button" onClick={onTambah} disabled={form.company_roles.length >= activeCompanies.length}
          className="min-h-11 rounded-md border border-hairline px-3 text-sm hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
          Tambah perusahaan
        </button>
      </div>
      {activeCompanies.length > 1 && (
        <div className="flex flex-col gap-2 rounded-md bg-surface-soft p-3 sm:flex-row sm:items-end">
          <div className="min-w-0 flex-1">
            <label htmlFor={`${idPrefix}-all-role`} className="block text-xs font-medium text-ink">Role yang sama untuk semua perusahaan</label>
            <select id={`${idPrefix}-all-role`} value={allCompanyRole}
              onChange={event => setAllCompanyRole(event.target.value)}
              className="mt-1 min-h-11 w-full rounded-md border border-hairline bg-surface px-2.5 text-sm focus-visible:ring-2 focus-visible:ring-primary/40">
              {selectableRoles.map(item => <option key={item.role} value={item.role}>{item.label || item.role}</option>)}
            </select>
          </div>
          <button type="button" onClick={() => onSamakan(allCompanyRole)}
            className="min-h-11 rounded-md bg-primary px-3 text-sm font-medium text-on-primary hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40">
            Terapkan ke semua
          </button>
        </div>
      )}
      {activeCompanies.length === 0 && <p className="text-sm text-muted">Belum ada perusahaan aktif untuk diberi akses.</p>}
      {form.company_roles.map((assignment, index) => (
        <PenugasanPerusahaanUser
          key={`${assignment.company_code}-${index}`}
          assignment={assignment} index={index} form={form} activeCompanies={activeCompanies}
          selectableRoles={selectableRoles} branches={branches} setCompanyRole={setCompanyRole}
          toggleCompanyBranch={toggleCompanyBranch} onHapus={onHapus}
        />
      ))}
      {!user?.company_roles_configured && user && (
        <p role="note" className="text-xs leading-relaxed text-muted">Menyimpan konfigurasi ini mengganti cakupan role/cabang lama untuk akun ini. Tidak ada penugasan lama yang dipindahkan otomatis.</p>
      )}
    </section>
  );
}
