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
  const get=type=>fields.find(field=>field.type===type).value;
  return `${get('year')}-${get('month')}-${get('day')}`;
}

export function dashboardLogUrl(scope) {
  const params=new URLSearchParams();
  if (scope?.branch_code) params.set('branch_code',scope.branch_code);
  if (scope?.company_code) params.set('company_code',scope.company_code);
  // Company + no explicit branch choices keeps an empty company empty, too.
  for(const code of new Set(scope?.branch_codes || [])) params.append('branch_codes',code);
  if (scope?.start) params.set('date_from',localDay(scope.start));
  if (scope?.end_exclusive) params.set('date_to',localDay(new Date(new Date(scope.end_exclusive).getTime()-1)));
  return `/admin/audit-log${params.size ? `?${params}` : ''}`;
}

export function dashboardTokenParts(summary) {
  const input=summary.input_tokens ?? 0,cached=summary.cached_input_tokens ?? 0,fresh=summary.fresh_input_tokens ?? 0;
  return [{name:'Input biasa terdata',value:fresh},{name:'Input cache terdata',value:cached},
    {name:'Input dengan cache belum diketahui',value:Math.max(0,input-cached-fresh)}];
}
