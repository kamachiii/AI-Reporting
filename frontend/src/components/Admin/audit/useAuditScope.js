import {useCallback,useLayoutEffect,useMemo,useRef} from 'react';
import {useSearchParams} from 'react-router-dom';
import {auditScope,auditParams,auditChange} from '../../../utils/auditLog';

// Cakupan log hidup di URL. `pendingScope` menyimpan perubahan yang sudah
// diminta tetapi belum dirender router, supaya dua perubahan berurutan tidak
// saling menimpa.
export default function useAuditScope(jenis) {
  const [params,setParams]=useSearchParams();
  const query=params.toString();
  const scope=useMemo(()=>auditScope(new URLSearchParams(query),jenis),[query,jenis]);
  const pendingScope=useRef(scope);
  useLayoutEffect(()=>{pendingScope.current=scope;},[scope]);
  const change=useCallback(update=>{
    const base=pendingScope.current;
    const value=auditChange(base,typeof update==='function' ? update(base) : update),next=auditParams(value);
    if(next.toString()!==auditParams(base).toString()){
      // Preserve a second filter change while the first router transition is
      // pending, rather than reconstructing it from the previous render.
      pendingScope.current=value;setParams(next);
    }
  },[setParams]);
  const reset=useCallback(()=>{const value=auditScope(new URLSearchParams(),jenis);pendingScope.current=value;setParams(auditParams(value));},[setParams,jenis]);
  const sort=useCallback((key,direction)=>change(base=>({sort_by:key,sort_dir:direction || (base.sort_by===key && base.sort_dir==='asc' ? 'desc' : 'asc')})),[change]);
  const page=useCallback(value=>change({page:value}),[change]);
  return {scope,change,reset,sort,page};
}
