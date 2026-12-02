import { useId } from 'react';

// Pilihan jawaban untuk pertanyaan klarifikasi. Tombol hanya aktif pada klarifikasi terakhir;
// klarifikasi lama di riwayat menampilkan pilihannya sebagai daftar biasa.
export default function PilihanKlarifikasi({ pilihan, onPilih }) {
  const judulId = useId();
  if (!pilihan?.length) return null;
  if (!onPilih) {
    return (
      <div className="space-y-1.5">
        <p className="text-xs text-muted font-sans">Pilihan yang ditawarkan:</p>
        <ul className="list-disc pl-5 space-y-1 text-sm text-body font-sans">
          {pilihan.map((p) => <li key={p}>{p}</li>)}
        </ul>
      </div>
    );
  }
  return (
    <div className="space-y-2">
      <p id={judulId} className="text-xs text-muted font-sans">
        Pilih salah satu, atau ketik jawaban sendiri di kolom pesan.
      </p>
      <div role="group" aria-labelledby={judulId} className="flex flex-wrap gap-2">
        {pilihan.map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => onPilih(p)}
            className="min-h-10 sm:min-h-9 max-w-full px-3.5 py-2 rounded-md border border-hairline bg-surface-card text-left text-sm text-ink font-sans leading-snug whitespace-normal hover:border-primary/50 hover:text-primary transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"
          >
            {p}
          </button>
        ))}
      </div>
    </div>
  );
}
