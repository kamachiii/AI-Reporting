import { useEffect, useId, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { X, Loader2, Eye, EyeOff } from 'lucide-react';

export default function UserModal({ isOpen, onClose, onSave, user, branches, isSaving }) {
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
  }));
  const [showPass, setShowPass] = useState(false);
  const [confirmError, setConfirmError] = useState('');

  if (prevUser !== user) {
    setPrevUser(user);
    setForm(user ? {
      username: user.username || '',
      email: user.email || '',
      password: '',
      role: user.role || 'user',
      branch_codes: user.branches || [],
    } : {
      username: '',
      email: '',
      password: '',
      role: 'user',
      branch_codes: [],
    });
    setShowPass(false);
    setConfirmError('');
  }

  if (!isOpen) return null;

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
    setConfirmError('');
    const payload = {
      username: form.username.trim(),
      email: form.email.trim() || null,
      role: form.role,
      // Keputusan domain: admin tidak punya penugasan cabang
      branch_codes: form.role === 'admin' ? [] : form.branch_codes,
    };
    if (!isEditMode || form.password) payload.password = form.password;
    onSave(payload);
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
      onClick={(e) => { if (e.target === e.currentTarget && !isSaving) onClose(); }}
    >
      <motion.div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={`${idPrefix}-title`}
        onKeyDown={trapDialogTab}
        initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
        transition={{ type: 'spring', damping: 20, stiffness: 300 }}
        className="bg-white rounded-xl p-6 max-w-lg w-full shadow-xl border border-hairline relative max-h-[90vh] overflow-y-auto"
      >
        <button ref={closeButtonRef} type="button" aria-label="Tutup" title="Tutup" onClick={onClose} disabled={isSaving} className="absolute right-4 top-4 inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
          <X size={20} aria-hidden="true" />
        </button>
        <h3 id={`${idPrefix}-title`} className="font-serif text-lg text-ink mb-4 pr-12">
          {isEditMode ? `Edit User - ${user.username}` : 'Tambah User Baru'}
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

          {/* Role (Fase C: user legacy + admin + 7 role bisnis) */}
          <div>
            <label htmlFor={`${idPrefix}-role`} className="block text-sm font-medium text-ink mb-2">Role</label>
            <select
              id={`${idPrefix}-role`}
              value={form.role}
              onChange={(e) => setForm({ ...form, role: e.target.value })}
              className="min-h-11 w-full px-2.5 rounded-md bg-white border border-hairline text-ink text-sm focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              {[
                ['user', 'User (akses penuh tenant)'],
                ['admin', 'Admin (pengatur sistem)'],
                ['direksi', 'Direksi (semua cabang)'],
                ['sales_manager', 'Sales Manager'],
                ['sales_supervisor', 'Sales Supervisor'],
                ['service_manager', 'Service Manager'],
                ['finance_manager', 'Finance Manager'],
                ['accounting_manager', 'Accounting Manager'],
                ['admin_head', 'Admin Head'],
              ].map(([val, label]) => (
                <option key={val} value={val}>{label}</option>
              ))}
            </select>
          </div>

          {/* Branch assignment — hanya role user (admin mengelola seluruh sistem) */}
          {form.role === 'admin' ? (
            <div className="bg-surface-soft border border-hairline rounded-md p-3 text-sm text-body">
              <strong className="text-ink">Role Admin.</strong> Admin mengelola seluruh sistem
              dan tidak memiliki penugasan cabang.
            </div>
          ) : (
          <div>
            <label className="block text-sm font-medium text-ink mb-2">Akses Cabang</label>
            {branches.length === 0 ? (
              <p className="text-sm text-muted bg-surface-soft rounded-md p-3">
                Belum ada cabang. Buat cabang dulu di menu "Perusahaan & Cabang".
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-1 border border-hairline rounded-md p-2 max-h-48 overflow-y-auto sm:grid-cols-2">
                {branches.map((b) => (
                  <label key={b.code} className="flex min-h-11 min-w-0 items-center gap-2 rounded-md px-2 text-sm cursor-pointer select-none hover:bg-surface-soft focus-within:ring-2 focus-within:ring-primary/40">
                    <input
                      type="checkbox"
                      checked={form.branch_codes.includes(b.code)}
                      onChange={() => toggleBranch(b.code)}
                      className="h-4 w-4 shrink-0 accent-primary"
                    />
                    <span className="shrink-0 text-body">{b.code}</span>
                    <span className="min-w-0 truncate text-muted text-xs">{b.name}</span>
                  </label>
                ))}
              </div>
            )}
          </div>
          )}

          {confirmError && (
            <div role="alert" aria-live="polite" className="p-3 bg-red-50 border border-red-200 rounded-md text-error text-sm">{confirmError}</div>
          )}

          <div className="flex justify-end gap-2 pt-3 border-t border-hairline mt-2">
            <button type="button" onClick={onClose} disabled={isSaving}
              className="min-h-11 px-4 py-2 border border-hairline rounded-md text-sm hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
              Batal
            </button>
            <button type="submit" disabled={isSaving || (form.role !== 'admin' && branches.length === 0)}
              className="flex min-h-11 items-center gap-2 px-4 py-2 bg-primary text-white rounded-md text-sm hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">
              {isSaving && <Loader2 size={14} className="animate-spin" />}
              {isEditMode ? 'Simpan Perubahan' : 'Buat User'}
            </button>
          </div>
        </form>
      </motion.div>
    </div>
  );
}
