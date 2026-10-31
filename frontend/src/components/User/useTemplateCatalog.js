import { useEffect, useState } from 'react';
import { api } from '../../services/api';

export default function useTemplateCatalog(open,version) {
  const [query,setQuery]=useState({q:'',sort:'updated',page:1});
  const [state,setState]=useState({key:null,data:null,error:''});
  const [retry,setRetry]=useState(0);
  const key=JSON.stringify([query,version,retry]);
  useEffect(()=>{
    if (!open) return;
    const abort=new AbortController();
    let active=true;
    const timer=setTimeout(()=>{
      api.listQuestionTemplates({...query,per_page:10},abort.signal).then(data=>{
        if (!Array.isArray(data?.data) || !Number.isInteger(data.total)) throw new Error('Invalid catalog');
        if (active) setState({key,data,error:''});
      }).catch(()=>{if (active) setState({key,data:null,error:'Daftar template belum berhasil dimuat. Coba muat ulang.'});});
    },query.q ? 250 : 0);
    return ()=>{active=false;clearTimeout(timer);abort.abort();};
  },[open,key,query]);
  const loading=state.key!==key;
  return {query,loading,data:loading ? null : state.data,error:loading ? '' : state.error,
    search:q=>setQuery(previous=>({...previous,q,page:1})),sort:sort=>setQuery(previous=>({...previous,sort,page:1})),
    page:page=>setQuery(previous=>({...previous,page})),reload:()=>setRetry(value=>value+1)};
}
