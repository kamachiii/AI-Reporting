import { useId, useState } from 'react';
import { X, Loader2, Building2 } from 'lucide-react';

import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';

const KOSONG = { code: '', name: '', company_code: '', address: '', is_active: true };

export default function BranchModal({ isOpen, onClose, onSave, branch, companies, isSaving }) {
  const idDasar = useId();
  const [form, setForm] = useState(branch || KOSONG);
  // Lihat catatan di CompanyModal: modal selalu ter-mount demi animasi keluar.
  const [sumber, setSumber] = useState(branch);
  if (sumber !== branch) {
    setSumber(branch);
    setForm(branch || KOSONG);
  }

  const companyOptions = companies.filter(c => c.is_active || c.code === form.company_code);

  const [galatPerusahaan, setGalatPerusahaan] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    // Pemilih modal tidak ikut validasi `required` bawaan form, jadi dicek di sini.
    if (!form.company_code) {
      setGalatPerusahaan('Pilih perusahaan dulu.');
      return;
    }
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
              {branch ? 'Edit Cabang' : 'Tambah Cabang Baru'}
            </h3>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${idDasar}-code`} className="block text-sm font-medium text-ink mb-1">Kode Cabang</label>
                  <input
                    id={`${idDasar}-code`}
                    required
                    value={form.code}
                    onChange={(e) => setForm({ ...form, code: e.target.value })}
                    className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30 disabled:bg-surface-soft disabled:text-muted"
                    placeholder="JKT_01"
                    disabled={!!branch}
                  />
                  {branch && (
                    <p className="text-xs text-muted mt-1">Kode tidak bisa diubah setelah dibuat.</p>
                  )}
                </div>
                <div>
                  <label htmlFor={`${idDasar}-name`} className="block text-sm font-medium text-ink mb-1">Nama Cabang</label>
                  <input
                    id={`${idDasar}-name`}
                    required
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30"
                    placeholder="Jakarta"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <p className="block text-sm font-medium text-ink mb-1">Perusahaan</p>
                  <PemilihData
                    label="Perusahaan"
                    judul="Pilih perusahaan"
                    nilai={form.company_code}
                    cadangan="Pilih perusahaan"
                    disabled={!!branch}
                    ikon={Building2}
                    pilihan={companyOptions.map(c => ({
                      value: c.code, label: c.name, hint: c.code,
                      keterangan: c.is_active ? '' : 'nonaktif',
                    }))}
                    onPilih={(nilai) => { setForm({ ...form, company_code: nilai }); setGalatPerusahaan(''); }}
                    cariPlaceholder="Cari nama atau kode perusahaan"
                    kelasTombol="w-full"
                  />
                  {galatPerusahaan && <p role="alert" className="text-xs text-error mt-1">{galatPerusahaan}</p>}
                  {branch && (
                    <p className="text-xs text-muted mt-1">Pindah perusahaan tidak bisa diubah.</p>
                  )}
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
                  {branch ? 'Update Cabang' : 'Simpan Cabang'}
                </button>
              </div>
            </form>
      </div>
    </ModalFrame>
  );
}