import {formatDurationMs} from './formatDuration.js';
import {dashboardPeriods} from './adminDashboard.js';
import {TAB_ADMIN} from './tabAdmin.js';

export const auditStates=[['success','Sukses'],['partial','Parsial'],['error','Gagal'],['rejected','Ditolak'],['other','Lainnya']];
export const auditCategoryLabels={
  data_query:'Kueri data',conversational_guide:'Panduan modul',conversational_explanation:'Penjelasan konteks',
  clarification:'Klarifikasi',provider_error:'Gangguan provider',sql_error:'Kesalahan SQL',
  verifier_rejected:'Penolakan SQL',admin:'Aksi admin',generation_error:'Jawaban belum terbentuk',
  conversational:'Percakapan',error:'Kesalahan (riwayat)',request_timeout:'Waktu permintaan habis',
  result_explanation:'Penjelasan hasil',rincian_terpisah:'Rincian terpisah',pembelian:'Pembelian',penjualan:'Penjualan',
  data_cutoff_audit:'Pemeriksaan cakupan data',meta_verification:'Pemeriksaan jawaban sebelumnya',
  schema_map:'Peta skema',static_narrative:'Narasi tanpa data',vanna:'Vanna (riwayat)',
  instrumented_native_agent_diagnostic:'Diagnostik Agent Vanna',verification_probe:'Uji verifikasi lokal',
};
export const auditCategoryLabel=value=>auditCategoryLabels[value] || (value ? String(value).replace(/[_-]+/g,' ').replace(/^./,letter=>letter.toUpperCase()) : 'Belum tercatat');
// Display labels never replace stored filter values, including unknown historical codes.
/** @param {string} kind
 * @param {string[]} [values]
 * @param {string|string[]|null} [selected]
 * @param {string} [query]
 * @param {((value:string)=>string)|null} [labelOf] */
export function auditFilterOptions(kind,values=[],selected=[],query='',labelOf=null) {
  const selectedValues=Array.isArray(selected) ? selected : selected ? [selected] : [];
  const search=query.trim().toLocaleLowerCase('id-ID');
  return [...new Set([...(values || []),...selectedValues])]
    .filter(value=>typeof value==='string' && value)
    .map(value=>({value,label:labelOf ? labelOf(value) : kind==='category' ? auditCategoryLabel(value) : value}))
    .filter(row=>!search || `${row.label} ${row.value}`.toLocaleLowerCase('id-ID').includes(search))
    .sort((left,right)=>left.label.localeCompare(right.label,'id',{sensitivity:'base'}));
}
export const auditControl='inline-flex items-center justify-center gap-2 rounded-lg border border-hairline bg-surface px-3 py-2 text-xs font-medium text-body transition-colors hover:bg-surface-soft disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40';
export const auditSumber=['pengguna','uji','semua'];
// Periode log = periode dashboard + `7_days` (tujuh hari kalender lokal, termasuk hari ini) tepat setelah Hari ini.
export const PERIODE_AUDIT=dashboardPeriods.flatMap(item=>item[0]==='today' ? [item,['7_days','7 hari']] : [item]);
// Tab LLM dan SQL memindai JSON seluruh log: tanpa batas bawaan satu halaman butuh belasan detik di 20 ribu log.
export const auditPeriodeBawaan=jenis=>jenis==='llm' || jenis==='sql' ? '7_days' : 'all';
const positive=(value,fallback)=>/^\d+$/.test(value || '') && Number.isSafeInteger(Number(value)) && Number(value)>0 ? Number(value) : fallback;

export function auditScope(params,jenis) {
  const period=params.get('period'),dates={date_from:params.get('date_from') || '',date_to:params.get('date_to') || ''};
  const values=key=>[...new Set(params.getAll(key).map(value=>value.trim()).filter(Boolean))];
  const validResults=new Set(auditStates.map(([key])=>key));
  return {period:PERIODE_AUDIT.some(([key])=>key===period) ? period : dates.date_from || dates.date_to ? 'custom' : auditPeriodeBawaan(jenis),
    ...dates,legacy_range:!period && !!(dates.date_from || dates.date_to),company_code:params.get('company_code') || '',
    branch_code:params.get('branch_code') || '',branch_codes:[...new Set(params.getAll('branch_codes'))],
    q:params.get('q') || '',providers:values('provider'),categories:values('category'),statuses:values('status'),
    result_statuses:values('result_status').filter(value=>validResults.has(value)),
    sumber:auditSumber.includes(params.get('sumber')) ? params.get('sumber') : 'pengguna',induk:String(positive(params.get('log'),'')),
    fases:values('fase'),hasils:values('hasil'),gerbangs:values('gerbang'),aksis:values('aksi'),
    page:positive(params.get('page'),1),sort_by:params.get('sort_by') || 'created_at',sort_dir:params.get('sort_dir')==='asc' ? 'asc' : 'desc',
    log_id:String(positive(params.get('log_id'),'') )};
}

export function auditParams(scope,detail=true) {
  const params=new URLSearchParams();
  if(!scope.legacy_range) params.set('period',scope.period);
  for(const field of ['company_code','branch_code','q']) if(scope[field]) params.set(field,scope[field]);
  for(const [field,key] of [['provider','providers'],['category','categories'],['status','statuses'],['result_status','result_statuses']])
    for(const value of new Set(scope[key] || [])) if(value) params.append(field,value);
  for(const [field,key] of [['fase','fases'],['hasil','hasils'],['gerbang','gerbangs'],['aksi','aksis']])
    for(const value of new Set(scope[key] || [])) if(value) params.append(field,value);
  if(scope.sumber && scope.sumber!=='pengguna') params.set('sumber',scope.sumber);
  if(scope.induk) params.set('log',String(scope.induk));
  for(const code of new Set(scope.branch_codes || [])) params.append('branch_codes',code);
  if(scope.period==='custom') for(const key of ['date_from','date_to']) if(scope[key]) params.set(key,scope[key]);
  if(scope.page>1) params.set('page',String(scope.page));
  if(scope.sort_by!=='created_at') params.set('sort_by',scope.sort_by);
  if(scope.sort_dir==='asc') params.set('sort_dir','asc');
  if(detail && scope.log_id) params.set('log_id',String(scope.log_id));
  return params;
}
export const auditListKey=scope=>auditParams(scope,false).toString();
// Dengan `facets` (tampilan log turunan) modal hanya berisi facet itu: status/kategori tersembunyi tidak dihitung.
export function auditAppliedCount(scope,facets) {
  if(facets?.length) return facets.reduce((sum,facet)=>sum+(scope[facet.scopeKey]?.length || 0),0);
  return (scope.result_statuses?.length || 0)+(scope.statuses?.length || 0)+(scope.providers?.length || 0)+(scope.categories?.length || 0);
}
// Facet: {key,label,scopeKey,options}. `options` berisi {value,label} atau teks; undefined berarti belum dimuat.
export const auditFacetValues=facet=>facet.options?.map(item=>typeof item==='string' ? item : item.value);
export const auditFacetLabel=(facet,value)=>facet.options?.find(item=>typeof item==='object' && item.value===value)?.label ?? value;
export function auditFilterChips(scope,facets) {
  const chips=[];
  if(facets?.length) {
    for(const facet of facets) for(const value of scope[facet.scopeKey] || []) chips.push({key:`${facet.key}:${value}`,label:`${facet.label}: ${auditFacetLabel(facet,value)}`,clear:{[facet.scopeKey]:scope[facet.scopeKey].filter(item=>item!==value)}});
    return chips;
  }
  for(const value of scope.result_statuses || []) chips.push({key:`result_status:${value}`,label:`Hasil: ${auditStates.find(([key])=>key===value)?.[1] || value}`,clear:{result_statuses:scope.result_statuses.filter(item=>item!==value)}});
  for(const value of scope.statuses || []) chips.push({key:`status:${value}`,label:`Status asli: ${value}`,clear:{statuses:scope.statuses.filter(item=>item!==value)}});
  for(const value of scope.categories || []) chips.push({key:`category:${value}`,label:`Kategori: ${auditCategoryLabel(value)}`,clear:{categories:scope.categories.filter(item=>item!==value)}});
  for(const value of scope.providers || []) chips.push({key:`provider:${value}`,label:`Provider: ${value}`,clear:{providers:scope.providers.filter(item=>item!==value)}});
  return chips;
}
export function auditTimingRows(timing) {
  const total=Number(timing?.total_ms),hasTotal=Number.isFinite(total) && total>0;
  return [['queue_ms','Antrean'],['llm_ms','Provider AI'],['verifier_ms','Pemeriksaan SQL'],['sql_ms','Eksekusi SQL'],['lainnya_ms','Aplikasi lainnya']]
    .filter(([key])=>formatDurationMs(timing?.[key])!==null)
    .map(([key,label])=>({key,label,duration:formatDurationMs(timing[key]),percent:hasTotal ? Math.min(100,Number(timing[key])/total*100) : null}));
}
export function auditChange(scope,update) {
  const detailOnly=Object.keys(update).every(key=>key==='log_id');
  const next={...scope,...(detailOnly ? {} : {page:1,log_id:''}),...update};
  if(update.period) next.legacy_range=false;
  if(next.period!=='custom') {next.date_from='';next.date_to='';}
  return next;
}
export function auditMetadata(value) {
  try {const data=typeof value==='string' ? JSON.parse(value) : value;return data && typeof data==='object' && !Array.isArray(data) ? data : {};} catch {return {};}
}
export function auditRawJson(value) {
  if(value==null) return 'Belum tercatat';
  try{return JSON.stringify(typeof value==='string' ? JSON.parse(value) : value,null,2);}catch{return String(value);}
}
export function auditStatus(log) {
  if(auditStates.some(([key])=>key===log.result_status)) return log.result_status;
  const data=auditMetadata(log.ai_json_filter);
  if(log.status==='partial' || data.failure?.code==='partial_result' || data.trace?.failure?.code==='partial_result') return 'partial';
  if(['success','rejected'].includes(log.status)) return log.status;
  return ['error','failed'].includes(log.status) ? 'error' : 'other';
}
export function auditDate(value) {
  const date=new Date(value);
  return value && Number.isFinite(date.getTime()) ? new Intl.DateTimeFormat('id-ID',{timeZone:'Asia/Jakarta',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'}).format(date) : 'Belum tercatat';
}
export function auditTrace(value) {
  if(Array.isArray(value)) return value.map(auditTrace);
  if(!value || typeof value!=='object') return value;
  return Object.fromEntries(Object.entries(value).map(([key,item])=>{
    if(!key.endsWith('_ms')) return [key,auditTrace(item)];
    const convert=v=>formatDurationMs(v) ?? v;
    return [`${key.slice(0,-3)}_durasi`,Array.isArray(item) ? item.map(convert) : item && typeof item==='object' ? Object.fromEntries(Object.entries(item).map(([k,v])=>[k,convert(v)])) : convert(item)];
  }));
}
const token=value=>Number.isSafeInteger(value) && value>=0 ? value : null;
export function auditUsage(metadata) {
  const data=auditMetadata(metadata),usage=data.usage,timing=data.stage_timing || data.timing;
  if(!usage && !timing) return null;
  const observed=usage ? usage.usage_complete===true || Number(usage.reported_tokens?.total)>0 : timing?.token_usage_available===true || Number(timing?.llm_total_tokens)>0;
  const input=observed ? token(usage?.reported_tokens?.input ?? timing?.llm_prompt_tokens) : null,output=observed ? token(usage?.reported_tokens?.output ?? timing?.llm_completion_tokens) : null;
  const rawTotal=observed ? token(usage?.reported_tokens?.total ?? timing?.llm_total_tokens) : null;
  const total=input!==null && output!==null && rawTotal===input+output ? rawTotal : null;
  const calls=token(usage?.calls ?? timing?.llm_calls),perCall=Array.isArray(timing?.llm_per_call_usage) ? timing.llm_per_call_usage : [];
  const cacheRows=perCall.filter(row=>token(row.cached_tokens)!==null && token(row.prompt_tokens)!==null && row.cached_tokens<=row.prompt_tokens);
  const cacheUnknown=usage ? token(usage.cache_unknown_calls) : calls!==null && perCall.length>0 ? Math.max(0,calls-cacheRows.length) : null;
  const cache=token(usage?.cached_input_tokens ?? timing?.llm_cached_tokens ?? (cacheRows.length ? cacheRows.reduce((sum,row)=>sum+row.cached_tokens,0) : null));
  const cached=input!==null && cache!==null && cache<=input && !(cache===0 && cacheUnknown>0) ? cache : null;
  const rawCosts=usage?.cost_kind==='manual_estimate' && Array.isArray(usage.costs) ? usage.costs : [];
  const costs=rawCosts.filter(row=>row && typeof row.currency==='string' && row.currency && row.estimated_cost!=null && row.estimated_cost!=='' && Number.isFinite(Number(row.estimated_cost)) && Number(row.estimated_cost)>=0);
  return {input,output,total,cached,calls,cacheUnknown,
    complete:usage ? usage.usage_complete===true : timing?.token_usage_available===true && calls!==null && perCall.length===calls && perCall.every(row=>token(row.prompt_tokens)!==null && token(row.completion_tokens)!==null && row.total_tokens===row.prompt_tokens+row.completion_tokens),
    costs,costComplete:usage?.cost_complete===true && costs.length===rawCosts.length};
}
// Hitungan turunan dari metadata audit; meniru pengurai backend `audit_struktur.baris_llm`/`baris_sql` agar jumlahnya sama
// dengan baris tab LLM/SQL: hanya elemen objek, larik tingkat log ditambah tiap tab fan-out (`tab_*`, kunci kosong dilewati),
// bentuk salah (null, string, objek) dihitung nol. Baris tunggal: larik `sql_attempts` tingkat log kosong/bukan larik dan
// `generated_sql` berisi selain spasi (btrim: hanya spasi biasa dipangkas, bukan tab/baris baru).
const jumlahObjek=value=>Array.isArray(value) ? value.filter(item=>item && typeof item==='object' && !Array.isArray(item)).length : 0;
const jumlahPerTab=(peta,ambil)=>peta && typeof peta==='object' && !Array.isArray(peta)
  ? Object.entries(peta).reduce((total,[tab,nilai])=>total+(tab ? jumlahObjek(ambil(nilai)) : 0),0) : 0;
export function auditSqlCount(metadata,generatedSql) {
  const data=auditMetadata(metadata),tingkatLog=data.sql_attempts;
  const tunggal=!(Array.isArray(tingkatLog) && tingkatLog.length>0) && typeof generatedSql==='string' && /[^ ]/.test(generatedSql) ? 1 : 0;
  return jumlahObjek(tingkatLog)+jumlahPerTab(data.tab_sql_attempts,nilai=>nilai)+tunggal;
}
export const auditLlmCount=metadata=>{
  const data=auditMetadata(metadata),dalam=timing=>timing && typeof timing==='object' ? timing.llm_call_trace : null;
  return jumlahObjek(dalam(data.stage_timing))+jumlahPerTab(data.tab_stage_timing,dalam);
};

// Halaman Log: satu menu, empat tampilan. Slug tak dikenal jatuh ke Aktivitas.
export const JENIS_LOG=[['aktivitas','Aktivitas'],['llm','Panggilan LLM'],['sql','Query SQL'],['admin','Tindakan Admin']];
export const jenisLog=slug=>JENIS_LOG.some(([key])=>key===slug) ? slug : 'aktivitas';
export function auditLogUrl(jenis,params) {
  const query=new URLSearchParams();
  if(params instanceof URLSearchParams || typeof params==='string') for(const [key,value] of new URLSearchParams(params)) query.append(key,value);
  else for(const [key,value] of Object.entries(params || {})) for(const item of Array.isArray(value) ? value : [value]) if(item!=null && item!=='') query.append(key,String(item));
  const kind=jenisLog(jenis),text=query.toString();
  return `/admin/audit-log${kind==='aktivitas' ? '' : `/${kind}`}${text ? `?${text}` : ''}`;
}
// Pindah jenis log hanya membawa cakupan bersama; filter lain milik tiap jenis.
export function auditCarryParams(params) {
  const carried=new URLSearchParams(),custom=params.get('period')==='custom';
  const dates=['date_from','date_to'].filter(key=>custom && params.get(key));
  // Periode custom tanpa batas tanggal tidak berarti apa pun: jatuh ke bawaan.
  for(const key of ['period','branch_codes','company_code']) for(const value of params.getAll(key)) if(key!=='period' || !custom || dates.length) carried.append(key,value);
  for(const key of dates) carried.append(key,params.get(key));
  return carried;
}

// Peta label fase panggilan LLM: satu-satunya salinan, dipakai Aktivitas (ProcessEvidence) dan tab Panggilan LLM.
export const FASE_LABEL={initial:'Panggilan awal',sql_repair:'Perbaikan SQL',after_tool:'Setelah penggunaan tool'};
const labelDari=(peta,value)=>typeof value==='string' && value ? Object.hasOwn(peta,value) ? peta[value] : value : null;
export const faseLabel=value=>labelDari(FASE_LABEL,value);
// Nilai `outcome` jejak panggilan LLM (salinan HASIL_VALID di backend/app/services/audit_log_turunan.py).
// `usage_recording_failed` berlabel tetapi tidak pernah tersimpan, jadi tidak ditawarkan sebagai pilihan filter.
export const HASIL_LLM_LABEL={response:'Ada respons',empty:'Respons kosong',error:'Gagal',usage_recording_failed:'Pemakaian gagal dicatat'};
export const hasilLlmLabel=value=>labelDari(HASIL_LLM_LABEL,value);
const HASIL_LLM_OPSI=['response','empty','error'];
const opsi=(peta,keys)=>keys.map(value=>({value,label:peta[value]}));
// Facet filter tab Panggilan LLM. Tanpa facet provider: backend mencocokkan `provider_model` (nama model yang menjawab,
// mis. 'deepseek-v3.1') yang tidak memuat nama provider/router; model disaring lewat kotak pencarian (q).
export const llmFacets=()=>[
  {key:'fase',label:'Fase',scopeKey:'fases',options:opsi(FASE_LABEL,Object.keys(FASE_LABEL))},
  {key:'hasil',label:'Hasil',scopeKey:'hasils',options:opsi(HASIL_LLM_LABEL,HASIL_LLM_OPSI)},
];
export const objek=value=>value && typeof value==='object' && !Array.isArray(value) ? value : {};
// Baris log fan-out membawa nama tab di `tab` (id baris: `log:tab-tersandi:indeks`); baris tingkat log bertab ''.
// Id baris hanya kunci buram untuk pilihan baris; tautan silang selalu memakai `log_id`.
const labelTab=data=>typeof data.tab==='string' && data.tab ? ` · Tab ${data.tab}` : '';
// Baris API /admin/audit-logs/llm -> nilai tampil. Yang tak ada menjadi null (tampil "Belum tercatat"), tidak pernah 0.
export function llmRowView(row) {
  const data=objek(row),trace=objek(data.trace),usage=objek(data.token);
  const ke=Number.isSafeInteger(trace.index) ? trace.index : Number.isSafeInteger(data.indeks) ? data.indeks+1 : null;
  return {
    judul:data.log_id!=null ? `Log #${data.log_id}${labelTab(data)}${ke!==null ? ` · Panggilan ke-${ke}` : ''}` : 'Panggilan LLM',
    fase:faseLabel(data.fase ?? trace.phase),hasil:hasilLlmLabel(data.hasil ?? trace.outcome),
    durasi:formatDurationMs(data.durasi_ms ?? trace.duration_ms),
    token:{masuk:token(usage.prompt),keluar:token(usage.completion),cache:token(usage.cached)},
  };
}
// Baris token untuk tampilan; kosong bila semua tidak tercatat (pemanggil menulis satu "Belum tercatat").
export function llmTokenBaris(value) {
  const data=objek(value),angka=[['Masuk',data.masuk],['Keluar',data.keluar],['Cache',data.cache]];
  return angka.every(([,nilai])=>nilai==null) ? [] : angka.map(([label,nilai])=>[label,nilai==null ? 'Belum tercatat' : nilai.toLocaleString('id-ID')]);
}
// Tautan antar-log: id log induk + sumber dan periode dibuka penuh. Backend membiarkan `log` menimpa sumber/kategori tetapi
// tidak rentang tanggal, jadi tanpa `period=all` log induk yang lebih tua dari periode bawaan mendarat di daftar kosong.
// Selain id bilangan bulat positif -> null.
const idLog=logId=>/^\d+$/.test(String(logId ?? '')) && Number(logId)>0 ? logId : null;
const tautanLogSilang=(jenis,kunci,logId)=>idLog(logId)!==null ? auditLogUrl(jenis,{[kunci]:logId,sumber:'semua',period:'all'}) : null;
// Ke log induk di Aktivitas (membuka detailnya).
export const auditTautanLog=logId=>tautanLogSilang('aktivitas','log_id',logId);
// Ke panggilan LLM / percobaan SQL satu log induk: hanya menyaring per log (`log`), tanpa mencocokkan per panggilan.
export const auditTautanLlm=logId=>tautanLogSilang('llm','log',logId);
export const auditTautanSql=logId=>tautanLogSilang('sql','log',logId);
// Tab Error & Alert dibaca dari TAB_ADMIN supaya slug tidak ditebak.
const SLUG_ERROR_ALERT=TAB_ADMIN.find(tab=>tab.id==='errors')?.path ?? 'error-alert';
// Tautan dari detail Aktivitas ke turunannya: panggilan LLM, percobaan SQL, dan insiden. `metadata` boleh objek atau JSON mentah.
// Jumlah nol -> null (tanpa tautan); log.insiden hanya dari endpoint detail (B5) dan tanpa id sah -> null. Semua nilai dirender sebagai teks.
export function auditTautanTurunan(log,metadata=log?.ai_json_filter) {
  const id=idLog(log?.id);
  if(id===null) return {llm:null,sql:null,insiden:null};
  const turunan=(jumlah,url)=>jumlah>0 ? {jumlah,url} : null;
  const insidenId=idLog(log.insiden?.id);
  return {
    llm:turunan(auditLlmCount(metadata),auditTautanLlm(id)),
    sql:turunan(auditSqlCount(metadata,log.generated_sql),auditTautanSql(id)),
    insiden:insidenId!==null ? {id:Number(insidenId),status:teksAda(log.insiden.status),url:`/admin/${SLUG_ERROR_ALERT}?insiden=${Number(insidenId)}`} : null,
  };
}

// Hasil percobaan SQL (salinan HASIL_SQL_VALID di backend/app/services/audit_log_turunan.py) dan nada tampilnya.
export const HASIL_SQL_LABEL={lolos:'Lolos',ditolak_gerbang:'Ditolak gerbang',gagal_eksekusi:'Gagal eksekusi'};
const HASIL_SQL_NADA={lolos:'ok',ditolak_gerbang:'ditolak',gagal_eksekusi:'gagal'};
// Nilai `gate` percobaan SQL (salinan GERBANG_VALID di backend); nilai baru tampil mentah. Percobaan lolos menulis gate kosong.
export const GERBANG_SQL_LABEL={arguments:'Argumen tool',katalog:'Katalog data',ambiguity:'Ambiguitas pertanyaan',reference:'Rujukan hasil sebelumnya',
  intent:'Maksud pertanyaan',result_completeness:'Kelengkapan hasil',eksekusi:'Eksekusi di database',infra:'Infrastruktur',explain:'Estimasi biaya (EXPLAIN)',
  bentuk:'Bentuk SQL',whitelist:'Whitelist tabel/kolom',profil:'Profil fitur SQL',budget:'Budget query'};
export const gerbangLabel=value=>labelDari(GERBANG_SQL_LABEL,value);
// Facet filter tab Query SQL. Tanpa facet provider: percobaan SQL tidak mencatat provider.
export const sqlFacets=()=>[
  {key:'hasil',label:'Hasil',scopeKey:'hasils',options:opsi(HASIL_SQL_LABEL,Object.keys(HASIL_SQL_LABEL))},
  {key:'gerbang',label:'Gerbang',scopeKey:'gerbangs',options:opsi(GERBANG_SQL_LABEL,Object.keys(GERBANG_SQL_LABEL))},
];
const teksAda=value=>typeof value==='string' && value.trim() ? value : null;
// Baris API /admin/audit-logs/sql -> nilai tampil. `gate` kosong (percobaan lolos) -> tanpa gerbang; yang tak ada -> null.
export function sqlRowView(row) {
  const data=objek(row),kode=teksAda(data.hasil);
  return {
    sql:teksAda(data.sql),
    hasil:{kode,label:labelDari(HASIL_SQL_LABEL,kode),nada:kode && Object.hasOwn(HASIL_SQL_NADA,kode) ? HASIL_SQL_NADA[kode] : 'netral'},
    gerbang:gerbangLabel(teksAda(data.gate)),alasan:teksAda(data.alasan),
    tanda:[data.meta===true && 'meta',data.duplikat===true && 'duplikat',data.tunggal===true && 'tercatat tunggal'].filter(Boolean),
  };
}
// Judul baris: log induk dan nomor percobaan (indeks nol di backend); baris sintetis berlabel tersendiri.
export function sqlJudul(row) {
  const data=objek(row);
  if(data.log_id==null) return 'Query SQL';
  return `Log #${data.log_id}${labelTab(data)}${data.tunggal===true ? ' · SQL tercatat tunggal' : Number.isSafeInteger(data.indeks) ? ` · Percobaan ke-${data.indeks+1}` : ''}`;
}
// Pratinjau SQL satu baris untuk daftar; teks asli (untuk salin dan detail) tidak diubah.
export function sqlPratinjau(sql,batas=160) {
  const teks=teksAda(sql)?.replace(/\s+/g,' ').trim();
  return !teks ? null : teks.length>batas ? `${teks.slice(0,batas-1)}…` : teks;
}
// `final_sql` hanya ditampilkan bila terisi dan berbeda dari `sql` yang diajukan.
export function sqlFinalBeda(row) {
  const data=objek(row),final=teksAda(data.final_sql);
  return final && final!==data.sql ? final : null;
}
// Bukti mentah (explain, failure) sebagai teks; kosong -> null. Tidak pernah dirender sebagai HTML.
export function sqlTeksBukti(value) {
  if(value==null) return null;
  if(typeof value==='string') return value.trim() ? value : null;
  if(typeof value==='object' && !Object.keys(value).length) return null;
  try{return JSON.stringify(value,null,2) ?? String(value);}catch{return String(value);}
}

// Aksi Tindakan Admin, dikelompokkan menurut tab TAB_ADMIN (path) yang memuat objeknya. Kunci = aksi yang ditulis backend
// (`audit_admin`, `catat_admin`, `catat_admin_wajib`); tests/auditAdminPresentation.test.js mencocokkannya dengan sumber backend.
// Aksi yang UI penyuntingnya tidak ada di tab mana pun (role-create/update/source-update) tanpa tujuan; tidak ditebak.
// `company-admin-*` ada di Delegasi Admin, bukan Perusahaan & Cabang, jadi tidak boleh dicocokkan lewat awalan `company-`.
/** @type {Array<[string|null, Record<string,string>]>} */
const GRUP_AKSI=[
  ['ai-config',{'ai-config-create':'Buat konfigurasi AI','ai-config-update':'Ubah konfigurasi AI','ai-config-delete':'Hapus konfigurasi AI','ai-config-test':'Uji koneksi konfigurasi AI',
    'ai-config-test-draft':'Uji koneksi konfigurasi AI (draf)','ai-config-test-all':'Uji koneksi semua konfigurasi AI','ai-provider-models':'Muat daftar model provider'}],
  ['kuota-ai',{'ai-quota-update':'Ubah kuota AI','ai-quota-reset':'Reset kuota AI'}],
  ['perusahaan-cabang',{'company-create':'Buat perusahaan','company-update':'Ubah perusahaan','company-delete':'Hapus perusahaan',
    'branch-create':'Buat cabang','branch-update':'Ubah cabang','branch-status':'Ubah status cabang','branch-delete':'Hapus cabang'}],
  ['delegasi-admin',{'platform-admin-bootstrap':'Pasang admin sistem pertama','platform-admin-revoked':'Cabut admin sistem','company-admin-granted':'Beri admin perusahaan','company-admin-revoked':'Cabut admin perusahaan'}],
  ['database-tenant',{'db-connection-create':'Buat koneksi database','db-connection-update':'Ubah koneksi database','db-connection-status':'Ubah status koneksi database',
    'db-connection-delete':'Hapus koneksi database','db-connection-test':'Uji koneksi database','tenant-create':'Buat tenant','tenant-update':'Ubah tenant','tenant-status':'Ubah status tenant',
    'tenant-zona-waktu':'Ubah zona waktu tenant','tenant-delete':'Hapus tenant','tenant-delete-permanent':'Hapus permanen tenant','tenant-delete-permanent-commit':'Hapus permanen tenant (tuntas)',
    'tenant-test-connection':'Uji koneksi tenant','tenant-refresh-schema':'Segarkan skema tenant'}],
  ['basis-pengetahuan',{'tenant-kb-save':'Simpan KB cabang','global-kb-sync':'Sinkronkan KB global','global-kb-create':'Tambah entri KB global','global-kb-update':'Ubah entri KB global',
    'global-kb-delete':'Hapus entri KB global','glosarium-perusahaan-save':'Simpan glosarium perusahaan'}],
  ['katalog-data',{'katalog-dataset-create':'Buat dataset katalog','katalog-dataset-update':'Ubah dataset katalog','katalog-dataset-delete':'Hapus dataset katalog',
    'katalog-deskripsi-simpan':'Simpan deskripsi katalog','katalog-deskripsi-hapus':'Hapus deskripsi katalog','katalog-kesiapan-wajib':'Ubah kewajiban kesiapan katalog',
    'katalog-metrik-create':'Buat metrik katalog','katalog-metrik-update':'Ubah metrik katalog','katalog-metrik-sahkan':'Sahkan metrik katalog','katalog-metrik-cabut':'Cabut pengesahan metrik katalog',
    'katalog-metrik-delete':'Hapus metrik katalog','katalog-profil':'Jalankan profil data katalog','katalog-relasi':'Simpan relasi katalog','katalog-relasi-status':'Ubah status relasi katalog',
    'katalog-relasi-hapus':'Hapus relasi katalog','katalog-salin':'Salin deskripsi katalog','katalog-terima-tipe':'Terima tipe kolom dataset','katalog-uji-silang':'Jalankan uji silang dataset',
    'katalog-uji-silang-hapus':'Hapus uji silang dataset','katalog-usulan-konfirmasi':'Konfirmasi usulan dataset'}],
  ['kategori-akses',{'kategori-create':'Buat kategori akses','kategori-update':'Ubah kategori akses','kategori-delete':'Hapus kategori akses','kategori-peta-objek':'Petakan objek ke kategori',
    'kategori-lepas-objek':'Lepas objek dari kategori','kategori-mode-sumber':'Ubah mode izin sumber'}],
  ['pengguna',{'user-create':'Buat pengguna','user-update':'Ubah pengguna','user-status':'Ubah status pengguna','user-delete':'Hapus pengguna',
    'pengguna-create':'Buat pengguna wilayah','pengguna-update':'Ubah pengguna wilayah','pengguna-aktif':'Aktifkan pengguna wilayah','pengguna-nonaktif':'Nonaktifkan pengguna wilayah'}],
  ['role-perusahaan',{'role-perusahaan-create':'Buat role perusahaan','role-kategori-set':'Atur kategori role','role-cakupan-update':'Ubah cakupan role'}],
  [null,{'role-create':'Buat role','role-update':'Ubah role','role-source-update':'Ubah akses sumber role'}],
];
export const AKSI_ADMIN=Object.fromEntries(GRUP_AKSI.flatMap(([tab,aksi])=>Object.entries(aksi).map(([key,label])=>[key,[label,tab]])));
const entriAksi=aksi=>typeof aksi==='string' && Object.hasOwn(AKSI_ADMIN,aksi) ? AKSI_ADMIN[aksi] : null;
// Aksi tak dikenal (riwayat lama, aksi baru, kategori pengganti aksi) tampil apa adanya; kosong -> "Belum tercatat".
export const auditAksiLabel=aksi=>entriAksi(aksi)?.[0] ?? teksAda(aksi) ?? 'Belum tercatat';
export const auditAksiTujuan=aksi=>{const tab=entriAksi(aksi)?.[1];return tab ? `/admin/${tab}` : null;};
export const auditAksiTab=aksi=>TAB_ADMIN.find(tab=>tab.path===entriAksi(aksi)?.[1])?.label ?? null;
// Facet filter tab Tindakan Admin. Backend mencocokkan `aksi` persis (parameter, bukan LIKE): aksi lama yang tak ada di peta
// hanya terjangkau lewat kotak pencarian (q) atau tautan. `hasil` memakai `result_status` dan auditStates yang sama dengan Aktivitas.
export const adminFacets=()=>[
  {key:'aksi',label:'Aksi',scopeKey:'aksis',options:Object.entries(AKSI_ADMIN).map(([value,[label]])=>({value,label}))},
  {key:'hasil',label:'Hasil',scopeKey:'result_statuses',options:opsi(Object.fromEntries(auditStates),auditStates.map(([key])=>key))},
];
// Baris API /admin/audit-logs/admin -> nilai tampil. `objek` "?" (target tak diketahui) dan teks kosong menjadi null.
export function adminRowView(row) {
  const data=objek(row),aksi=teksAda(data.aksi),objekTeks=teksAda(data.objek),aktor=teksAda(data.user_name);
  return {
    aksi:auditAksiLabel(aksi),aksiMentah:aksi,objek:objekTeks==='?' ? null : objekTeks,
    aktor:aktor ?? (Number.isSafeInteger(data.user_id) ? `#${data.user_id}` : null),cabang:teksAda(data.branch_code),
    hasil:auditStatus(data),error:teksAda(data.error_message),tujuan:auditAksiTujuan(aksi),tujuanLabel:auditAksiTab(aksi),tautanLog:auditTautanLog(data.id),
  };
}
