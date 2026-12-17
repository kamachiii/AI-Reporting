import { useEffect } from 'react';
import ModalFrame from '../common/ModalFrame';

// Kerangka panel samping bersama (detail Aktivitas, detail Panggilan LLM, dst.): buka/tutup beranimasi, Escape,
// klik di luar panel. Isi dan header milik pemanggil.
// `id` kosong berarti tertutup; `contentRef` (opsional) digulir ke atas tiap `id` berubah.
export default function AuditDialogFrame({ id, titleId, expanded = false, contentRef, onClose, children }) {
  useEffect(() => {
    if (id && contentRef?.current) contentRef.current.scrollTop = 0;
  }, [id, contentRef]);
  return (
    <ModalFrame
      open={Boolean(id)}
      onClose={onClose}
      posisi="kanan"
      latar={15}
      labelId={titleId}
      panelClassName={`flex w-screen flex-col overflow-hidden border-l border-hairline bg-canvas text-ink shadow-xl ${expanded ? '' : 'lg:w-[min(560px,45vw)]'}`}
    >
      {children}
    </ModalFrame>
  );
}
