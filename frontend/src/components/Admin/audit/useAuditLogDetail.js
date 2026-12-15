import {useEffect,useState} from 'react';
import {api} from '../../../services/api';
import {auditRequest} from '../../../utils/auditRequest';

// Memuat detail satu log (endpoint detail). `muatUlang` memicu permintaan baru untuk id yang sama. `selesai` benar
// bila hasil (data atau galat) sudah untuk id + percobaan ini; data lama dari id lain tidak pernah dikembalikan.
export default function useAuditLogDetail(id) {
  const [version,setVersion]=useState(0);
  const [state,setState]=useState({key:null,data:null,error:''});
  const key=`${id}|${version}`;
  useEffect(()=>{
    if(!id) return;
    const request=auditRequest(signal=>api.getAuditLog(id,signal),data=>{
      if(String(data?.id)!==id) throw new Error('Invalid log detail');
      setState({key,data,error:''});
    },error=>setState({key,data:null,error:error?.response?.status===404 ? 'Log tidak ditemukan.' : 'Detail belum berhasil dimuat. Coba lagi.'}));
    return request.cancel;
  },[id,key]);
  const selesai=state.key===key;
  return {data:selesai ? state.data : null,error:selesai ? state.error : '',selesai,muatUlang:()=>setVersion(value=>value+1)};
}
