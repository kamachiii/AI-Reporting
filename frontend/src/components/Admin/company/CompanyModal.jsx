import { useId, useState } from 'react';
import { X, Loader2 } from 'lucide-react';

import ModalFrame from '../common/ModalFrame';

const KOSONG = { code: '', name: '', address: '', is_active: true };

export default function CompanyModal({ isOpen, onClose, onSave, company, isSaving }) {
  const idDasar = useId();
  const [form, setForm] = useState(company || KOSONG);
  // Modal kini selalu ter-mount agar animasi keluarnya sempat berjalan, jadi
  // formulir harus disegarkan sendiri ketika target edit berganti.
  const [sumber, setSumber] = useState(company);
  if (sumber !== company) {
    setSumber(company);
    setForm(company || KOSONG);
  }

  const handleSubmit = (e) => {
    e.preventDefault();
    onSave(form);
  };

  return (
    <ModalFrame
      open={isOpen}
      onClose={onClose}
      sibuk={isSaving}
      labelId="modal-form-judul"
      panelClassName="max-w-lg"
    >
      <div className="relative rounded-xl border border-hairline bg-surface p-6 shadow-xl">
            <button aria-label="Tutup"
              onClick={onClose}
              disabled={isSaving}
              className="absolute right-4 top-4 text-muted hover:text-ink disabled:opacity-50"
            >
              <X size={20} />
            </button>
            <h3 id="modal-form-judul" className="font-serif text-lg text-ink mb-4">
              {company ? 'Edit Perusahaan' : 'Tambah Perusahaan Baru'}
            </h3>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${idDasar}-code`} className="block text-sm font-medium text-ink mb-1">Kode Perusahaan</label>
                  <input
                    id={`${idDasar}-code`}
                    required
                    value={form.code}
                    onChange={(e) => setForm({ ...form, code: e.target.value })}
                    className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30 disabled:bg-surface-soft disabled:text-muted"
                    placeholder="CMP_01"
                    disabled={!!company}
                  />
                  {company && (
                    <p className="text-xs text-muted mt-1">Kode tidak bisa diubah setelah dibuat.</p>
                  )}
                </div>
                <div>
                  <label htmlFor={`${idDasar}-name`} className="block text-sm font-medium text-ink mb-1">Nama Perusahaan</label>
                  <input
                    id={`${idDasar}-name`}
                    required
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30"
                    placeholder="AutoDealer Corp"
                  />
                </div>
              </div>
              <div>
                <label htmlFor={`${idDasar}-address`} className="block text-sm font-medium text-ink mb-1">Alamat</label>
                <input
                  id={`${idDasar}-address`}
                  value={form.address}
                  onChange={(e) => setForm({ ...form, address: e.target.value })}
                  className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30"
                  placeholder="Jl. Sudirman No. 1"
                />
              </div>
              <div className="flex justify-end gap-2 pt-3 border-t border-hairline mt-2">
                <button
                  type="button"
                  onClick={onClose}
                  disabled={isSaving}
                  className="px-4 py-2 border border-hairline rounded-md text-sm hover:bg-surface-soft disabled:opacity-50"
                >
                  Batal
                </button>
                <button
                  type="submit"
                  disabled={isSaving}
                  className="flex items-center gap-2 px-4 py-2 bg-primary text-on-primary rounded-md text-sm hover:bg-primary-active disabled:opacity-60"
                >
                  {isSaving && <Loader2 size={14} className="animate-spin" />}
                  {company ? 'Update Perusahaan' : 'Simpan Perusahaan'}
                </button>
              </div>
            </form>
      </div>
    </ModalFrame>
  );
}