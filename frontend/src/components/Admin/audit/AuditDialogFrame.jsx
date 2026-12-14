import {useEffect,useRef} from 'react';

// Kerangka panel samping <dialog> bersama (detail Aktivitas, detail Panggilan LLM, dst.):
// buka/tutup beranimasi, Escape, klik di luar panel. Isi dan header milik pemanggil.
// `id` kosong berarti tertutup; `contentRef` (opsional) digulir ke atas tiap `id` berubah.
export default function AuditDialogFrame({id,titleId,expanded=false,contentRef,onClose,children}) {
  const dialog=useRef(null);
  // Panel samping ini memakai <dialog> bawaan browser, dan dialog itu hilang
  // seketika saat close(). Saat `id` dikosongkan, kelas .dialog-keluar dipasang
  // lebih dulu dan penutupan sebenarnya ditunda selama durasi animasinya.
  useEffect(()=>{
    const element=dialog.current;
    if(!element) return undefined;
    if(id){
      element.classList.remove('dialog-keluar');
      if(!element.open) element.showModal();
      if(contentRef?.current) contentRef.current.scrollTop=0;
      return undefined;
    }
    if(!element.open) return undefined;
    element.classList.add('dialog-keluar');
    const jeda=window.setTimeout(()=>{
      element.classList.remove('dialog-keluar');
      if(element.open) element.close();
    },180);
    return ()=>window.clearTimeout(jeda);
  },[id,contentRef]);
  return <dialog ref={dialog} aria-labelledby={titleId} onCancel={event=>{event.preventDefault();onClose();}} onClick={event=>{
    if(event.target!==dialog.current)return;
    const rect=dialog.current.getBoundingClientRect();if(event.clientX<rect.left || event.clientX>rect.right || event.clientY<rect.top || event.clientY>rect.bottom)onClose();
  }} className={`dialog-animasi fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-screen max-w-none overflow-hidden border-0 border-l border-hairline bg-canvas p-0 text-ink shadow-xl open:flex open:flex-col backdrop:bg-ink/15 ${expanded ? '' : 'lg:w-[min(560px,45vw)]'}`}>{children}</dialog>;
}
