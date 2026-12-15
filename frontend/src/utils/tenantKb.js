export const KB_SECTIONS = [
  {key:'glossary',label:'Definisi & metrik',hint:'Tetapkan arti istilah, rumus, dasar tanggal, dan transaksi yang dihitung.',empty:'Mulai dari istilah yang sering ditanyakan',example:'Misalnya omzet, kunjungan, atau pembelian. Tuliskan definisi yang telah dikonfirmasi.'},
  {key:'knowledge_items',label:'Dokumen & contoh SQL',hint:'Simpan aturan bisnis bersumber dan contoh query sesuai dialek tenant.',empty:'Belum ada dokumen atau contoh SQL',example:'Tambahkan aturan yang disahkan atau contoh SQL yang sudah diperiksa. SQL di sini tidak dijalankan oleh editor.'},
  {key:'catatan_kolom',label:'Catatan kolom',hint:'Jelaskan arti kolom, satuan, penggunaan tanggal, atau kondisi khusus.',empty:'Beri konteks pada kolom yang ambigu',example:'Misalnya kapan memakai tanggal invoice dan bagaimana memperlakukan tanggal NULL.'},
  {key:'nilai_map',label:'Arti kode',hint:'Petakan nilai tersimpan ke makna bisnis yang sudah dikonfirmasi.',empty:'Belum ada pemetaan kode',example:'Isi kode persis dari sumber beserta artinya. Kode 0 tetap merupakan nilai yang sah.'},
  {key:'relasi_tabel',label:'Hubungan tabel',hint:'Catat pasangan kolom relasi yang telah dibuktikan. Relasi bukan izin akses.',empty:'Belum ada hubungan tabel tambahan',example:'Gunakan kunci dan arah hubungan yang benar; nama kolom yang sama belum membuktikan relasi.'},
  {key:'contoh_tanya',label:'Pertanyaan acuan',hint:'Bantu AI mengenali pertanyaan, sumber, agregasi, dan periode yang sesuai.',empty:'Belum ada pertanyaan acuan',example:'Pertanyaan acuan memberi konteks; tidak menggantikan pembuatan SQL oleh AI.'},
];
export const ACCESS_KEYS=['tabel_diizinkan','tabel_dilarang','kolom_dikecualikan'];
const required=(value,label)=>{
  if(typeof value!=='string' || !value.trim())throw new Error(`${label} wajib diisi.`);
  return value.trim();
};
export function parseKbObject(text) {
  const value=JSON.parse(text);
  if(!value || Array.isArray(value) || typeof value!=='object')throw new Error('KB harus berupa objek JSON.');
  return value;
}
export function kbEntries(kb,key) {
  const source=kb?.[key];
  const entries=Array.isArray(source) ? source.map((entry,index)=>({key:index,entry}))
    : source && typeof source==='object' ? Object.entries(source).map(([name,entry])=>({key:name,entry})) : [];
  return entries.map(record=>{
    const {entry}=record;
    const title=key==='glossary' ? entry.istilah : key==='knowledge_items' ? (entry.question || entry.content?.split('\n')[0])
      : key==='relasi_tabel' ? `${entry.tabel}.${entry.kolom} → ${entry.merujuk_tabel}.${entry.merujuk_kolom}`
      : key==='contoh_tanya' ? entry.tanya : record.key;
    const summary=key==='glossary' ? entry.arti : key==='knowledge_items' ? entry.content
      : key==='nilai_map' ? Object.entries(entry).map(([k,v])=>`${k}: ${v}`).join(' · ')
      : key==='contoh_tanya' ? [entry.tabel?.join(', '),entry.agg,entry.time_range].filter(Boolean).join(' · ')
      : key==='relasi_tabel' ? 'Relasi tambahan tenant' : entry;
    return {...record,title:title || 'Tanpa judul',summary:summary || '',search:JSON.stringify([title,summary,entry]).toLocaleLowerCase('id-ID')};
  });
}
export function entryValues(key,record,engine='postgresql') {
  const e=record?.entry || {};
  if(key==='catatan_kolom')return {column:record?.key || '',note:record?.entry || ''};
  if(key==='nilai_map')return {column:record?.key || '',values:record ? Object.entries(e).map(([code,meaning])=>({code,meaning})) : [{code:'',meaning:''}]};
  if(key==='knowledge_items')return {...e,kind:e.kind || 'text',content:e.content || '',question:e.question || '',sql_example:e.sql_example || '',db_engine:record ? e.metadata?.db_engine || 'postgresql' : engine,source_reference:e.metadata?.source_reference || ''};
  if(key==='contoh_tanya')return {...e,tables:e.tabel?.join(', ') || ''};
  return {...e};
}
export function writeKbEntry(kb,key,recordKey,values,{branch,id}=/** @type {{ branch?: any, id?: any }} */ ({})) {
  const previous=kb[key];
  /** @type {Record<string, any>} */
  let entry;
  if(key==='glossary')entry={istilah:required(values.istilah,'Istilah'),arti:required(values.arti,'Definisi')};
  else if(key==='catatan_kolom' || key==='nilai_map') {
    const name=required(values.column,'Tabel.kolom');
    if(name!==recordKey && Object.hasOwn(previous || {},name))throw new Error('Nama tabel.kolom sudah ada. Edit entri tersebut.');
    let value;
    if(key==='catatan_kolom')value=required(values.note,'Catatan');
    else {
      if(!values.values?.length)throw new Error('Minimal satu kode wajib diisi.');
      value={};
      for(const pair of values.values){
        const code=required(pair.code,'Kode');
        if(Object.hasOwn(value,code))throw new Error(`Kode duplikat: ${code}.`);
        Object.defineProperty(value,code,{value:required(pair.meaning,'Makna kode'),enumerable:true,writable:true,configurable:true});
      }
    }
    const next={...(previous || {})};
    if(recordKey!==null)delete next[recordKey];
    Object.defineProperty(next,name,{value,enumerable:true,writable:true,configurable:true});
    return {...kb,[key]:next};
  } else if(key==='relasi_tabel') {
    entry=Object.fromEntries(['tabel','kolom','merujuk_tabel','merujuk_kolom'].map(field=>[field,required(values[field],field)]));
  } else if(key==='contoh_tanya') {
    entry={tanya:required(values.tanya,'Pertanyaan')};
    if(values.tables?.trim())entry.tabel=values.tables.split(/[,\n]/).map(v=>v.trim()).filter(Boolean);
    for(const field of ['agg','time_range'])if(values[field]?.trim())entry[field]=values[field].trim();
  } else if(key==='knowledge_items') {
    const old=recordKey!==null ? previous[recordKey] : null;
    entry={...(old || {}),id:old?.id || required(id,'ID'),kind:values.kind,content:required(values.content,'Isi dokumen'),metadata:{...(old?.metadata || {kb_scope:'tenant',branch_code:branch})}};
    if(!['text','example'].includes(entry.kind))throw new Error('Jenis dokumen tidak valid.');
    if(entry.kind==='example'){
      entry.question=required(values.question,'Pertanyaan contoh');
      entry.sql_example=required(values.sql_example,'Contoh SQL');
      entry.metadata.db_engine=required(values.db_engine,'Pilihan dialek SQL');
    } else {
      // Changing type is explicit; SQL should no longer turn a text document into an example.
      delete entry.question;delete entry.sql_example;
    }
    if(values.source_reference?.trim())entry.metadata.source_reference=values.source_reference.trim();
    else delete entry.metadata.source_reference;
  } else throw new Error('Bagian KB tidak dikenal.');
  const next=[...(previous || [])];
  if(recordKey===null)next.push(entry);else next[recordKey]=entry;
  return {...kb,[key]:next};
}
export function removeKbEntry(kb,key,recordKey) {
  if(Array.isArray(kb[key]))return {...kb,[key]:kb[key].filter((_,i)=>i!==recordKey)};
  const next={...kb[key]};delete next[recordKey];return {...kb,[key]:next};
}
export function kbChanges(before,after) {
  const labels=Object.fromEntries(KB_SECTIONS.map(s=>[s.key,s.label]));
  return [...new Set([...Object.keys(before),...Object.keys(after)])].filter(key=>JSON.stringify(before[key])!==JSON.stringify(after[key]))
    .map(key=>({key,label:labels[key] || key,before:Object.keys(before[key] || {}).length,after:Object.keys(after[key] || {}).length}));
}
