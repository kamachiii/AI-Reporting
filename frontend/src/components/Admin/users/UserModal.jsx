import { useEffect, useId, useRef, useState } from 'react';
import { X, Loader2, Eye, EyeOff, Building2 } from 'lucide-react';

import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';
import useTerakhir from '../../../hooks/useTerakhir';

export default function UserModal({ isOpen, onClose, onSave, user, branches, roles = [], companies = [], isSaving }) {
  const isEditMode = !!user;
  const idPrefix = useId();
  const dialogRef = useRef(null);
  const closeButtonRef = useRef(null);
  const usernameRef = useRef(null);
  const emailRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return undefined;
    const returnFocus = document.activeElement;
    const initialFocus = isEditMode ? emailRef.current : usernameRef.current;
    (initialFocus || closeButtonRef.current)?.focus({ preventScroll: true });
    return () => {
      if (returnFocus?.isConnected) returnFocus.focus({ preventScroll: true });
    };
  }, [isOpen, isEditMode]);

  const trapDialogTab = (event) => {
    if (event.key !== 'Tab') return;
    // Pemilih data dirender lewat portal di luar dialog ini, tetapi keydown-nya
    // tetap merambat lewat pohon React. Jangan tarik fokus keluar dari pemilih.
    if (!dialogRef.current?.contains(event.target)) return;
    const focusable = Array.from(dialogRef.current?.querySelectorAll(
      'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
    ) || []).filter(element => element.getClientRects().length > 0);
    if (!focusable.length) {
      event.preventDefault();
      return;
    }
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && (document.activeElement === first || !dialogRef.current?.contains(document.activeElement))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (document.activeElement === last || !dialogRef.current?.contains(document.activeElement))) {
      event.preventDefault();
      first.focus();
    }
  };

  const [prevUser, setPrevUser] = useState(user);
  const [form, setForm] = useState(() => ({
    username: user?.username || '',
    email: user?.email || '',
    password: '',
    role: user?.role || 'user',
    branch_codes: user?.branches || [],
    company_roles: user?.company_roles || [],
    company_roles_configured: user ? !!user.company_roles_configured : true,
  }));
  const [showPass, setShowPass] = useState(false);
  const [confirmError, setConfirmError] = useState('');
  const [allCompanyRole, setAllCompanyRole] = useState(user?.company_roles?.[0]?.role || 'user');

  if (prevUser !== user) {
    setPrevUser(user);
    setForm(user ? {
      username: user.username || '',
      email: user.email || '',
      password: '',
      role: user.role || 'user',
      branch_codes: user.branches || [],
      company_roles: user.company_roles || [],
      company_roles_configured: !!user.company_roles_configured,
    } : {
      username: '',
      email: '',
      password: '',
      role: 'user',
      branch_codes: [],
      company_roles: [],
      company_roles_configured: true,
    });
    setShowPass(false);
    setConfirmError('');
    setAllCompanyRole(user?.company_roles?.[0]?.role || 'user');
  }

  // `user` dikosongkan pemanggil saat modal ditutup; simpan yang terakhir agar
  // judul tidak berganti menjadi "Tambah User Baru" selagi memudar.
  const tampil = useTerakhir(user);

  const activeCompanies = companies.filter(company => company.is_active);
  const selectableRoles = [
    { role: 'user', label: 'User, tanpa pembatasan tabel/kolom', allowed_branches_mode: 'own' },
    ...roles.filter(item => item.role !== 'admin' && (!item.requires_source_mapping
      || item.mapped_source_count > 0 || item.role === user?.role)),
  ].filter((item, index, all) => all.findIndex(entry => entry.role === item.role) === index);
  const addCompanyRole = () => {
    const assigned = new Set(form.company_roles.map(item => item.company_code));
    const company = activeCompanies.find(item => !assigned.has(item.code));
    if (!company) return;
    setForm(prev => ({
      ...prev,
      company_roles: [...prev.company_roles, { company_code: company.code, role: 'user', branch_codes: [] }],
    }));
  };
  const setCompanyRole = (index, patch) => {
    setForm(prev => ({
      ...prev,
      company_roles: prev.company_roles.map((assignment, itemIndex) =>
        itemIndex === index ? { ...assignment, ...patch } : assignment),
    }));
  };
  const toggleCompanyBranch = (index, code) => {
    const assignment = form.company_roles[index];
    const branchCodes = assignment.branch_codes || [];
    setCompanyRole(index, {
      branch_codes: branchCodes.includes(code)
        ? branchCodes.filter(item => item !== code)
        : [...branchCodes, code],
    });
  };
  const setSameRoleForAll = (role) => {
    setForm(prev => ({
      ...prev,
      company_roles: activeCompanies.map(company => {
        const current = prev.company_roles.find(item => item.company_code === company.code);
        return { company_code: company.code, role, branch_codes: current?.branch_codes || [] };
      }),
    }));
  };

  const toggleBranch = (code) => {
    setForm((prev) => ({
      ...prev,
      branch_codes: prev.branch_codes.includes(code)
        ? prev.branch_codes.filter((c) => c !== code)
        : [...prev.branch_codes, code],
    }));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!isEditMode && form.username.trim().length < 3) {
      setConfirmError('Username minimal 3 karakter.');
      return;
    }
    if (!isEditMode && form.password.length < 8) {
      setConfirmError('Password minimal 8 karakter.');
      return;
    }
    if (form.company_roles_configured && form.company_roles.length === 0) {
      setConfirmError('Tambahkan minimal satu perusahaan dan role untuk akun ini.');
      return;
    }
    setConfirmError('');
    const payload = {
      username: form.username.trim(),
      email: form.email.trim() || null,
      // Company-scoped assignments use a neutral legacy role; admin remains system-only.
      role: form.company_roles_configured ? 'user' : form.role,
      branch_codes: form.company_roles_configured ? [] : (form.role === 'admin' ? [] : form.branch_codes),
      company_roles: form.company_roles_configured ? form.company_roles : undefined,
    };
    if (!isEditMode || form.password) payload.password = form.password;
    onSave(payload);
  };

  return (
    <ModalFrame
      open={isOpen}
      onClose={onClose}
      sibuk={isSaving}
      labelId={`${idPrefix}-title`}
      panelClassName="max-w-lg"
    >
      <div
        ref={dialogRef}
        onKeyDown={trapDialogTab}
        className="relative max-h-[90vh] overflow-y-auto rounded-xl border border-hairline bg-surface p-6 shadow-xl"
      >
        <button ref={closeButtonRef} type="button" aria-label="Tutup" title="Tutup" onClick={onClose} disabled={isSaving} className="absolute right-4 top-4 inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
          <X size={20} aria-hidden="true" />
        </button>
        <h3 id={`${idPrefix}-title`} className="font-serif text-lg text-ink mb-4 pr-12">
          {isEditMode ? `Edit User - ${tampil?.username || ''}` : 'Tambah User Baru'}
        </h3>

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Username */}
          <div>
            <label htmlFor={`${idPrefix}-username`} className="block text-sm font-medium text-ink mb-1">Username</label>
            <input
              ref={usernameRef}
              id={`${idPrefix}-username`}
              type="text" value={form.username} autoComplete="username"
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              disabled={isEditMode}
              required minLength={3}
              className="min-h-11 w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus-visible:ring-2 focus-visible:ring-primary/40 disabled:bg-surface-soft disabled:text-muted"
              placeholder="cth: budi_jkt"
            />
            {isEditMode && <p className="text-xs text-muted mt-1">Username tidak dapat diubah.</p>}
          </div>

          {/* Email */}
          <div>
            <label htmlFor={`${idPrefix}-email`} className="block text-sm font-medium text-ink mb-1">Email <span className="text-muted font-normal">(opsional)</span></label>
            <input
              ref={emailRef}
              id={`${idPrefix}-email`}
              type="email" value={form.email} autoComplete="email"
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="min-h-11 w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus-visible:ring-2 focus-visible:ring-primary/40"
              placeholder="nama@perusahaan.com"
            />
          </div>

          {/* Password */}
          <div>
            <label htmlFor={`${idPrefix}-password`} className="block text-sm font-medium text-ink mb-1">
              Password {isEditMode && <span className="text-muted font-normal">(kosongkan jika tidak diubah)</span>}
            </label>
            <div className="relative">
              <input
                id={`${idPrefix}-password`}
                type={showPass ? 'text' : 'password'} value={form.password} autoComplete="new-password"
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                required={!isEditMode} minLength={8}
                className="min-h-11 w-full px-3 py-2 border border-hairline rounded-md bg-canvas pr-12 focus-visible:ring-2 focus-visible:ring-primary/40"
                placeholder="••••••••"
              />
              <button type="button" onClick={() => setShowPass(!showPass)}
                aria-label={showPass ? 'Sembunyikan password' : 'Tampilkan password'}
                title={showPass ? 'Sembunyikan password' : 'Tampilkan password'}
                className="absolute right-1 top-1/2 -translate-y-1/2 inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
                {showPass ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
              </button>
            </div>
          </div>

          <label className="flex min-h-11 items-center gap-2 rounded-md border border-hairline px-3 text-sm">
            <input
              type="checkbox"
              checked={form.role === 'admin'}
              onChange={(event) => setForm(prev => ({
                ...prev,
                role: event.target.checked ? 'admin' : 'user',
                company_roles_configured: !event.target.checked,
                company_roles: event.target.checked ? [] : prev.company_roles,
                branch_codes: [],
              }))}
              className="h-4 w-4 accent-primary"
            />
            <span>Administrator sistem, tanpa akses chat</span>
          </label>

          {form.role === 'admin' ? (
            <p className="rounded-md border border-hairline bg-surface-soft p-3 text-sm text-body">
              Akun ini hanya mengelola sistem. Role perusahaan dan cabang tidak berlaku.
            </p>
          ) : form.company_roles_configured ? (
            <section aria-labelledby={`${idPrefix}-company-roles-title`} className="space-y-3">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h4 id={`${idPrefix}-company-roles-title`} className="text-sm font-semibold text-ink">Role per perusahaan</h4>
                  <p className="mt-1 text-xs leading-relaxed text-muted">Setiap perusahaan memakai role dan cakupan cabangnya sendiri.</p>
                </div>
                <button type="button" onClick={addCompanyRole} disabled={form.company_roles.length >= activeCompanies.length}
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
                  <button type="button" onClick={() => setSameRoleForAll(allCompanyRole)}
                    className="min-h-11 rounded-md bg-primary px-3 text-sm font-medium text-on-primary hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40">
                    Terapkan ke semua
                  </button>
                </div>
              )}
              {activeCompanies.length === 0 && <p className="text-sm text-muted">Belum ada perusahaan aktif untuk diberi akses.</p>}
              {form.company_roles.map((assignment, index) => {
                const company = activeCompanies.find(item => item.code === assignment.company_code);
                const roleInfo = selectableRoles.find(item => item.role === assignment.role);
                const companyBranches = branches.filter(branch => branch.company_code === assignment.company_code && branch.is_active && branch.company_active);
                const assignedCompanies = new Set(form.company_roles.filter((_, itemIndex) => itemIndex !== index).map(item => item.company_code));
                return (
                  <fieldset key={`${assignment.company_code}-${index}`} className="min-w-0 space-y-3 rounded-md border border-hairline p-3">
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
                          pilihan={[
                            ...(company ? [{ value: company.code, label: company.name, hint: company.code }] : []),
                            ...activeCompanies
                              .filter(item => !assignedCompanies.has(item.code) && item.code !== assignment.company_code)
                              .map(item => ({ value: item.code, label: item.name, hint: item.code })),
                          ]}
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
                      <button type="button" onClick={() => setForm(prev => ({ ...prev, company_roles: prev.company_roles.filter((_, itemIndex) => itemIndex !== index) }))}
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
              })}
              {!user?.company_roles_configured && user && (
                <p role="note" className="text-xs leading-relaxed text-muted">Menyimpan konfigurasi ini mengganti cakupan role/cabang lama untuk akun ini. Tidak ada penugasan lama yang dipindahkan otomatis.</p>
              )}
            </section>
          ) : (
            <section className="space-y-3">
              <div>
                <label htmlFor={`${idPrefix}-role`} className="block text-sm font-medium text-ink mb-2">Role lama untuk seluruh akun</label>
                <select id={`${idPrefix}-role`} value={form.role} onChange={event => setForm({ ...form, role: event.target.value })}
                  className="min-h-11 w-full rounded-md border border-hairline bg-surface px-2.5 text-sm focus-visible:ring-2 focus-visible:ring-primary/40">
                  {[
                    { role: 'user', label: 'User' },
                    ...roles.filter(item => !item.requires_source_mapping || item.mapped_source_count > 0 || item.role === user?.role),
                  ].map(item => <option key={item.role} value={item.role}>{item.label || item.role}</option>)}
                </select>
              </div>
              <div>
                <p className="mb-2 text-sm font-medium text-ink">Cabang lama</p>
                <div className="grid max-h-48 gap-1 overflow-y-auto sm:grid-cols-2">
                  {branches.filter(branch => branch.is_active && branch.company_active).map(branch => <label key={branch.code} className="flex min-h-11 min-w-0 items-center gap-2 rounded-md px-2 text-sm hover:bg-surface-soft focus-within:ring-2 focus-within:ring-primary/40">
                    <input type="checkbox" checked={form.branch_codes.includes(branch.code)} onChange={() => toggleBranch(branch.code)} className="h-4 w-4 shrink-0 accent-primary" />
                    <span className="shrink-0">{branch.code}</span><span className="min-w-0 truncate text-xs text-muted">{branch.name}</span>
                  </label>)}
                </div>
              </div>
              <button type="button" onClick={() => setForm(prev => ({ ...prev, company_roles_configured: true, role: 'user', branch_codes: [], company_roles: [] }))}
                className="min-h-11 rounded-md border border-hairline px-3 text-sm font-medium hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40">
                Atur role per perusahaan
              </button>
            </section>
          )}

          {confirmError && (
            <div role="alert" aria-live="polite" className="p-3 bg-danger-50 border border-danger-200 rounded-md text-error text-sm">{confirmError}</div>
          )}

          <div className="flex justify-end gap-2 pt-3 border-t border-hairline mt-2">
            <button type="button" onClick={onClose} disabled={isSaving}
              className="min-h-11 px-4 py-2 border border-hairline rounded-md text-sm hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
              Batal
            </button>
            <button type="submit" disabled={isSaving || (form.company_roles_configured ? form.company_roles.length === 0 : form.role !== 'admin' && branches.length === 0)}
              className="flex min-h-11 items-center gap-2 px-4 py-2 bg-primary text-on-primary rounded-md text-sm hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">
              {isSaving && <Loader2 size={14} className="animate-spin" />}
              {isEditMode ? 'Simpan Perubahan' : 'Buat User'}
            </button>
          </div>
        </form>
      </div>
    </ModalFrame>
  );
}
