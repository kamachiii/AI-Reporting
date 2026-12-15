import { useMemo } from 'react';
import { ShieldAlert } from 'lucide-react';
import { formatAngka, ringkasAkses } from '../../../utils/kategoriIzin';

// Jawaban satu kalimat untuk "role ini bisa melihat apa?": kelompok utama yang terbuka (penuh atau sebagian)
// dan yang belum. Memakai angka di layar, jadi ikut berubah saat admin mencentang sebelum menyimpan.
// Klik pada kelompok menyaring daftar di bawahnya ke kelompok itu.
export default function RolePerusahaanRingkasan({ kategori, efektifLayar, namaRole, branch, memuat, setCari }) {
  const kelompok = useMemo(() => ringkasAkses(kategori, efektifLayar), [kategori, efektifLayar]);
  if (memuat || kelompok.length === 0) return null;
  const terbuka = kelompok.filter((k) => k.status !== 'kosong');
  const tertutup = kelompok.filter((k) => k.status === 'kosong');
  const lingkup = branch ? `di cabang ${branch}` : 'di semua cabang';

  if (terbuka.length === 0) {
    return (
      <div role="status" className="flex items-start gap-2 border-b border-hairline bg-warning/5 px-4 py-2.5 text-xs text-warning">
        <ShieldAlert size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
        <span>{namaRole} belum bisa melihat data apa pun {lingkup}. Centang kategori di bawah, lalu simpan.</span>
      </div>
    );
  }
  return (
    <div className="space-y-1.5 border-b border-hairline bg-surface-soft/60 px-4 py-2.5 text-xs">
      <p className="flex flex-wrap items-center gap-1.5">
        <span className="font-medium text-ink">{namaRole} bisa melihat {lingkup}:</span>
        {terbuka.map((k) => (
          <button
            key={k.id}
            type="button"
            onClick={() => setCari(k.kode)}
            title={`Tampilkan ${k.nama} di daftar${k.deskripsi ? `. ${k.deskripsi}` : ''}`}
            className={`rounded-full border px-2 py-0.5 text-[11px] font-medium hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 ${k.status === 'penuh' ? 'border-success/30 bg-success/5 text-success' : 'border-primary/30 bg-primary/5 text-primary'}`}
          >
            {k.nama} · {k.status === 'penuh' ? 'semua' : `${formatAngka(k.terpilih)} dari ${formatAngka(k.total)}`}
          </button>
        ))}
      </p>
      {tertutup.length > 0 && (
        <p className="text-muted">
          <span className="font-medium">Belum bisa:</span> {tertutup.map((k) => k.nama).join(', ')}.
        </p>
      )}
    </div>
  );
}
