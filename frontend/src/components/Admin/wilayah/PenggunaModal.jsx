import { useState } from 'react';
import { Loader2, X } from 'lucide-react';

import { cabangTerpilih, wilayahAdmin } from '../../../utils/aksesAdmin';
import ConfirmationDialog from '../common/ConfirmationDialog';
import ModalFrame from '../common/ModalFrame';

const KONTROL = 'min-h-11 w-full rounded-lg border border-hairline bg-surface px-3 py-2 text-sm focus-visible:ring-2 focus-visible:ring-primary/40';
const LABEL = 'block text-xs font-medium text-ink';

// Modal buat/ubah pengguna. Sesuai aturan UI proyek: create & update selalu
// lewat modal, tidak ada form sebaris di dalam tabel.
//
// Komponen ini di-mount ulang lewat `key` di pemanggil setiap kali target
// berganti, jadi keadaan form cukup diinisialisasi sekali di sini — tidak ada
// salinan state yang perlu disinkronkan dengan effect.
export default function PenggunaModal({
  isOpen, onClose, onSave, pengguna, company, cabang, roles, user, isSaving,
}) {
  // Daftar cabang yang boleh dipilih. Dihitung langsung (bukan useMemo) supaya
  // inisialisasi state di bawah tidak bergantung pada nilai turunan.
  const wilayah = cabangTerpilih(user, company, cabang);
  // Pemilih cabang hanya disembunyikan bila admin memang terikat ke satu cabang;
  // admin perusahaan dengan perusahaan bercabang tunggal tetap boleh memilih.
  const satuCabang = wilayahAdmin(user, company) !== null && wilayah.length === 1;

  const [form, setForm] = useState(() => ({
    username: pengguna?.username || '',
    password: '',
    email: pengguna?.email || '',
    role: pengguna?.role_bisnis || 'user',
    // Hanya pilihan yang diketik pengguna. Cabang tunggal tidak disimpan di sini: daftar cabang bisa
    // baru termuat setelah modal terpasang, jadi nilainya diturunkan dari `wilayah` saat dipakai.
    branch_codes: pengguna?.branch_codes || [],
  }));
  const [galat, setGalat] = useState('');
  const [tanyaTutup, setTanyaTutup] = useState(false);

  // Akun baru milik admin yang terikat ke satu cabang otomatis ditempatkan di cabang itu (tanpa pemilih).
  const kodeCabang = !pengguna && satuCabang ? [wilayah[0].code] : form.branch_codes;

  const kotor = form.password
    || (!pengguna && (form.username || form.email || form.branch_codes.length))
    || (pengguna && (form.email !== (pengguna.email || '')
      || form.role !== (pengguna.role_bisnis || 'user')
      || form.branch_codes.join() !== (pengguna.branch_codes || []).join()));

  const minta = () => {
    if (isSaving) return;
    if (kotor) setTanyaTutup(true);
    else onClose();
  };

  const ubah = (kunci, nilai) => setForm((kini) => ({ ...kini, [kunci]: nilai }));

  const toggleCabang = (kode) => {
    setForm((kini) => ({
      ...kini,
      branch_codes: kini.branch_codes.includes(kode)
        ? kini.branch_codes.filter((k) => k !== kode)
        : [...kini.branch_codes, kode],
    }));
  };

  const kirim = async (event) => {
    event.preventDefault();
    setGalat('');
    if (!pengguna && form.password.length < 6) {
      setGalat('Sandi minimal 6 karakter.');
      return;
    }
    if (!kodeCabang.length) {
      setGalat('Pilih minimal satu cabang.');
      return;
    }
    const payload = {
      company_code: company,
      email: form.email || null,
      role: form.role,
      branch_codes: kodeCabang,
    };
    if (form.password) payload.password = form.password;
    if (!pengguna) payload.username = form.username;
    try {
      await onSave(payload, pengguna);
    } catch (error) {
      // `detail` dari server bisa berupa daftar (422); hanya teks yang boleh dirender.
      const detail = error?.response?.data?.detail;
      setGalat(typeof detail === 'string' && detail ? detail : 'Gagal menyimpan pengguna.');
    }
  };

  return (
    <>
      {/* ModalFrame: animasi masuk & keluar yang dijamin selesai — AnimatePresence
          di komponen ini pernah meninggalkan overlay tak terlihat yang menelan
          seluruh klik halaman. */}
      <ModalFrame
        open={isOpen}
        onClose={minta}
        sibuk={isSaving}
        labelId="pengguna-modal-judul"
        panelClassName="max-w-lg"
      >
        <form
          onSubmit={kirim}
          className="flex max-h-[calc(100dvh-2rem)] w-full flex-col overflow-hidden rounded-xl border border-hairline bg-surface shadow-mengambang"
        >
          <div className="flex min-h-0 flex-1 flex-col overflow-y-auto p-6">
          <div className="mb-4 flex items-start justify-between gap-3">
            <div>
              <h3 id="pengguna-modal-judul" className="font-serif text-base text-ink">
                {pengguna ? `Ubah pengguna: ${pengguna.username}` : 'Pengguna baru'}
              </h3>
              <p className="mt-1 text-xs text-muted">
                Akun hanya dapat ditempatkan di cabang dalam wilayah Anda.
              </p>
            </div>
            <button
              type="button"
              onClick={minta}
              disabled={isSaving}
              aria-label="Tutup"
              className="inline-flex min-h-11 min-w-11 items-center justify-center rounded text-muted hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>

          <div className="space-y-3">
            {!pengguna && (
              <div>
                <label className={LABEL} htmlFor="pengguna-username">Username</label>
                <input
                  id="pengguna-username"
                  value={form.username}
                  onChange={(event) => ubah('username', event.target.value)}
                  required
                  minLength={3}
                  autoComplete="off"
                  className={KONTROL}
                />
              </div>
            )}
            <div>
              <label className={LABEL} htmlFor="pengguna-email">Email (opsional)</label>
              <input
                id="pengguna-email"
                type="email"
                value={form.email}
                onChange={(event) => ubah('email', event.target.value)}
                autoComplete="off"
                className={KONTROL}
              />
            </div>
            <div>
              <label className={LABEL} htmlFor="pengguna-sandi">
                {pengguna ? 'Sandi baru (kosongkan bila tidak diubah)' : 'Sandi'}
              </label>
              <input
                id="pengguna-sandi"
                type="password"
                value={form.password}
                onChange={(event) => ubah('password', event.target.value)}
                required={!pengguna}
                minLength={6}
                autoComplete="new-password"
                className={KONTROL}
              />
            </div>
            <div>
              <label className={LABEL} htmlFor="pengguna-role">Role</label>
              <select
                id="pengguna-role"
                value={form.role}
                onChange={(event) => ubah('role', event.target.value)}
                className={KONTROL}
              >
                <option value="user">Pengguna</option>
                {roles.map((r) => (
                  <option key={r.role} value={r.role}>{r.label || r.role}</option>
                ))}
              </select>
            </div>
            <div>
              <p className={LABEL}>Cabang</p>
              {satuCabang ? (
                <p className="mt-1 text-sm text-muted">{wilayah[0].name}</p>
              ) : (
                <div className="mt-1 space-y-1.5">
                  {wilayah.map((c) => (
                    <label key={c.code} className="flex min-h-11 cursor-pointer items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={form.branch_codes.includes(c.code)}
                        onChange={() => toggleCabang(c.code)}
                      />
                      <span>{c.name}</span>
                      <span className="font-mono text-[11px] text-muted">{c.code}</span>
                    </label>
                  ))}
                </div>
              )}
            </div>
          </div>

          {galat && (
            <p className="mt-3 rounded-lg border border-error/40 bg-error/5 px-3 py-2 text-xs text-error" role="alert">
              {galat}
            </p>
          )}
          </div>

          {/* Tombol aksi di luar area gulir: tetap terlihat walau isian panjang
              atau layar pendek. Tinggi minimum 44 px agar nyaman disentuh. */}
          <div className="flex shrink-0 justify-end gap-2 border-t border-hairline bg-surface px-6 py-3">
            <button
              type="button"
              onClick={minta}
              disabled={isSaving}
              className="min-h-11 rounded-lg border border-hairline px-4 text-sm hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 text-sm text-on-primary hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              {isSaving && <Loader2 size={14} className="animate-spin" aria-hidden="true" />}
              {pengguna ? 'Simpan perubahan' : 'Buat pengguna'}
            </button>
          </div>
        </form>
      </ModalFrame>

      <ConfirmationDialog
        isOpen={tanyaTutup}
        onClose={() => setTanyaTutup(false)}
        onConfirm={() => { setTanyaTutup(false); onClose(); }}
        title="Tutup tanpa menyimpan"
        message="Perubahan pada formulir ini belum disimpan. Tutup dan buang perubahan tersebut?"
        confirmText="Buang perubahan"
        confirmVariant="danger"
      />
    </>
  );
}
