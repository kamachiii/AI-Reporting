import { cabangAktifSemua, peranModeLama } from '../../../utils/userForm';

// Mode lama modal pengguna: satu role dan satu daftar cabang untuk seluruh akun, plus tombol pindah ke
// "role per perusahaan". Props: idPrefix, user, form, branches, roles, setField, toggleBranch, onPakaiPerPerusahaan.
export default function BagianRoleLamaUser({ idPrefix, user, form, branches, roles, setField, toggleBranch, onPakaiPerPerusahaan }) {
  return (
    <section className="space-y-3">
      <div>
        <label htmlFor={`${idPrefix}-role`} className="block text-sm font-medium text-ink mb-2">Role lama untuk seluruh akun</label>
        <select id={`${idPrefix}-role`} value={form.role} onChange={event => setField('role', event.target.value)}
          className="min-h-11 w-full rounded-md border border-hairline bg-surface px-2.5 text-sm focus-visible:ring-2 focus-visible:ring-primary/40">
          {peranModeLama(roles, user).map(item => <option key={item.role} value={item.role}>{item.label || item.role}</option>)}
        </select>
      </div>
      <div>
        <p className="mb-2 text-sm font-medium text-ink">Cabang lama</p>
        <div className="grid max-h-48 gap-1 overflow-y-auto sm:grid-cols-2">
          {cabangAktifSemua(branches).map(branch => <label key={branch.code} className="flex min-h-11 min-w-0 items-center gap-2 rounded-md px-2 text-sm hover:bg-surface-soft focus-within:ring-2 focus-within:ring-primary/40">
            <input type="checkbox" checked={form.branch_codes.includes(branch.code)} onChange={() => toggleBranch(branch.code)} className="h-4 w-4 shrink-0 accent-primary" />
            <span className="shrink-0">{branch.code}</span><span className="min-w-0 truncate text-xs text-muted">{branch.name}</span>
          </label>)}
        </div>
      </div>
      <button type="button" onClick={onPakaiPerPerusahaan}
        className="min-h-11 rounded-md border border-hairline px-3 text-sm font-medium hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40">
        Atur role per perusahaan
      </button>
    </section>
  );
}
