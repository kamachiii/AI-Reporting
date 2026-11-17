import { useEffect, useRef, useState } from 'react';

// Wadah modal bersama: latar menggelap dan panel menyusut/membesar halus.
//
// Kenapa tidak memakai AnimatePresence seperti modal lain: animasi keluarnya
// pernah tidak pernah selesai dan meninggalkan lapisan transparan di z-60 yang
// menelan seluruh klik halaman. Di sini masa tampil dikendalikan waktu, bukan
// callback animasi — begitu DURASI lewat, elemen benar-benar dilepas dari DOM.
//
// Perubahan keadaan dijadwalkan lewat requestAnimationFrame, bukan langsung di
// badan effect: keadaan awal harus sempat dilukis sebelum transisi masuk, dan
// setState sinkron di dalam effect memicu render berantai.
const DURASI = 180;

export default function ModalFrame({
  open,
  onClose,
  children,
  labelId,
  zClass = 'z-50',
  panelClassName = '',
  sibuk = false,
  tutupDiLatar = true,
}) {
  const [tampil, setTampil] = useState(open);
  const [aktif, setAktif] = useState(false);
  const timer = useRef(null);
  const frames = useRef([]);

  useEffect(() => {
    const batal = () => frames.current.forEach(cancelAnimationFrame);
    batal();
    window.clearTimeout(timer.current);

    if (open) {
      frames.current = [
        requestAnimationFrame(() => {
          setTampil(true);
          frames.current[1] = requestAnimationFrame(() => setAktif(true));
        }),
      ];
      return batal;
    }

    frames.current = [requestAnimationFrame(() => setAktif(false))];
    timer.current = window.setTimeout(() => setTampil(false), DURASI);
    return batal;
  }, [open]);

  useEffect(() => () => {
    frames.current.forEach(cancelAnimationFrame);
    window.clearTimeout(timer.current);
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (event.key === 'Escape' && !sibuk) {
        event.stopPropagation();
        onClose?.();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, sibuk, onClose]);

  if (!tampil) return null;

  return (
    <div
      role="presentation"
      onClick={(event) => {
        if (tutupDiLatar && !sibuk && event.target === event.currentTarget) onClose?.();
      }}
      className={`fixed inset-0 flex items-center justify-center p-4 ${zClass}`}
      style={{
        backgroundColor: `rgba(0, 0, 0, ${aktif ? 0.5 : 0})`,
        transition: `background-color ${DURASI}ms ease`,
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelId}
        className={`w-full min-w-0 max-w-full ${panelClassName}`}
        style={{
          opacity: aktif ? 1 : 0,
          transform: aktif ? 'scale(1)' : 'scale(0.96)',
          transition: `opacity ${DURASI}ms ease, transform ${DURASI}ms ease`,
        }}
      >
        {children}
      </div>
    </div>
  );
}
