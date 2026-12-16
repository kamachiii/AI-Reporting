import { useEffect, useRef, useState } from 'react';
import { Check, Copy } from 'lucide-react';
import toast from 'react-hot-toast';
import { susunTsvTabel } from '../../../utils/kartuJawaban';
import { formatHeaderKolom, formatTanggalWaktu } from '../jawaban/formatJawaban';

/** Salin satu blok sebagai teks pemisah-tab (bisa langsung ditempel ke Excel). */
export default function SalinBlok({ blok }) {
  const [tersalin, setTersalin] = useState(false);
  const timer = useRef(null);
  // Tanda "Tersalin" tidak boleh hidup lebih lama dari bloknya.
  useEffect(() => () => clearTimeout(timer.current), []);
  const salin = () => {
    if (blok.rows.length === 0) return;
    // navigator.clipboard tidak ada di konteks tidak aman (HTTP biasa) atau peramban lama.
    if (typeof navigator.clipboard?.writeText !== 'function') {
      toast.error('Peramban ini tidak mendukung penyalinan otomatis. Pilih sel tabel lalu salin dengan Ctrl+C.');
      return;
    }
    const meta = blok.column_metadata || {};
    const tsv = susunTsvTabel(blok.columns, blok.rows, {
      formatHeader: (nama) => meta[nama]?.label || formatHeaderKolom(nama),
      formatTanggalWaktu,
    });
    navigator.clipboard.writeText(tsv).then(() => {
      setTersalin(true);
      toast.success('Data tabel disalin ke clipboard!');
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setTersalin(false), 2000);
    }).catch(() => toast.error('Gagal menyalin tabel.'));
  };
  return (
    <button
      type="button" onClick={salin} disabled={blok.rows.length === 0}
      title="Salin seluruh data tabel (format tab, siap ditempel ke Excel)"
      className="inline-flex min-h-9 items-center gap-1.5 rounded-md px-2 text-xs text-muted transition-colors hover:text-ink focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary disabled:opacity-40"
    >
      {tersalin ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
      {tersalin ? 'Tersalin' : 'Salin'}
    </button>
  );
}
