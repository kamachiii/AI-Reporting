import { useEffect } from 'react';

const BATAS_FRAME = 30;

// Memindahkan fokus ke elemen `ref` begitu modal pemilih terbuka. Isi modal (ModalFrame) baru terpasang satu-dua frame
// sesudah `terbuka` menjadi true, jadi elemennya dicari lagi tiap frame lewat requestAnimationFrame sampai ada
// (paling banyak BATAS_FRAME frame), bukan menebak dengan timer. Frame yang menunggu dibatalkan saat modal ditutup
// atau komponen dilepas. `aktif` false = tidak memindahkan fokus.
export default function useFokusSaatTerbuka(terbuka, ref, aktif = true) {
  useEffect(() => {
    if (!terbuka || !aktif) return undefined;
    let frame = 0;
    let sisa = BATAS_FRAME;
    const coba = () => {
      const elemen = ref.current;
      if (elemen) {
        elemen.focus();
        return;
      }
      sisa -= 1;
      if (sisa > 0) frame = window.requestAnimationFrame(coba);
    };
    frame = window.requestAnimationFrame(coba);
    return () => window.cancelAnimationFrame(frame);
  }, [terbuka, aktif, ref]);
}
