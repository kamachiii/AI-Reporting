import { useEffect, useRef, useState } from 'react';
import { X, Plus, Trash2, ArrowRight } from 'lucide-react';
import { entryValues } from '../../../utils/tenantKb';
import TenantKbConfirm from './TenantKbConfirm';
import PemilihData from '../common/PemilihData';

const DIALEK_SQL = [['postgresql','PostgreSQL'],['mysql','MySQL'],['mariadb','MariaDB'],['sqlserver','SQL Server'],['clickhouse','ClickHouse']].map(([value,label])=>({value,label,hint:value}));

const CONTENT={
  glossary:{title:'definisi',guide:'Definisi yang tidak ambigu',points:['Sebutkan sumber tabel/kolom yang digunakan.','Tuliskan rumus, dasar tanggal, filter, dan pengecualiannya.','Cantumkan acuan yang telah dikonfirmasi pemilik data.']},
  knowledge_items:{title:'dokumen atau contoh SQL',guide:'Sumber yang dapat ditelusuri',points:['Gunakan aturan yang telah dikonfirmasi.','Contoh SQL harus mengikuti dialek sumber tenant.','Catat laporan, pengesah, atau versi pada referensi sumber.']},
  catatan_kolom:{title:'catatan kolom',guide:'Konteks untuk kolom',points:['Salin nama tabel.kolom persis dari sumber.','Jelaskan satuan, arti tanggal, dan kondisi khusus.','Bedakan NULL dengan nilai nol.']},
  nilai_map:{title:'pemetaan kode',guide:'Kode bukan dugaan',points:['Gunakan nilai persis yang tersimpan.','Kode 0 tetap merupakan nilai yang sah.','Masukkan arti yang sudah dikonfirmasi, bukan disimpulkan dari urutan angka.']},
  relasi_tabel:{title:'hubungan tabel',guide:'Relasi yang terbukti',points:['Gunakan pasangan kolom yang telah diperiksa.','Periksa apakah satu baris mempunyai beberapa pasangan.','Jangan menganggap nama kolom yang sama sebagai bukti relasi.']},
  contoh_tanya:{title:'pertanyaan acuan',guide:'Contoh yang membantu AI',points:['Tulis pertanyaan yang sering digunakan admin.','Lengkapi sumber dan agregasi bila sudah jelas.','Periode bersifat opsional; contoh tidak perlu dipaksa memakai tahun.']},
};

function Field({label,name,values,setValues,area=false,help,required=false,mono=false,rows=4}) {
  const Control=area ? 'textarea' : 'input';
  return <label className="block min-w-0 space-y-1.5">
    <span className="text-sm font-medium text-ink">{label}{required && <span className="text-primary" aria-hidden="true"> *</span>}</span>
    <Control value={values[name] ?? ''} onChange={e=>setValues(v=>({...v,[name]:e.target.value}))} required={required}
      rows={area ? rows : undefined} spellCheck={!mono} className={`w-full rounded-lg border border-hairline bg-surface px-3 py-2.5 text-sm text-ink placeholder:text-muted-soft ${mono ? 'font-mono' : ''}`} />
    {help && <span className="block text-xs leading-relaxed text-muted">{help}</span>}
  </label>;
}

export default function TenantKbEntryDialog({section,record,branch,engine,onClose,onApply}) {
  const [initial]=useState(()=>entryValues(section.key,record,engine));
  const [values,setValues]=useState(initial);
  const [error,setError]=useState('');
  const [discard,setDiscard]=useState(false);
  const content=CONTENT[section.key];
  const dialog=useRef(null);
  const dirty=JSON.stringify(values)!==JSON.stringify(initial);
  useEffect(()=>{
    const element=dialog.current,opener=document.activeElement;
    element.showModal();
    element.querySelector('input:not([type="radio"]),textarea')?.focus();
    return ()=>{element.close();if(opener?.isConnected)opener.focus({preventScroll:true});};
  },[]);
  // Dialog bawaan browser hilang seketika saat close(); saat menutup, kelas
  // .dialog-keluar dipasang lebih dulu dan onClose ditunda selama animasinya.
  const [menutup,setMenutup]=useState(false);
  const tutupDialog=()=>{
    if(menutup)return;
    setMenutup(true);
    window.setTimeout(onClose,180);
  };
  const close=()=>{if(dirty)setDiscard(true);else tutupDialog();};
  const submit=e=>{
    e.preventDefault();
    try{onApply(values);tutupDialog();}catch(problem){setError(problem.message);}
  };
  const field=props=><Field {...props} values={values} setValues={setValues} />;
  return <dialog ref={dialog} aria-labelledby="kb-entry-title" onCancel={e=>{e.preventDefault();e.stopPropagation();close();}}
    className={`kb-entry-dialog dialog-animasi${menutup ? ' dialog-keluar' : ''}`}>
    <header className="kb-dialog-head">
      <div><p className="kb-eyebrow">{branch} <span aria-hidden="true">/</span> {section.label}</p>
        <h3 id="kb-entry-title">{record ? 'Edit' : 'Tambah'} {content.title}</h3></div>
      <button type="button" onClick={close} title="Tutup editor" aria-label="Tutup editor" className="kb-icon-button"><X size={18} aria-hidden="true" /></button>
    </header>
    <div className="kb-entry-layout">
    <form id="kb-entry-form" onSubmit={submit} className="kb-entry-form space-y-5">
      {section.key==='glossary' && <>
        {field({label:'Istilah atau nama metrik',name:'istilah',required:true,help:'Gunakan nama yang dipakai pada laporan, misalnya “Omzet penjualan”.'})}
        {field({label:'Definisi & perhitungan',name:'arti',required:true,area:true,rows:7,help:'Isi definisi yang lengkap; tuliskan sumber dan batas perhitungannya.'})}
      </>}
      {section.key==='catatan_kolom' && <>
        {field({label:'Tabel.kolom',name:'column',required:true,mono:true,help:'Pertahankan ejaan dan huruf besar/kecil dari sumber.'})}
        {field({label:'Catatan penggunaan',name:'note',required:true,area:true,rows:6})}
      </>}
      {section.key==='nilai_map' && <>
        {field({label:'Tabel.kolom yang berisi kode',name:'column',required:true,mono:true})}
        <fieldset className="space-y-3"><legend className="mb-2 text-sm font-medium">Kode dan maknanya</legend>
          {(values.values || []).map((pair,i)=><div key={i} className="flex items-start gap-2">
            <label className="w-24 shrink-0"><span className="sr-only">Kode {i+1}</span><input required value={pair.code} placeholder="Kode"
              onChange={e=>setValues(v=>({...v,values:v.values.map((p,j)=>j===i ? {...p,code:e.target.value} : p)}))} className="w-full rounded-lg border border-hairline bg-surface px-3 py-2.5 text-sm font-mono" /></label>
            <label className="min-w-0 flex-1"><span className="sr-only">Makna {i+1}</span><input required value={pair.meaning} placeholder="Makna yang dikonfirmasi"
              onChange={e=>setValues(v=>({...v,values:v.values.map((p,j)=>j===i ? {...p,meaning:e.target.value} : p)}))} className="w-full rounded-lg border border-hairline bg-surface px-3 py-2.5 text-sm" /></label>
            <button type="button" title={`Hapus kode ${i+1}`} aria-label={`Hapus kode ${i+1}`} onClick={()=>setValues(v=>({...v,values:v.values.filter((_,j)=>j!==i)}))} className="rounded-lg p-2.5 text-muted hover:text-error"><Trash2 size={17} aria-hidden="true" /></button>
          </div>)}
          <button type="button" onClick={()=>setValues(v=>({...v,values:[...v.values,{code:'',meaning:''}]}))} className="inline-flex items-center gap-2 rounded-lg border border-hairline px-3 py-2 text-sm"><Plus size={15} aria-hidden="true" />Tambah kode</button>
        </fieldset>
      </>}
      {section.key==='relasi_tabel' && <>
        <div className="grid gap-4 sm:grid-cols-2">{field({label:'Tabel asal',name:'tabel',required:true,mono:true})}{field({label:'Kolom asal',name:'kolom',required:true,mono:true})}</div>
        <div className="flex items-center gap-2 text-xs text-muted"><ArrowRight size={15} aria-hidden="true" />Merujuk ke</div>
        <div className="grid gap-4 sm:grid-cols-2">{field({label:'Tabel tujuan',name:'merujuk_tabel',required:true,mono:true})}{field({label:'Kolom tujuan',name:'merujuk_kolom',required:true,mono:true})}</div>
        <p className="rounded-lg border border-hairline bg-surface-soft p-3 text-xs leading-relaxed text-muted">Form ini mencatat pasangan kolom. Pastikan hubungan dan kemungkinan beberapa baris pasangan sudah diperiksa pada sumber.</p>
      </>}
      {section.key==='contoh_tanya' && <>
        {field({label:'Pertanyaan',name:'tanya',required:true,area:true,rows:3})}
        {field({label:'Tabel terkait',name:'tables',help:'Opsional. Pisahkan beberapa nama dengan koma.',mono:true})}
        {field({label:'Agregasi',name:'agg',help:'Opsional. Gunakan perhitungan yang sudah disahkan.',mono:true})}
        {field({label:'Cakupan waktu',name:'time_range',help:'Opsional. Tidak perlu memaksa semua contoh memakai tahun tertentu.'})}
      </>}
      {section.key==='knowledge_items' && <>
        <fieldset><legend className="mb-2 text-sm font-medium">Jenis pengetahuan</legend><div className="grid grid-cols-2 gap-2">{[['text','Dokumen / aturan'],['example','Contoh SQL']].map(([kind,label])=><label key={kind} className={`flex items-center gap-2 rounded-lg border p-3 text-sm ${values.kind===kind ? 'border-primary bg-primary/5' : 'border-hairline bg-surface'}`}><input type="radio" name="kind" value={kind} checked={values.kind===kind} onChange={()=>setValues(v=>({...v,kind}))} />{label}</label>)}</div></fieldset>
        {values.kind==='example' && field({label:'Pertanyaan contoh',name:'question',required:true,area:true,rows:2})}
        {field({label:'Isi dokumen / penjelasan',name:'content',required:true,area:true,rows:6,help:'Hanya masukkan aturan yang dapat dipertanggungjawabkan. Simpan draft bisnis yang belum disahkan di luar KB aktif.'})}
        {values.kind==='example' && <>
          <div className="block space-y-1.5 text-sm font-medium"><span className="block">Dialek SQL</span><PemilihData label="Dialek SQL" judul="Pilih dialek SQL" nilai={values.db_engine} cadangan="Pilih dialek" pilihan={DIALEK_SQL} onPilih={nilai=>setValues(v=>({...v,db_engine:nilai}))} cariPlaceholder="Cari dialek" kelasTombol="w-full py-2.5 font-normal" /></div>
          {field({label:'Contoh SQL',name:'sql_example',required:true,area:true,rows:8,mono:true,help:'Contoh referensi untuk AI; menyimpan tidak menjalankan query. Pemeriksaan struktur KB belum membuktikan SQL benar.'})}
        </>}
        {field({label:'Referensi sumber',name:'source_reference',help:'Opsional. Nama laporan/menu, pengesah, versi, atau tanggal berlaku.'})}
      </>}
      {error && <p role="alert" className="rounded-lg border border-error/20 bg-error/5 p-3 text-sm text-error">{error}</p>}
    </form>
    <aside className="kb-entry-guide"><div className="kb-entry-guide-inner"><h4>{content.guide}</h4><p>{section.example}</p><ol>{content.points.map(point=><li key={point}>{point}</li>)}</ol><small>Entri masuk ke rancangan terlebih dahulu. Gunakan <strong>Simpan perubahan</strong> pada halaman utama untuk menyimpannya ke server.</small></div></aside>
    </div>
    <footer className="kb-entry-dialog-footer">
      <p>{dirty ? 'Perubahan pada entri ini belum diterapkan.' : 'Belum disimpan ke server.'}</p>
      <div className="flex gap-2"><button type="button" onClick={close} className="kb-button">Batal</button><button type="submit" form="kb-entry-form" aria-label="Terapkan ke rancangan" className="kb-button kb-button-primary">{record ? 'Terapkan perubahan' : 'Tambahkan'}</button></div>
    </footer>
    {discard && <TenantKbConfirm title="Batalkan edit entri?" message="Isian yang belum diterapkan pada entri ini akan dibuang. Entri lain dalam rancangan tetap tersedia." confirmLabel="Buang isian" destructive={false} onClose={()=>setDiscard(false)} onConfirm={onClose} />}
  </dialog>;
}
