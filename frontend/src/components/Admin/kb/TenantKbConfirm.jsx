import { useEffect, useRef } from 'react';
import { Trash2, RotateCcw } from 'lucide-react';

export default function TenantKbConfirm({title,message,confirmLabel='Hapus dari rancangan',destructive=true,onConfirm,onClose}) {
  const dialog=useRef(null);
  useEffect(()=>{
    const node=dialog.current,opener=document.activeElement;node.showModal();
    return ()=>{node.close();if(opener?.isConnected)opener.focus({preventScroll:true});};
  },[]);
  const Icon=destructive ? Trash2 : RotateCcw;
  return <dialog ref={dialog} aria-labelledby="kb-confirm-title" onCancel={e=>{e.preventDefault();e.stopPropagation();onClose();}} className="kb-confirm-dialog">
    <div className="kb-confirm-body"><span className="kb-confirm-icon"><Icon size={22} strokeWidth={1.6} aria-hidden="true" /></span><h3 id="kb-confirm-title">{title}</h3><p>{message}</p></div>
    <footer><button type="button" onClick={onClose} className="kb-button">Kembali</button><button type="button" onClick={()=>{onConfirm();onClose();}} className={`kb-button ${destructive ? 'kb-button-danger' : 'kb-button-primary'}`}>{confirmLabel}</button></footer>
  </dialog>;
}
