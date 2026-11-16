import { Activity, useEffect, useId, useLayoutEffect, useRef } from 'react';
import { X } from 'lucide-react';

export default function WorkspaceModal({ open, onClose, title, subtitle, eyebrow, contentKey, footer, compact=false, fullHeight=false, narrow=false, contentClassName='px-5 py-5 sm:px-8 sm:py-6 space-y-5', children }) {
  const dialog = useRef(null);
  const content = useRef(null);
  const titleId = useId();
  // Open the native dialog before resumed chart effects measure their parent.
  //
  // Menutupnya ditunda: dialog bawaan browser hilang seketika saat close(),
  // sehingga animasi keluarnya tidak akan terlihat. Kelas .dialog-keluar
  // dipasang lebih dulu, penutupan sebenarnya menyusul setelah durasinya.
  useLayoutEffect(() => {
    const element = dialog.current;
    if (!element) return undefined;
    if (open) {
      element.classList.remove('dialog-keluar');
      if (!element.open) element.showModal();
      return undefined;
    }
    if (!element.open) return undefined;
    element.classList.add('dialog-keluar');
    const jeda = window.setTimeout(() => {
      element.classList.remove('dialog-keluar');
      if (element.open) element.close();
    }, 180);
    return () => window.clearTimeout(jeda);
  }, [open]);
  useEffect(() => {
    if (open && content.current) content.current.scrollTop = 0;
  }, [open, contentKey]);
  return <dialog ref={dialog} aria-labelledby={titleId} onCancel={(event) => { event.preventDefault(); onClose(); }}
    onClick={(event) => {
      if (event.target !== dialog.current) return;
      const rect = dialog.current.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) onClose();
    }} className={`dialog-animasi m-auto ${narrow ? 'w-[min(34rem,calc(100%-1.5rem))]' : 'w-[min(66rem,calc(100%-1.5rem))]'} ${fullHeight ? 'h-[90dvh]' : ''} max-h-[90dvh] open:flex open:flex-col overflow-hidden rounded-2xl border border-hairline bg-canvas p-0 text-ink shadow-[0_12px_48px_rgba(20,20,19,0.16)] backdrop:bg-ink/35`}>
    <header className={`flex shrink-0 items-start justify-between gap-4 border-b border-hairline px-5 sm:px-8 ${compact ? 'py-3 sm:py-4' : 'py-5 sm:py-6'}`}>
      <div className="min-w-0">
        {eyebrow && !compact && <p className="mb-2 text-[10px] font-medium uppercase tracking-[0.18em] text-primary">{eyebrow}</p>}
        <h2 id={titleId} className={`font-serif tracking-tight text-balance ${compact ? 'text-xl' : 'text-2xl sm:text-3xl'}`}>{title}</h2>
        {subtitle && <p className={`mt-2 text-muted leading-relaxed text-pretty ${compact ? 'text-xs' : 'text-sm'}`}>{subtitle}</p>}
      </div>
      <button type="button" onClick={onClose} aria-label={`Tutup ${title}`} title={`Tutup ${title}`} className="shrink-0 p-2 rounded-lg text-muted hover:bg-surface-card hover:text-ink transition-colors focus-visible:ring-2 focus-visible:ring-primary/40"><X size={18} aria-hidden="true" /></button>
    </header>
    <div ref={content} className={`min-h-0 flex-1 overflow-y-auto overscroll-contain ${contentClassName}`}><Activity mode={open ? 'visible' : 'hidden'}>{children}</Activity></div>
    {footer && <footer className="shrink-0 border-t border-hairline bg-canvas px-5 py-3 sm:px-8">{footer}</footer>}
  </dialog>;
}
