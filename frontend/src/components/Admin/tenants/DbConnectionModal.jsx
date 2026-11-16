import { useEffect, useRef, useState } from 'react';
import { X, Loader2, Check, Database, Server, KeyRound, LockKeyhole, ShieldCheck, ArrowRight, ArrowLeft, Eye, EyeOff, ChevronDown, AlertCircle } from 'lucide-react';
import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import ResourceError from '../common/ResourceError';
import { DATABASE_ENGINES, databaseForm, changeDatabaseEngine, changeDatabaseTls, databasePayload, databaseFormErrors } from '../../../utils/databaseSourceForm';
import './dbConnection.css';

const loadEngines=signal=>api.getDbEngines(signal);
const PROFILES={postgresql:{mark:'PG',short:'Postgres',detail:'SQL relasional',note:'Gunakan akun baca-saja pada skema yang dipilih.'},mysql:{mark:'MY',short:'MySQL',detail:'SQL relasional',note:'Cakupan mengikuti satu database yang dipilih.'},mariadb:{mark:'MA',short:'MariaDB',detail:'SQL relasional',note:'Cakupan mengikuti satu database yang dipilih.'},sqlserver:{mark:'SQL',short:'SQL Server',detail:'T-SQL',note:'Gunakan SQL login dengan SELECT dan SHOWPLAN. Windows/AD belum didukung.'},clickhouse:{mark:'CH',short:'ClickHouse',detail:'HTTP / HTTPS',note:'Gunakan endpoint HTTP/HTTPS, bukan port native 9000. Akun baca-saja memerlukan batas eksekusi.'}};
const TLS=[{value:'verify',title:'Verifikasi sertifikat',detail:'Terenkripsi; sertifikat server diperiksa memakai CA tepercaya di server aplikasi.',icon:ShieldCheck},{value:'require',title:'Enkripsi tanpa verifikasi',detail:'Terenkripsi, tetapi identitas server tidak diperiksa. Gunakan hanya bila verifikasi sertifikat belum bisa dilakukan.',icon:LockKeyhole},{value:'disable',title:'Tanpa TLS',detail:'Tanpa enkripsi. Hanya untuk koneksi lokal atau jaringan uji terisolasi.',icon:Server}];

function DiscardDialog({onClose,onDiscard}){
  const ref=useRef(null);
  useEffect(()=>{const node=ref.current,opener=document.activeElement;node.showModal();return ()=>{node.close();if(opener?.isConnected)opener.focus({preventScroll:true});};},[]);
  return <dialog ref={ref} aria-labelledby="db-discard-title" className="db-discard-dialog" onCancel={e=>{e.preventDefault();e.stopPropagation();onClose();}} onKeyDown={e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();onClose();}}}><h3 id="db-discard-title">Tinggalkan pengaturan?</h3><p>Isian yang belum disimpan akan dibuang. Database terdaftar tidak berubah.</p><footer><button type="button" onClick={onClose} className="db-action">Lanjut mengisi</button><button type="button" onClick={onDiscard} className="db-action db-action-primary">Buang isian</button></footer></dialog>;
}

function InputField({label,id,value,onChange,error,help,type='text',required=false,children,...props}){
  return <div className="db-field"><label htmlFor={id}>{label}{required && <span aria-hidden="true"> *</span>}</label><div className="db-input-wrap"><input id={id} value={value} onChange={onChange} type={type} required={required} aria-invalid={Boolean(error)} aria-describedby={error ? `${id}-error` : help ? `${id}-help` : undefined} {...props} />{children}</div>{error ? <p id={`${id}-error`} className="db-field-error">{error}</p> : help ? <p id={`${id}-help`} className="db-field-help">{help}</p> : null}</div>;
}

export default function DbConnectionModal({isOpen,onClose,onSave,editing,isSaving,returnFocusRef}){
  const isEdit=Boolean(editing);
  const [initial]=useState(()=>databaseForm(editing));
  const [form,setForm]=useState(initial);
  const [step,setStep]=useState(0);
  const [errors,setErrors]=useState({});
  const [saveError,setSaveError]=useState('');
  const [pending,setPending]=useState(false);
  const [discard,setDiscard]=useState(false);
  const [reveal,setReveal]=useState(false);
  const [menutup,setMenutup]=useState(false);
  const engines=useResource(loadEngines);
  const engine=DATABASE_ENGINES.find(e=>e.id===form.db_engine);
  const profile=PROFILES[form.db_engine];
  const installed=engines.data?.find(e=>e.id===form.db_engine);
  const dialog=useRef(null),pendingRef=useRef(false);
  const busy=isSaving || pending;
  const dirty=JSON.stringify(form)!==JSON.stringify(initial);
  const legacyAvailable=isEdit && initial.tls_mode==='legacy' && form.db_engine===initial.db_engine;
  useEffect(()=>{
    const node=dialog.current,opener=returnFocusRef?.current || document.activeElement;
    if(isOpen && node && !node.open){node.showModal();node.querySelector('#db-label')?.focus();}
    return ()=>{if(node?.open)node.close();requestAnimationFrame(()=>{if(opener?.isConnected)opener.focus({preventScroll:true});});};
  },[isOpen,returnFocusRef]);
  useEffect(()=>{const guard=e=>{if(dirty || busy){e.preventDefault();e.returnValue='';}};window.addEventListener('beforeunload',guard);return ()=>window.removeEventListener('beforeunload',guard);},[dirty,busy]);
  if(!isOpen)return null;
  const change=(key,value)=>{setForm(previous=>({...previous,[key]:value}));setErrors(previous=>({...previous,[key]:undefined}));setSaveError('');};
  // Dialog bawaan browser hilang seketika saat close(); kelas .dialog-keluar
  // menahan panelnya 180 ms lebih lama supaya animasinya sempat berjalan.
  const close=()=>{
    if(busy || pendingRef.current || menutup)return;
    if(dirty){setDiscard(true);return;}
    setMenutup(true);window.setTimeout(onClose,180);
  };
  const focusField=key=>requestAnimationFrame(()=>document.getElementById(({name:'db-label',db_host:'db-host',db_name:'db-name',db_port:'db-port',db_username:'db-username',db_password:'db-password'})[key])?.focus());
  const goStep=next=>{
    if(next===0){setStep(0);return;}
    const found=databaseFormErrors(form,{step:0,isEdit});setErrors(found);
    if(Object.keys(found).length){setStep(0);focusField(Object.keys(found)[0]);return;}
    setStep(1);requestAnimationFrame(()=>document.getElementById('db-username')?.focus());
  };
  const submit=async e=>{
    e.preventDefault();if(busy || pendingRef.current)return;
    if(step===0){goStep(1);return;}
    const found=databaseFormErrors(form,{step:1,isEdit});setErrors(found);
    if(Object.keys(found).length){const key=Object.keys(found)[0];if(['name','db_host','db_port','db_name'].includes(key))setStep(0);focusField(key);return;}
    if(engines.loading || engines.error || !installed){setSaveError('Ketersediaan engine belum dapat diperiksa. Muat ulang daftar engine.');return;}
    pendingRef.current=true;setPending(true);setSaveError('');
    try{
      const result=await onSave(databasePayload(form,editing?.id));
      if(result?.error)setSaveError(result.error);
    }catch(error){const detail=error.response?.data?.detail;setSaveError(typeof detail==='string' ? detail : 'Database belum tersimpan. Periksa isian lalu coba lagi.');}
    finally{pendingRef.current=false;setPending(false);}
  };
  const input=(key,id,label,props={})=><InputField key={id} id={id} label={label} value={form[key]} error={errors[key]} onChange={e=>change(key,e.target.value)} {...props} />;
  return <dialog ref={dialog} aria-labelledby="db-connection-title" aria-busy={Boolean(busy)} className={`db-setup-dialog dialog-animasi${menutup ? ' dialog-keluar' : ''}`} onCancel={e=>{e.preventDefault();e.stopPropagation();close();}} onKeyDownCapture={e=>{if(e.key==='Escape' && e.target.closest('dialog')===dialog.current){e.preventDefault();e.stopPropagation();close();}}}>
    <header className="db-setup-header"><div><p className="db-kicker">REGISTRY / SUMBER DATA</p><h3 id="db-connection-title">{isEdit ? 'Edit Database Terdaftar' : 'Daftarkan Database'}</h3><p>Simpan satu koneksi, lalu gunakan untuk cabang yang sesuai.</p></div><button type="button" onClick={close} disabled={busy} aria-label="Tutup" title="Tutup" className="db-icon-action"><X size={20} aria-hidden="true" /></button></header>
    <div className="db-setup-body">
      <aside className="db-engine-panel"><fieldset disabled={busy}><legend>Jenis database</legend><div className="db-engine-list">{DATABASE_ENGINES.map(item=><label key={item.id} className={`db-engine-choice ${form.db_engine===item.id ? 'is-selected' : ''}`}><input type="radio" name="db-engine" aria-label={item.name} checked={form.db_engine===item.id} onChange={()=>{setForm(changeDatabaseEngine(form,item.id));setErrors({});setSaveError('');}} /><span className="db-engine-mark" aria-hidden="true">{PROFILES[item.id].mark}</span><span className="db-engine-copy"><strong>{item.name}</strong><small>{PROFILES[item.id].detail}</small></span><Check className="db-engine-check" size={15} aria-hidden="true" /></label>)}</div></fieldset>
        <div className="db-endpoint-card"><p className="db-kicker">RINGKASAN SUMBER</p><strong>{form.name || 'Koneksi baru'}</strong><span>{form.db_host || 'host'}<span className="text-muted">:{form.db_port}</span></span><span><Database size={13} aria-hidden="true" />{form.db_name || 'Nama database belum diisi'}</span><small>{form.tls_mode==='verify' ? 'TLS · sertifikat diverifikasi' : form.tls_mode==='require' ? 'TLS · tanpa verifikasi sertifikat' : form.tls_mode==='legacy' ? 'Opsi koneksi existing' : 'Koneksi tanpa TLS'}</small></div>
        <p className="db-profile-note">{profile.note}</p>
      </aside>
      <div className="db-setup-main">
        <nav className="db-setup-steps" aria-label="Langkah pendaftaran database">{[[0,'Koneksi',Server],[1,'Akun & keamanan',KeyRound]].map(([value,title,Icon])=><button key={value} type="button" disabled={busy} aria-current={step===value?'step':undefined} onClick={()=>goStep(value)}><span className="db-step-number">{value+1}</span><Icon size={15} aria-hidden="true" />{title}</button>)}</nav>
        <form id="db-connection-form" onSubmit={submit} noValidate className="db-setup-form">
          <fieldset disabled={busy} className="min-w-0">
          {engines.error && <ResourceError title="Daftar engine belum dapat dimuat." onRetry={engines.reload} />}
          <div className="db-driver-status" role="status">{engines.loading ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : installed?.available ? <Check size={14} aria-hidden="true" /> : <AlertCircle size={14} aria-hidden="true" />}<span>{engines.loading ? 'Memeriksa driver…' : installed?.available ? `Driver ${engine.name} tersedia` : installed ? `Driver ${installed.driver} belum siap di server aplikasi` : 'Status driver belum tersedia'}<small>Koneksi dan skema diperiksa terpisah setelah pendaftaran.</small></span></div>
          {step===0 ? <>
            <div className="db-form-intro"><h4>Kenali sumber datanya</h4><p>Beri nama yang mudah ditemukan, lalu tentukan alamat server dan database.</p></div>
            {input('name','db-label','Nama koneksi',{required:true,placeholder:'Mis. DMS Cabang Pusat',help:'Nama ini ditampilkan saat admin memilih database untuk cabang.'})}
            <div className="db-host-grid">{input('db_host','db-host','Host',{required:true,placeholder:'localhost atau alamat server',autoCapitalize:'none',spellCheck:false})}{input('db_port','db-port','Port',{required:true,type:'number',min:1,max:65535,inputMode:'numeric'})}</div>
            <div className="db-field-grid">{input('db_name','db-name','Nama Database',{required:true,placeholder:'Mis. dealer_dms',autoCapitalize:'none',spellCheck:false})}{engine.schema ? input('schemas','db-schemas','Cakupan skema',{placeholder:engine.schema,help:'Pisahkan dengan koma. Skema pertama menjadi bawaan.',spellCheck:false}) : <div className="db-scope-card"><span>Cakupan sumber</span><strong>{form.db_name || 'Satu database terpilih'}</strong><small>Tabel mengikuti database yang Anda isi.</small></div>}</div>
            {form.db_engine==='clickhouse' && <p className="db-inline-note"><Server size={15} aria-hidden="true" />HTTP 8123 / HTTPS 8443. Port native 9000 tidak dipakai.</p>}
          </> : <>
            <div className="db-form-intro"><h4>Akun dan perlindungan koneksi</h4><p>Gunakan akun database dengan akses baca yang sesuai.</p></div>
            <div className="db-field-grid">{input('db_username','db-username','Username',{required:true,placeholder:'Akun baca-saja',autoComplete:'off',autoCapitalize:'none',spellCheck:false})}<InputField id="db-password" label="Password" value={form.db_password} onChange={e=>change('db_password',e.target.value)} type={reveal?'text':'password'} error={errors.db_password} required={!isEdit} autoComplete="new-password" className="db-password-input" placeholder={isEdit?'Tetap gunakan password tersimpan':'Masukkan password'} help={isEdit?'Kosongkan untuk mempertahankan password tersimpan.':undefined}><button type="button" onClick={()=>setReveal(v=>!v)} aria-label={reveal?'Sembunyikan password':'Tampilkan password'} title={reveal?'Sembunyikan password':'Tampilkan password'} className="db-password-toggle">{reveal?<EyeOff size={16} aria-hidden="true" />:<Eye size={16} aria-hidden="true" />}</button></InputField></div>
            <fieldset className="db-tls-fieldset"><legend>Keamanan koneksi</legend><div className="db-tls-options">{legacyAvailable && <label className={`db-tls-option ${form.tls_mode==='legacy'?'is-selected':''}`}><input type="radio" name="db-tls" checked={form.tls_mode==='legacy'} onChange={()=>setForm(previous=>({...previous,tls_mode:'legacy',ca_file:initial.ca_file,server_hostname:initial.server_hostname,db_port:previous.db_engine==='clickhouse' && [8123,8443].includes(Number(previous.db_port)) ? initial.db_port : previous.db_port}))} /><span><strong>Pertahankan konfigurasi existing</strong><small>Pilih mode di bawah hanya jika ingin mengubah konfigurasi TLS.</small></span></label>}{TLS.map(({value,title,detail,icon:Icon})=><label key={value} className={`db-tls-option ${form.tls_mode===value?'is-selected':''}`}><input type="radio" name="db-tls" value={value} checked={form.tls_mode===value} onChange={()=>setForm(changeDatabaseTls(form,value))} /><Icon size={17} aria-hidden="true" /><span><strong>{title}</strong><small>{detail}</small></span></label>)}</div></fieldset>
            <details className="db-certificate-options"><summary>Sertifikat dan nama server<ChevronDown size={14} aria-hidden="true" /></summary><div>{form.tls_mode==='legacy' ? <p className="db-field-help">Pilih mode TLS untuk mengubah pengaturan sertifikat. Konfigurasi existing tetap dipertahankan.</p> : form.db_engine==='sqlserver' ? form.tls_mode==='verify' ? <>{input('server_hostname','db-server-hostname','Nama server pada sertifikat',{help:'Opsional. SQL Server memakai trust store sistem operasi dan tidak memakai berkas CA. Isi hanya bila nama pada sertifikat berbeda dari Host.'})}<p className="db-certificate-status">Verifikasi memakai trust store sistem operasi</p></> : <p className="db-field-help">Mode ini tidak memeriksa identitas server. Nama server pada sertifikat dan CA tidak digunakan.</p> : form.tls_mode!=='verify' ? <p className="db-field-help">Mode ini tidak memakai berkas CA dan tidak memeriksa identitas server, jadi isian CA tidak ditampilkan. Pilih Verifikasi sertifikat bila CA privat perlu dipakai.</p> : <>{input('ca_file','db-ca-file','Berkas CA privat (opsional)',{help:'Biarkan kosong untuk memakai CA yang sudah tepercaya di server aplikasi. Isi hanya bila database memakai CA privat: minta operator memasang berkasnya di server backend, lalu masukkan path yang diberikan.'})}<p className="db-certificate-status">{form.ca_file.trim() ? 'Path CA khusus diatur' : 'Memakai CA tepercaya sistem'}</p></>}</div></details>
          </>}
          </fieldset>
          {saveError && <div role="alert" className="db-save-error"><AlertCircle size={17} aria-hidden="true" /><p>{saveError}</p></div>}
        </form>
      </div>
    </div>
    <footer className="db-setup-footer"><p><LockKeyhole size={14} aria-hidden="true" /><span>Kredensial disimpan terenkripsi.<br /><small>Pendaftaran belum membuktikan koneksi berhasil.</small></span></p><div><button type="button" disabled={busy} onClick={step===0?close:()=>goStep(0)} className="db-action">{step===0?'Batal':<><ArrowLeft size={14} aria-hidden="true" />Sebelumnya</>}</button><button type="submit" form="db-connection-form" disabled={busy || Boolean(engines.error) || engines.loading} className="db-action db-action-primary">{busy ? <Loader2 size={15} className="animate-spin" aria-hidden="true" />:null}{step===0?<>Selanjutnya<ArrowRight size={15} aria-hidden="true" /></>:isEdit?'Simpan Perubahan':'Daftarkan'}</button></div></footer>
    {discard && <DiscardDialog onClose={()=>setDiscard(false)} onDiscard={onClose} />}
  </dialog>;
}
