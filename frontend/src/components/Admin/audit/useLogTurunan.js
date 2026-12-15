import {useEffect,useState} from 'react';
import {api} from '../../../services/api';
import {auditListKey} from '../../../utils/auditLog';
import {auditRequest} from '../../../utils/auditRequest';

// Pemuat per jenis log turunan; fungsi modul, jadi identitasnya tetap antar render.
const PENGAMBIL={
  llm:(params,signal)=>api.getAuditLogsLlm(params,signal),
  sql:(params,signal)=>api.getAuditLogsSql(params,signal),
  admin:(params,signal)=>api.getAuditLogsAdmin(params,signal),
};

// Hook generik daftar log turunan (`jenis`: 'llm' | 'sql' | 'admin'), pola useAuditLogs:
// memuat satu halaman (20 baris) sesuai cakupan URL.
// Data lama dipertahankan selama pemuatan ulang gagal pada cakupan yang sama.
export default function useLogTurunan(jenis,scope) {
  const fetcher=PENGAMBIL[jenis];
  const listKey=auditListKey(scope);
  const [version,setVersion]=useState(0);
  const key=`${listKey}|${version}`;
  const [state,setState]=useState({key:null,listKey:null,data:null,error:''});
  const [options,setOptions]=useState({data:null,error:''});
  useEffect(()=>{
    const params=new URLSearchParams(listKey);params.set('per_page','20');
    const request=auditRequest(signal=>fetcher(params,signal),data=>{
      if(!Array.isArray(data?.data) || !Number.isFinite(data.total)) throw new Error('Invalid audit response');
      setState({key,listKey,data,error:''});
    },()=>setState(previous=>({key,listKey,data:previous.listKey===listKey ? previous.data : null,error:'Log belum berhasil dimuat. Coba muat ulang.'})));
    return request.cancel;
  },[key,listKey,fetcher]);
  useEffect(()=>{
    const request=auditRequest(signal=>api.getAuditLogOptions(signal,'cabang'),data=>setOptions({data,error:''}),()=>setOptions({data:null,error:'Pilihan filter belum berhasil dimuat.'}));
    return request.cancel;
  },[version]);
  const data=state.listKey===listKey ? state.data : null;
  return {data,loading:state.key!==key,error:state.key===key ? state.error : '',options:options.data,optionsError:options.error,
    refresh:()=>setVersion(value=>value+1)};
}
