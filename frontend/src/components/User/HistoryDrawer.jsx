import { useEffect, useRef } from 'react';

/** Small screens use the native modal focus/Escape behavior, without shrinking chat. */
export default function HistoryDrawer({ compact, onClose, children }) {
  const dialog=useRef(null);
  useEffect(()=>{
    if (!compact || !dialog.current) return;
    const node=dialog.current;
    node.showModal();
    return ()=>node.close();
  },[compact]);
  if (!compact) return children;
  return <dialog ref={dialog} aria-label="Riwayat percakapan" onCancel={onClose}
    onClick={event=>{if(event.target===event.currentTarget)onClose();}}
    className="m-0 h-dvh max-h-none w-72 max-w-[calc(100vw-1rem)] border-0 bg-canvas p-0 text-ink backdrop:bg-ink/35">
    {children}
  </dialog>;
}
