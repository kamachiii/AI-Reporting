import { useEffect, useRef, useState } from 'react';
import { Trash2, RotateCcw } from 'lucide-react';

export default function TenantKbConfirm({title,message,confirmLabel='Hapus dari rancangan',destructive=true,onConfirm,onClose}) {
  const dialog=useRef(null);
  // Dialog bawaan browser hilang seketika saat close(); kelas .dialog-keluar
  // menahannya sebentar supaya animasinya sempat berjalan. Karena itu komponen
  // ini menutup dirinya sendiri, bukan langsung memanggil onClose.
  const [menutup,setMenutup]=useState(false);
  useEffect(()=>{
    const node=dialog.current,opener=document.activeElement;node.showModal();
    return ()=>{node.close();if(opener?.isConnected)opener.focus({preventScroll:true});};
  },[]);
  const tutup=()=>{
    if(menutup)return;
    setMenutup(true);
    window.setTimeout(onClose,180);
  };
  const Icon=destructive ? Trash2 : RotateCcw;
  return <dialog ref={dialog} aria-labelledby="kb-confirm-title" onCancel={e=>{e.preventDefault();e.stopPropagation();onClose();}} className={`kb-confirm-dialog dialog-animasi${menutup ? ' dialog-keluar' : ''}`}>
    <div className="kb-confirm-body"><span className="kb-confirm-icon"><Icon size={22} strokeWidth={1.6} aria-hidden="true" /></span><h3 id="kb-confirm-title">{title}</h3><p>{message}</p></div>
    <footer><button type="button" onClick={tutup} className="kb-button">Kembali</button><button type="button" onClick={()=>{onConfirm();tutup();}} className={`kb-button ${destructive ? 'kb-button-danger' : 'kb-button-primary'}`}>{confirmLabel}</button></footer>
  </dialog>;
}
