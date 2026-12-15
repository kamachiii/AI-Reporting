import { useId } from 'react';
import { X, Loader2 } from 'lucide-react';

import ModalFrame from '../common/ModalFrame';
import useTerakhir from '../../../hooks/useTerakhir';
import { belumBisaDisimpan } from '../../../utils/userForm';
import BagianRoleLamaUser from './BagianRoleLamaUser';
import BagianRolePerusahaanUser from './BagianRolePerusahaanUser';
import BidangAkunUser from './BidangAkunUser';
import useFokusUserModal from './useFokusUserModal';
import useFormUser from './useFormUser';

export default function UserModal({ isOpen, onClose, onSave, user, branches, roles = [], companies = [], isSaving }) {
  const idPrefix = useId();
  const f = useFormUser({ user, roles, companies, onSave });
  const { form, isEditMode } = f;
  const { dialogRef, closeButtonRef, usernameRef, emailRef, trapDialogTab } = useFokusUserModal({ isOpen, isEditMode });

  // `user` dikosongkan pemanggil saat modal ditutup; simpan yang terakhir agar
  // judul tidak berganti menjadi "Tambah User Baru" selagi memudar.
  const tampil = useTerakhir(user);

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

        <form onSubmit={f.handleSubmit} className="space-y-4">
          <BidangAkunUser
            idPrefix={idPrefix} form={form} isEditMode={isEditMode} setField={f.setField}
            showPass={f.showPass} onToggleShowPass={() => f.setShowPass(!f.showPass)}
            refUsername={usernameRef} refEmail={emailRef}
          />

          <label className="flex min-h-11 items-center gap-2 rounded-md border border-hairline px-3 text-sm">
            <input
              type="checkbox"
              checked={form.role === 'admin'}
              onChange={(event) => f.setAdmin(event.target.checked)}
              className="h-4 w-4 accent-primary"
            />
            <span>Administrator sistem, tanpa akses chat</span>
          </label>

          {form.role === 'admin' ? (
            <p className="rounded-md border border-hairline bg-surface-soft p-3 text-sm text-body">
              Akun ini hanya mengelola sistem. Role perusahaan dan cabang tidak berlaku.
            </p>
          ) : form.company_roles_configured ? (
            <BagianRolePerusahaanUser
              idPrefix={idPrefix} user={user} form={form} branches={branches}
              activeCompanies={f.activeCompanies} selectableRoles={f.selectableRoles}
              allCompanyRole={f.allCompanyRole} setAllCompanyRole={f.setAllCompanyRole}
              onTambah={f.addCompanyRole} onSamakan={f.setSameRoleForAll}
              setCompanyRole={f.setCompanyRole} toggleCompanyBranch={f.toggleCompanyBranch} onHapus={f.removeCompanyRole}
            />
          ) : (
            <BagianRoleLamaUser
              idPrefix={idPrefix} user={user} form={form} branches={branches} roles={roles}
              setField={f.setField} toggleBranch={f.toggleBranch} onPakaiPerPerusahaan={f.pakaiRolePerPerusahaan}
            />
          )}

          {f.confirmError && (
            <div role="alert" aria-live="polite" className="p-3 bg-danger-50 border border-danger-200 rounded-md text-error text-sm">{f.confirmError}</div>
          )}

          <div className="flex justify-end gap-2 pt-3 border-t border-hairline mt-2">
            <button type="button" onClick={onClose} disabled={isSaving}
              className="min-h-11 px-4 py-2 border border-hairline rounded-md text-sm hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50">
              Batal
            </button>
            <button type="submit" disabled={isSaving || belumBisaDisimpan(form, branches)}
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
