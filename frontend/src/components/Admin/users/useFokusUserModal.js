import { useEffect, useRef } from 'react';

// Fokus modal pengguna: fokus awal ke username (tambah) atau email (edit) saat dibuka, fokus kembali ke
// pemicu saat ditutup, dan Tab dikurung di dalam dialog. Mengembalikan ref untuk dipasang di komponen.
export default function useFokusUserModal({ isOpen, isEditMode }) {
  const dialogRef = useRef(null);
  const closeButtonRef = useRef(null);
  const usernameRef = useRef(null);
  const emailRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return undefined;
    const returnFocus = document.activeElement;
    const initialFocus = isEditMode ? emailRef.current : usernameRef.current;
    (initialFocus || closeButtonRef.current)?.focus({ preventScroll: true });
    return () => {
      if (returnFocus?.isConnected) returnFocus.focus({ preventScroll: true });
    };
  }, [isOpen, isEditMode]);

  const trapDialogTab = (event) => {
    if (event.key !== 'Tab') return;
    // Pemilih data dirender lewat portal di luar dialog ini, tetapi keydown-nya
    // tetap merambat lewat pohon React. Jangan tarik fokus keluar dari pemilih.
    if (!dialogRef.current?.contains(event.target)) return;
    const focusable = Array.from(dialogRef.current?.querySelectorAll(
      'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
    ) || []).filter(element => element.getClientRects().length > 0);
    if (!focusable.length) {
      event.preventDefault();
      return;
    }
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && (document.activeElement === first || !dialogRef.current?.contains(document.activeElement))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (document.activeElement === last || !dialogRef.current?.contains(document.activeElement))) {
      event.preventDefault();
      first.focus();
    }
  };

  return { dialogRef, closeButtonRef, usernameRef, emailRef, trapDialogTab };
}
