import {useCallback,useState} from 'react';
import {auditListKey} from '../../../utils/auditLog';
import useRestoreFocus from './useRestoreFocus';

// Baris terpilih pada daftar log turunan (Aktivitas, Panggilan LLM, Query SQL). Pilihan hanya hidup selama
// cakupan daftarnya sama; id baris dipegang di state, bukan di URL. Mengembalikan juga pemulihan fokus untuk
// panel detail: `fallback` dipasang pada elemen cadangan, `open(id,event)` membuka, `close()` menutup.
export default function useBarisTerpilih(scope) {
  const listKey=auditListKey(scope),[pilih,setPilih]=useState({key:'',id:''});
  const selectedId=pilih.key===listKey ? pilih.id : '';
  const {fallback,remember}=useRestoreFocus(selectedId);
  const open=useCallback((id,event)=>{remember(event);setPilih({key:listKey,id});},[listKey,remember]);
  const close=useCallback(()=>setPilih({key:listKey,id:''}),[listKey]);
  return {selectedId,fallback,open,close};
}
