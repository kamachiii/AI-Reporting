export const dashboardPeriods=[['today','Hari ini'],['month','Bulan ini'],['year','Tahun ini'],['all','Semua'],['custom','Rentang lain']];
export const dashboardStates=[['success','Sukses','var(--color-chart-sage)'],['partial','Parsial','var(--color-chart-ochre)'],['error','Gagal','var(--color-chart-brick)'],['rejected','Ditolak','var(--color-primary)'],['other','Status lain','var(--color-chart-stone)']];
export const dashboardNumber=value=>(value ?? 0).toLocaleString('id-ID');

export function dashboardScope(params) {
  const period=params.get('period');
  const offset=Number(params.get('offset') || 0);
  return {period:dashboardPeriods.some(([key])=>key===period) ? period : 'month',branch_code:params.get('branch_code') || '',
    branch_codes:[...new Set(params.getAll('branch_codes'))],company_code:params.get('company_code') || '',
    date_from:params.get('date_from') || '',date_to:params.get('date_to') || '',offset:Number.isSafeInteger(offset) && offset>=0 ? offset : 0};
}

export function dashboardParams(scope) {
  const params=new URLSearchParams({period:scope.period});
  if(scope.branch_code) params.set('branch_code',scope.branch_code);
  if(scope.company_code) params.set('company_code',scope.company_code);
  for(const code of new Set(scope.branch_codes || [])) params.append('branch_codes',code);
  if(scope.period==='custom') for(const field of ['date_from','date_to']) if(scope[field]) params.set(field,scope[field]);
  if(scope.offset>0) params.set('offset',String(scope.offset));
  return params;
}

export function dashboardFilterScope(scope,update) {
  const next={...scope,offset:0,...update};
  if(next.period!=='custom') {next.date_from='';next.date_to='';}
  return next;
}

function validDay(value) {
  if(!/^\d{4}-\d{2}-\d{2}$/.test(value || '')) return false;
  if(value.startsWith('0000-')) return false;
  const day=new Date(`${value}T00:00:00Z`);
  return Number.isFinite(day.getTime()) && day.toISOString().slice(0,10)===value;
}

export function dashboardRangeError(from,to) {
  if(!from || !to) return 'Lengkapi tanggal mulai dan akhir.';
  if(!validDay(from) || !validDay(to)) return 'Tanggal tidak valid.';
  if(from>to) return 'Tanggal akhir harus sama atau setelah tanggal mulai.';
  if(to>'9998-12-31') return 'Tanggal akhir terlalu besar.';
  return '';
}

export function initialDashboardRange(scope,now=new Date()) {
  if(scope.period==='custom' && !dashboardRangeError(scope.date_from,scope.date_to)) return {date_from:scope.date_from,date_to:scope.date_to};
  const date_to=localDay(now);
  const date_from=scope.period==='today' ? date_to : scope.period==='year' ? `${date_to.slice(0,4)}-01-01` : `${date_to.slice(0,7)}-01`;
  return {date_from,date_to};
}

export function dashboardRangeLabel(from,to) {
  if(dashboardRangeError(from,to)) return 'Rentang lain';
  const format=value=>new Intl.DateTimeFormat('id-ID',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Jakarta'}).format(new Date(`${value}T00:00:00+07:00`));
  return from===to ? format(from) : `${format(from)} – ${format(to)}`;
}

export function dashboardHistoryEmptyLabel(totalDays) {
  return totalDays===0 ? 'Belum ada pemakaian dalam cakupan ini.' : 'Tidak ada baris pada halaman ini.';
}

export function dashboardDataScopeKey(scope) {
  return dashboardParams({...scope,offset:0}).toString();
}

export function dashboardBranches(options,company,search='') {
  const query=search.trim().toLocaleLowerCase('id-ID');
  return options.filter(branch=>(!company || branch.company_code===company) &&
    `${branch.branch_code} ${branch.branch_name} ${branch.company_name || ''}`.toLocaleLowerCase('id-ID').includes(query));
}

export function dashboardPercent(value,total) {
  if (!total) return '—';
  const rate=value/total*100;
  return rate>0 && rate<0.1 ? '<0,1%' : `${rate.toLocaleString('id-ID',{maximumFractionDigits:1})}%`;
}

export function dashboardBucketLabel(value,grain,stride=1) {
  const date=new Date(value);
  const year=Number(new Intl.DateTimeFormat('en',{year:'numeric',timeZone:'Asia/Jakarta'}).format(date));
  if (grain==='year') return stride>1 ? `${year}–${year+stride-1}` : String(year);
  return new Intl.DateTimeFormat('id-ID',{timeZone:'Asia/Jakarta',...(grain==='hour' ? {hour:'2-digit',minute:'2-digit'} : grain==='month' ? {month:'short',year:'numeric'} : {day:'numeric',month:'short'})}).format(date);
}

function localDay(value) {
  const fields=new Intl.DateTimeFormat('en',{timeZone:'Asia/Jakarta',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(value));
  const get=type=>fields.find(field=>field.type===type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')}`;
}

// Tautan masuk ke Log dari dashboard: `sumber=semua` agar angka dashboard (semua kelas log) cocok dengan daftar yang dibuka.
export function dashboardLogUrl(scope) {
  const params=new URLSearchParams();
  if (scope?.branch_code) params.set('branch_code',scope.branch_code);
  if (scope?.company_code) params.set('company_code',scope.company_code);
  // Company + no explicit branch choices keeps an empty company empty, too.
  for(const code of new Set(scope?.branch_codes || [])) params.append('branch_codes',code);
  if (scope?.start) params.set('date_from',localDay(scope.start));
  if (scope?.end_exclusive) params.set('date_to',localDay(new Date(new Date(scope.end_exclusive).getTime()-1)));
  params.set('sumber','semua');
  return `/admin/audit-log?${params}`;
}

export function dashboardTokenParts(summary) {
  const input=summary.input_tokens ?? 0,cached=summary.cached_input_tokens ?? 0,fresh=summary.fresh_input_tokens ?? 0;
  return [{name:'Input biasa terdata',value:fresh},{name:'Input cache terdata',value:cached},
    {name:'Input dengan cache belum diketahui',value:Math.max(0,input-cached-fresh)}];
}

// Angka besar diringkas ("141,7 jt") supaya terbaca sekilas dan tidak patah di HP; angka persis ada di title.
export const dashboardCompact=value=>new Intl.NumberFormat('id-ID',{notation:'compact',maximumFractionDigits:1}).format(Number(value ?? 0));

const tandaSelisih=nilai=>nilai>0 ? '+' : nilai<0 ? '−' : '±';

// Perubahan terhadap periode pembanding. jenis 'jumlah' memberi persen relatif, 'poin' selisih poin persen.
// arahBaik 'naik'/'turun' memberi nada baik/buruk; 'netral' untuk angka yang naiknya belum tentu buruk
// (token, biaya, jumlah aktivitas).
export function dashboardDelta(kini,lalu,{jenis='jumlah',arahBaik='netral'}={}) {
  if (kini==null || lalu==null) return null;
  const a=Number(kini),b=Number(lalu);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null;
  let selisih,teks;
  if (jenis==='poin') {
    selisih=a-b;
    teks=`${tandaSelisih(selisih)}${Math.abs(selisih).toLocaleString('id-ID',{maximumFractionDigits:1})} poin`;
  } else {
    if (b===0) return a===0 ? {arah:'tetap',teks:'sama',nada:'netral'} : {arah:'naik',teks:'sebelumnya nol',nada:'netral'};
    selisih=(a-b)/Math.abs(b)*100;
    // Kenaikan dua kali lipat atau lebih dibaca sebagai kelipatan ("158× lipat"), bukan "+15.742%".
    teks=a/b>=2 ? `${(a/b).toLocaleString('id-ID',{maximumFractionDigits:a/b<10 ? 1 : 0})}× lipat`
      : `${tandaSelisih(selisih)}${Math.abs(selisih).toLocaleString('id-ID',{maximumFractionDigits:Math.abs(selisih)<10 ? 1 : 0})}%`;
  }
  const arah=Math.abs(selisih)<0.05 ? 'tetap' : selisih>0 ? 'naik' : 'turun';
  if (arah==='tetap') teks='sama';
  const nada=arah==='tetap' || arahBaik==='netral' ? 'netral' : arah===arahBaik ? 'baik' : 'buruk';
  return {arah,teks,nada};
}

const tanggalWib=(nilai,bulan)=>new Intl.DateTimeFormat('id-ID',{timeZone:'Asia/Jakarta',day:'numeric',...(bulan ? {month:'short'} : {})}).format(nilai);

// "dibanding 1–12 Nov" dari jendela pembanding backend (akhir eksklusif).
export function dashboardComparisonLabel(comparison) {
  if (!comparison?.start || !comparison?.end_exclusive) return '';
  const awal=new Date(comparison.start),akhir=new Date(new Date(comparison.end_exclusive).getTime()-1);
  const sama=tanggalWib(awal,true)===tanggalWib(akhir,true);
  if (sama) return `dibanding ${tanggalWib(awal,true)}`;
  const bulanSama=new Intl.DateTimeFormat('id-ID',{timeZone:'Asia/Jakarta',month:'short',year:'numeric'}).format(awal)
    ===new Intl.DateTimeFormat('id-ID',{timeZone:'Asia/Jakarta',month:'short',year:'numeric'}).format(akhir);
  return `dibanding ${tanggalWib(awal,!bulanSama)}–${tanggalWib(akhir,true)}`;
}

// Titik polyline grafik mini (viewBox lebar×tinggi). Nilai null dilewati supaya celah data tidak tampak nol.
export function dashboardSparkPoints(values,lebar=120,tinggi=28) {
  const ada=values.map((nilai,indeks)=>[indeks,nilai]).filter(([,nilai])=>nilai!=null && Number.isFinite(Number(nilai)));
  if (ada.length<2) return '';
  const angka=ada.map(([,nilai])=>Number(nilai)),min=Math.min(...angka),max=Math.max(...angka),rentang=max-min || 1;
  const langkah=values.length>1 ? lebar/(values.length-1) : 0;
  return ada.map(([indeks,nilai])=>`${+(indeks*langkah).toFixed(1)},${+(tinggi-2-(Number(nilai)-min)/rentang*(tinggi-4)).toFixed(1)}`).join(' ');
}

// Cabang penyumbang kegagalan terbesar, untuk kalimat ringkasan; null bila tidak ada kegagalan.
export function dashboardTopFailingBranch(rows) {
  const teratas=[...(rows || [])].filter(row=>row.failed>0).sort((a,b)=>b.failed-a.failed)[0];
  return teratas ? {nama:teratas.branch_name || teratas.branch_code || 'Aksi tanpa cabang',failed:teratas.failed} : null;
}

// Perubahan hanya jujur bila periode pembanding punya cukup data. Tanpa ini, periode lalu yang nyaris kosong
// menghasilkan "161× lipat" yang tampak seperti lonjakan padahal hanya karena data lama belum ada.
export function dashboardComparable(kini,lalu,{minimum=20,rasio=0.1}={}) {
  if (kini==null || lalu==null) return false;
  return Number(lalu)>=Math.max(minimum,Number(kini)*rasio);
}

// Keberhasilan per kelompok waktu, supaya terlihat apakah penurunan masih berlangsung atau hanya beberapa hari.
// terendah/terakhir hanya dari kelompok yang punya aktivitas.
export function dashboardSuccessTrend(timeline) {
  const titik=(timeline || []).map(row=>({date:row.date,total:row.total || 0,rate:row.total ? (row.success || 0)/row.total*100 : null}));
  const ada=titik.filter(row=>row.rate!=null);
  if (ada.length<2) return null;
  const terendah=ada.reduce((min,row)=>row.rate<min.rate ? row : min);
  // Sumbu dimulai dari kelipatan 10 di bawah titik terendah (maks. 50) supaya selisih 73% vs 100% terlihat;
  // dasar ini selalu ditulis di keterangan grafik.
  const dasar=Math.min(50,Math.max(0,Math.floor((terendah.rate-5)/10)*10));
  return {titik,terendah,terakhir:ada.at(-1),dasar};
}

// Kuota hari ini: cabang berbatas diurutkan dari pemakaian tertinggi; nada mengikuti ambang 80% dan 100%.
export function dashboardQuotaWatch(quotas) {
  const berbatas=(quotas || []).filter(row=>row.quota>0 || Number(row.usd_quota)>0);
  const urut=[...berbatas].sort((a,b)=>(b.percentage || 0)-(a.percentage || 0))
    .map(row=>({...row,nada:row.percentage>=100 ? 'habis' : row.percentage>=80 ? 'awas' : 'aman'}));
  return {urut,awas:urut.filter(row=>row.nada!=='aman').length,tanpaBatas:(quotas || []).length-berbatas.length};
}
