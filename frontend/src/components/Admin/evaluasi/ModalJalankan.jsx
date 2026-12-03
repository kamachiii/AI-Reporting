import { useState } from 'react';
import { Play, X } from 'lucide-react';
import ModalFrame from '../common/ModalFrame';
import { FOKUS, KELAS_INPUT, TOMBOL_SEKUNDER, TOMBOL_UTAMA } from './umum';

// Pengaturan run sekaligus konfirmasi biaya: tidak ada dialog kedua. Satu permintaan menjalankan
// seluruh kasus aktif lewat AI sungguhan, jadi akibatnya (kuota, beberapa menit) ditulis di sini.
export default function ModalJalankan({
  kode, open, daftarPenguji, penggunaMuat, pengujiAnjuran, jumlahAktif, onClose, onJalankan,
}) {
  const [pilihan, setPilihan] = useState('');
  const [batas, setBatas] = useState('');
  const anjuran = daftarPenguji.find((p) => p.username === pengujiAnjuran);
  const penguji = daftarPenguji.some((p) => String(p.id) === pilihan)
    ? pilihan : String(anjuran?.id || daftarPenguji[0]?.id || '');
  const batasAngka = batas === '' ? null : Number(batas);
  const batasValid = batasAngka === null || (Number.isInteger(batasAngka) && batasAngka >= 1);
  const jumlah = batasAngka ? Math.min(batasAngka, jumlahAktif) : jumlahAktif;
  const bisa = Boolean(penguji) && jumlahAktif > 0 && batasValid;

  return (
    <ModalFrame open={open} onClose={onClose} labelId="judul-jalankan" panelClassName="max-w-lg">
      <form
        onSubmit={(e) => { e.preventDefault(); if (bisa) onJalankan({ testerId: Number(penguji), batas: batasAngka || undefined }); }}
        className="relative mx-auto max-h-[90vh] max-w-lg overflow-y-auto rounded-xl border border-hairline bg-surface p-6 shadow-xl"
      >
        <button
          type="button" onClick={onClose} aria-label="Tutup" title="Tutup"
          className={`absolute right-2 top-2 rounded p-2.5 text-muted transition-colors hover:text-ink ${FOKUS}`}
        >
          <X size={20} aria-hidden="true" />
        </button>
        <h3 id="judul-jalankan" className="font-serif text-xl text-ink">Jalankan evaluasi</h3>
        <p className="mt-1 text-sm text-muted text-pretty">
          Setiap pertanyaan uji aktif dijawab AI sungguhan, lalu hasilnya dibandingkan dengan SQL acuan.
        </p>

        <div className="mt-5 space-y-4">
          <label className="block text-xs text-muted">
            <span className="mb-1 block font-medium text-ink">Penguji</span>
            <select
              value={penguji} disabled={!daftarPenguji.length} onChange={(e) => setPilihan(e.target.value)}
              className={KELAS_INPUT}
            >
              {!daftarPenguji.length && <option value="">Tidak ada pengguna yang cocok</option>}
              {daftarPenguji.map((p) => <option key={p.id} value={p.id}>{p.username}</option>)}
            </select>
            <span className="mt-1 block text-pretty">
              Hasil bisa berbeda antar penguji karena cakupan role. Pakai penguji yang sama agar run dapat dibandingkan.
            </span>
            {!penggunaMuat && <span className="mt-1 block text-error">Daftar pengguna belum dapat dimuat, jadi penguji belum bisa dipilih.</span>}
          </label>

          <label className="block text-xs text-muted">
            <span className="mb-1 block font-medium text-ink">Batas kasus (opsional)</span>
            <input
              type="number" min="1" inputMode="numeric" value={batas} onChange={(e) => setBatas(e.target.value)}
              placeholder={jumlahAktif ? `Semua (${jumlahAktif})` : 'Semua'} aria-invalid={!batasValid}
              className={`${KELAS_INPUT} w-40 font-mono tabular-nums`}
            />
            {!batasValid && <span role="alert" className="mt-1 block text-error">Batas kasus harus bilangan bulat 1 atau lebih.</span>}
          </label>
        </div>

        <p className="mt-5 rounded-md border border-hairline bg-canvas px-4 py-3 text-sm text-body text-pretty">
          <span className="font-mono tabular-nums">{jumlah}</span> pertanyaan akan dijawab oleh AI untuk cabang {kode}.
          Ini memakai kuota AI dan dapat memakan beberapa menit. Jangan tutup halaman ini sebelum selesai.
        </p>

        <div className="mt-6 flex items-center justify-end gap-3">
          <button type="button" onClick={onClose} className={TOMBOL_SEKUNDER}>Batal</button>
          <button type="submit" disabled={!bisa} className={TOMBOL_UTAMA}>
            <Play size={15} aria-hidden="true" />Jalankan evaluasi
          </button>
        </div>
      </form>
    </ModalFrame>
  );
}
