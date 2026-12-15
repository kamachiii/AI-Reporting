import { Eye, EyeOff } from 'lucide-react';

// Tiga isian akun di modal pengguna: username, email (opsional), dan password dengan tombol lihat.
// Props: idPrefix, form, isEditMode, setField(nama, nilai), showPass, onToggleShowPass, refUsername, refEmail.
export default function BidangAkunUser({ idPrefix, form, isEditMode, setField, showPass, onToggleShowPass, refUsername, refEmail }) {
  return (
    <>
      {/* Username */}
      <div>
        <label htmlFor={`${idPrefix}-username`} className="block text-sm font-medium text-ink mb-1">Username</label>
        <input
          ref={refUsername}
          id={`${idPrefix}-username`}
          type="text" value={form.username} autoComplete="username"
          onChange={(e) => setField('username', e.target.value)}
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
          ref={refEmail}
          id={`${idPrefix}-email`}
          type="email" value={form.email} autoComplete="email"
          onChange={(e) => setField('email', e.target.value)}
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
            onChange={(e) => setField('password', e.target.value)}
            required={!isEditMode} minLength={8}
            className="min-h-11 w-full px-3 py-2 border border-hairline rounded-md bg-canvas pr-12 focus-visible:ring-2 focus-visible:ring-primary/40"
            placeholder="••••••••"
          />
          <button type="button" onClick={onToggleShowPass}
            aria-label={showPass ? 'Sembunyikan password' : 'Tampilkan password'}
            title={showPass ? 'Sembunyikan password' : 'Tampilkan password'}
            className="absolute right-1 top-1/2 -translate-y-1/2 inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
            {showPass ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
          </button>
        </div>
      </div>
    </>
  );
}
