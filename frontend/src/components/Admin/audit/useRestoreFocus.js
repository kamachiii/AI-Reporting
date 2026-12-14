import {useCallback,useLayoutEffect,useRef} from 'react';

// Pemulihan fokus saat panel detail ditutup, dipakai tab Aktivitas, Panggilan LLM, dan Query SQL.
// `selectedId` kosong berarti detail tertutup. `remember(event)` dipanggil saat baris dibuka;
// `fallback` dipasang pada elemen (tabIndex -1) yang menerima fokus bila pembuka sudah lepas dari DOM.
export default function useRestoreFocus(selectedId) {
  const opener=useRef(null),fallback=useRef(null),sebelumnya=useRef(selectedId);
  useLayoutEffect(()=>{
    // Pulihkan fokus hanya setelah dialog dilepas, agar fokus asli dialog tidak membatalkannya
    // (transisi router bisa commit setelah requestAnimationFrame).
    if(sebelumnya.current && !selectedId)(opener.current?.isConnected ? opener.current : fallback.current)?.focus({preventScroll:true});
    sebelumnya.current=selectedId;
  },[selectedId]);
  const remember=useCallback(event=>{opener.current=event.currentTarget;},[]);
  return {fallback,remember};
}
