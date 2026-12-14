import { Activity, useEffect, useId, useLayoutEffect, useRef } from 'react';
import { ChevronLeft, X } from 'lucide-react';

// kembali: { label, onClick, disabled }. Dipakai di layar turunan (edit, jalankan, hasil) sebagai ganti tab.
// tabs: { label, items: [[kunci, teks]], aktif, onPilih, disabled }. Tab duduk di garis bawah header agar bagian
// modal terbaca sebagai halaman, bukan kotak tombol di dalam isi.
export default function WorkspaceModal({ open, onClose, title, subtitle, eyebrow, tabs, aksi, kembali, contentKey, footer, compact=false, fullHeight=false, narrow=false, sedang=false, contentClassName='px-5 py-5 sm:px-8 sm:py-6 space-y-5', children }) {
  const dialog = useRef(null);
  const content = useRef(null);
  const judul = useRef(null);
  const titleId = useId();
    
  useLayoutEffect(() => {
    const element = dialog.current;
    if (!element) return undefined;
    if (open) {
      element.classList.remove('dialog-keluar');
      if (!element.open) {
        element.showModal();
        // showModal memfokuskan tombol pertama, yaitu Tutup, sehingga cincin fokusnya menyala tiap modal dibuka.
        // Judul yang difokuskan dibacakan pembaca layar dan tidak menandai tombol apa pun.
        judul.current?.focus({ preventScroll: true });
      }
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
    }} className={`dialog-animasi m-auto ${narrow ? 'w-[min(34rem,calc(100%-1.5rem))]' : sedang ? 'w-[min(46rem,calc(100%-1.5rem))]' : 'w-[min(66rem,calc(100%-1.5rem))]'} ${fullHeight ? 'h-[90dvh]' : ''} max-h-[90dvh] open:flex open:flex-col overflow-hidden rounded-2xl border border-hairline bg-canvas p-0 text-ink shadow-[0_12px_48px_color-mix(in_srgb,var(--color-ink)_16%,transparent)] backdrop:bg-ink/35`}>
    <header className={`shrink-0 border-b border-hairline px-5 sm:px-8 ${tabs ? 'pt-4 sm:pt-5' : compact ? 'py-3 sm:py-4' : 'py-5 sm:py-6'}`}>
      <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        {kembali && !tabs && <button type="button" onClick={kembali.onClick} disabled={kembali.disabled} className="mb-1.5 -ml-1.5 inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs text-muted transition-colors hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40"><ChevronLeft size={14} aria-hidden="true" />{kembali.label}</button>}
        {eyebrow && !compact && <p className="mb-2 text-[10px] font-medium uppercase tracking-[0.18em] text-primary">{eyebrow}</p>}
        <h2 ref={judul} tabIndex={-1} id={titleId} className={`outline-none font-serif tracking-tight text-balance ${compact ? 'text-xl' : 'text-2xl sm:text-3xl'}`}>{title}</h2>
        {subtitle && <p className={`mt-2 text-muted leading-relaxed text-pretty ${compact ? 'text-xs' : 'text-sm'}`}>{subtitle}</p>}
      </div>
      <button type="button" onClick={onClose} aria-label={`Tutup ${title}`} title={`Tutup ${title}`} className="shrink-0 p-2 rounded-lg text-muted hover:bg-surface-card hover:text-ink transition-colors focus-visible:ring-2 focus-visible:ring-primary/40"><X size={18} aria-hidden="true" /></button>
      </div>
      {tabs && <div className="mt-3 flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
        <nav aria-label={tabs.label} className="-mb-px flex gap-5 overflow-x-auto">
          {tabs.items.map(([kunci, teks]) => <button key={kunci} type="button" aria-current={tabs.aktif===kunci ? 'page' : undefined} disabled={tabs.disabled} onClick={() => tabs.onPilih(kunci)}
            className={`whitespace-nowrap border-b-2 pb-3 pt-1 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed ${tabs.aktif===kunci ? 'border-primary font-medium text-ink' : 'border-transparent text-muted hover:text-ink'}`}>{teks}</button>)}
        </nav>
        {aksi && <div className="pb-2.5">{aksi}</div>}
      </div>}
    </header>
    <div ref={content} className={`min-h-0 flex-1 overflow-y-auto overscroll-contain ${contentClassName}`}><Activity mode={open ? 'visible' : 'hidden'}>{children}</Activity></div>
    {footer && <footer className="shrink-0 border-t border-hairline bg-canvas px-5 py-3 sm:px-8">{footer}</footer>}
  </dialog>;
}
