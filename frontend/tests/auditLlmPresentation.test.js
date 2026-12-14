import test from 'node:test';
import assert from 'node:assert/strict';
import {FASE_LABEL,faseLabel,HASIL_LLM_LABEL,hasilLlmLabel,llmRowView,llmTokenBaris,llmFacets,auditTautanLog,auditAppliedCount,auditFilterChips,auditScope,auditParams,auditFacetValues,auditFacetLabel,auditFilterOptions,auditChange} from '../src/utils/auditLog.js';

const baris=(ekstra={})=>({id:'12:0',log_id:12,indeks:0,created_at:'2026-12-01T03:00:00Z',branch_code:'TST_01',user_name:'tester01',
  provider_model:'gpt-4o',fase:'initial',hasil:'response',durasi_ms:2500,token:{prompt:1200,completion:85,cached:900,total:1285},
  trace:{index:1,phase:'initial',outcome:'response',duration_ms:2500},...ekstra});

test('llmRowView memetakan token berindeks dan null untuk yang hilang',()=>{
  const view=llmRowView(baris());
  assert.deepEqual(view.token,{masuk:1200,keluar:85,cache:900});
  assert.equal(view.fase,'Panggilan awal');
  assert.equal(view.hasil,'Ada respons');
  assert.equal(view.durasi,'2,5 detik');
  assert.match(view.judul,/Log #12/);
  assert.match(view.judul,/1/);
  // Backend mengosongkan semua token bila usage tidak selaras dengan jejak: tampil null, bukan 0.
  assert.deepEqual(llmRowView(baris({token:{prompt:null,completion:null,cached:null,total:null}})).token,{masuk:null,keluar:null,cache:null});
  assert.deepEqual(llmRowView(baris({token:{prompt:10,completion:null,cached:0}})).token,{masuk:10,keluar:null,cache:0});
  assert.deepEqual(llmRowView(baris({token:undefined})).token,{masuk:null,keluar:null,cache:null});
  assert.deepEqual(llmRowView(baris({token:{prompt:'12',completion:-1,cached:NaN}})).token,{masuk:null,keluar:null,cache:null});
});

test('label fase Indonesia untuk tiga fase dan fallback untuk fase baru',()=>{
  assert.deepEqual(FASE_LABEL,{initial:'Panggilan awal',sql_repair:'Perbaikan SQL',after_tool:'Setelah penggunaan tool'});
  assert.equal(faseLabel('initial'),'Panggilan awal');
  assert.equal(faseLabel('sql_repair'),'Perbaikan SQL');
  assert.equal(faseLabel('after_tool'),'Setelah penggunaan tool');
  assert.equal(faseLabel('fase_baru'),'fase_baru');
  assert.equal(faseLabel('__proto__'),'__proto__');
  assert.equal(faseLabel('constructor'),'constructor');
  assert.equal(faseLabel(null),null);
  assert.equal(faseLabel(''),null);
  assert.equal(faseLabel(undefined),null);
});

test('llmRowView tahan terhadap trace kosong',()=>{
  for(const row of [null,undefined,{},{trace:null,token:null},{trace:{},token:{}},'bukan objek',[],{id:'9:3',log_id:9,indeks:3}]) {
    const view=llmRowView(row);
    assert.equal(view.fase,null,JSON.stringify(row));
    assert.equal(view.hasil,null,JSON.stringify(row));
    assert.equal(view.durasi,null,JSON.stringify(row));
    assert.deepEqual(view.token,{masuk:null,keluar:null,cache:null},JSON.stringify(row));
    assert.equal(typeof view.judul,'string');
  }
  assert.match(llmRowView({id:'9:3',log_id:9,indeks:3}).judul,/Log #9/);
  // fase/hasil jatuh ke trace bila kolom turunan kosong
  assert.equal(llmRowView({trace:{phase:'sql_repair',outcome:'error',duration_ms:100}}).fase,'Perbaikan SQL');
  assert.equal(llmRowView({trace:{phase:'sql_repair',outcome:'error',duration_ms:100}}).hasil,'Gagal');
  assert.equal(llmRowView({trace:{duration_ms:100}}).durasi,'0,1 detik');
});

test('hasil LLM: hanya tiga nilai yang ditawarkan, usage_recording_failed tetap berlabel',()=>{
  const opsi=llmFacets({}).find(facet=>facet.key==='hasil').options;
  assert.deepEqual(opsi.map(item=>item.value),['response','empty','error']);
  assert.equal(HASIL_LLM_LABEL.usage_recording_failed.length>0,true);
  assert.equal(hasilLlmLabel('usage_recording_failed'),HASIL_LLM_LABEL.usage_recording_failed);
  assert.equal(hasilLlmLabel('hasil_baru'),'hasil_baru');
  assert.equal(hasilLlmLabel(null),null);
  assert.equal(hasilLlmLabel('__proto__'),'__proto__');
});

test('llmTokenBaris: semua null -> kosong, sebagian null -> Belum tercatat, nol tetap angka',()=>{
  assert.deepEqual(llmTokenBaris({masuk:null,keluar:null,cache:null}),[]);
  assert.deepEqual(llmTokenBaris(undefined),[]);
  assert.deepEqual(llmTokenBaris({masuk:1200,keluar:85,cache:0}),[['Masuk','1.200'],['Keluar','85'],['Cache','0']]);
  assert.deepEqual(llmTokenBaris({masuk:10,keluar:null,cache:null}),[['Masuk','10'],['Keluar','Belum tercatat'],['Cache','Belum tercatat']]);
});

test('auditTautanLog membuka log induk di Aktivitas dengan sumber semua dan periode semua',()=>{
  assert.equal(auditTautanLog(12),'/admin/audit-log?log_id=12&sumber=semua&period=all');
  assert.equal(auditTautanLog('12'),'/admin/audit-log?log_id=12&sumber=semua&period=all');
  for(const bad of [null,undefined,'',0,-3,'abc','1.5','12:0',NaN]) assert.equal(auditTautanLog(bad),null,String(bad));
  // kontrak: URL itu dibaca auditScope Aktivitas menjadi detail log + cakupan terbuka
  const scope=auditScope(new URLSearchParams(auditTautanLog(12).split('?')[1]));
  assert.equal(scope.log_id,'12');
  assert.equal(scope.sumber,'semua');
  assert.equal(scope.period,'all');
});

test('llmFacets: hanya fase statis dan hasil konstanta, tanpa provider',()=>{
  const facets=llmFacets({providers:['openai','anthropic']});
  assert.deepEqual(facets.map(facet=>[facet.key,facet.scopeKey]),[['fase','fases'],['hasil','hasils']]);
  assert.deepEqual(auditFacetValues(facets[0]),['initial','sql_repair','after_tool']);
  assert.equal(auditFacetLabel(facets[0],'sql_repair'),'Perbaikan SQL');
  assert.equal(auditFacetLabel(facets[0],'tak_dikenal'),'tak_dikenal');
  assert.deepEqual(auditFacetValues(facets[1]),['response','empty','error']);
  assert.equal(llmFacets(null).length,2);
});

test('auditAppliedCount menghitung facet yang tampil di modal dan tidak mengubah hitungan Aktivitas',()=>{
  const scope=auditScope(new URLSearchParams('fase=initial&fase=sql_repair&hasil=error&provider=openai&status=error&category=data_query&sumber=uji'));
  // tanpa facet (Aktivitas): fase/hasil tidak dihitung, hitungan lama tetap
  assert.equal(auditAppliedCount(scope),3);
  assert.equal(auditAppliedCount(auditScope(new URLSearchParams())),0);
  // dengan facet LLM: hanya facet yang tampil; status/kategori tersembunyi tidak dihitung; sumber tak dihitung
  // provider basi dari URL tidak dihitung: tampilan LLM tidak merender pemilih provider
  const facets=llmFacets();
  assert.equal(auditAppliedCount(scope,facets),3);
  assert.equal(auditAppliedCount(scope,[facets[0]]),2);
  assert.equal(auditAppliedCount(scope,[]),3);
});

test('auditFilterChips dengan facet membuat chip berlabel dan bisa dihapus per nilai',()=>{
  const scope=auditScope(new URLSearchParams('fase=initial&fase=sql_repair&hasil=error&provider=openai&status=error&category=data_query'));
  const chips=auditFilterChips(scope,llmFacets());
  assert.deepEqual(chips.map(chip=>chip.label),['Fase: Panggilan awal','Fase: Perbaikan SQL','Hasil: Gagal']);
  assert.deepEqual(chips[0].clear,{fases:['sql_repair']});
  assert.deepEqual(chips[2].clear,{hasils:[]});
  // tanpa facet: perilaku lama
  assert.deepEqual(auditFilterChips(scope).map(chip=>chip.key),['status:error','category:data_query','provider:openai']);
});

test('auditFilterOptions memakai labelOf bila diberikan',()=>{
  const rows=auditFilterOptions('facet',['sql_repair','initial'],[],'',faseLabel);
  assert.deepEqual(rows.map(row=>[row.value,row.label]),[['initial','Panggilan awal'],['sql_repair','Perbaikan SQL']]);
  assert.deepEqual(auditFilterOptions('category',['data_query']).map(row=>row.label),['Kueri data']);
});

test('parameter fase/hasil dikirim ke API dan bukan ke kunci lain',()=>{
  const scope=auditScope(new URLSearchParams('fase=initial&hasil=empty&provider=openai&log=7&sort_by=durasi'));
  const params=auditParams(scope,false);
  assert.deepEqual(params.getAll('fase'),['initial']);
  assert.deepEqual(params.getAll('hasil'),['empty']);
  assert.equal(params.get('log'),'7');
  assert.equal(params.get('sort_by'),'durasi');
});

test('auditChange mengosongkan page dan log_id saat fases/hasils berubah',()=>{
  const scope={...auditScope(new URLSearchParams('page=4&log_id=9')),page:4,log_id:'9'};
  for(const update of [{fases:['initial']},{hasils:['error']}]) {
    const next=auditChange(scope,update);
    assert.equal(next.page,1);
    assert.equal(next.log_id,'');
    assert.deepEqual(next[Object.keys(update)[0]],Object.values(update)[0]);
  }
});

test('auditParams menyerialkan fase/hasil berulang per nilai',()=>{
  const scope=auditScope(new URLSearchParams('fase=initial&fase=after_tool&hasil=empty&hasil=error'));
  const params=auditParams(scope,false);
  assert.deepEqual(params.getAll('fase'),['initial','after_tool']);
  assert.deepEqual(params.getAll('hasil'),['empty','error']);
  assert.equal(params.toString(),'period=all&fase=initial&fase=after_tool&hasil=empty&hasil=error');
});
