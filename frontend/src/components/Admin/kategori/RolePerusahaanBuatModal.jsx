// Bagian tab Role perusahaan (dipindah apa adanya dari RolePerusahaanTab.jsx, review 4.4).
import { Plus } from 'lucide-react';
import ModalFrame from '../common/ModalFrame';
import TombolTutupModal from '../common/TombolTutupModal';
import { tombolSekunderKecil } from '../../../utils/adminUi';

export default function RolePerusahaanBuatModal({ buatTerbuka, setBuatTerbuka, sibuk, buatRole, form, setForm }) {
  return (
      <ModalFrame
        open={buatTerbuka}
        onClose={() => setBuatTerbuka(false)}
        sibuk={sibuk}
        labelId="judul-buat-role"
        panelClassName="max-w-md"
      >
        {/* Isi modal dievaluasi sebagai prop, jadi tidak ada data yang bisa
            kosong di sini — semua nilai berasal dari state `form` yang selalu
            ada. Form-nya sendiri tetap dijaga `buatTerbuka` supaya tidak
            dirender saat modal tertutup. */}
        {buatTerbuka && (
          <form onSubmit={buatRole} className="relative w-full space-y-3 rounded-lg bg-surface p-4 shadow-lg">
            <TombolTutupModal onClick={() => setBuatTerbuka(false)} disabled={sibuk} className="absolute right-2 top-2" />
            <div className="pr-8">
              <h3 id="judul-buat-role" className="text-sm font-semibold text-ink">Buat role lokal</h3>
              <p className="mt-1 text-xs text-muted">Role lokal hanya berlaku di perusahaan ini.</p>
            </div>
            <label className="block text-xs text-muted">Kode role
              <input
                autoFocus
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value })}
                placeholder="mis. kasir"
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 font-mono text-xs text-ink"
              />
            </label>
            <label className="block text-xs text-muted">Nama tampilan
              <input
                value={form.label}
                onChange={(e) => setForm({ ...form, label: e.target.value })}
                placeholder="mis. Kasir Cabang"
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 text-sm text-ink"
              />
            </label>
            <label className="block text-xs text-muted">Deskripsi (opsional)
              <textarea
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                rows={3}
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 text-sm text-ink"
              />
            </label>
            <div className="flex items-center justify-end gap-2 pt-1">
              <button type="button" onClick={() => setBuatTerbuka(false)} className={tombolSekunderKecil}>Batal</button>
              <button type="submit" disabled={sibuk || !form.role.trim() || !form.label.trim()} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">
                <Plus size={13} /> Buat role
              </button>
            </div>
          </form>
        )}
      </ModalFrame>
  );
}
