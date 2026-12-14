import test from 'node:test';
import assert from 'node:assert/strict';
import {sqlRowView,sqlFacets,sqlPratinjau,sqlFinalBeda,sqlTeksBukti,sqlJudul,gerbangLabel,GERBANG_SQL_LABEL,HASIL_SQL_LABEL,auditTautanLog,auditTautanLlm,auditAppliedCount,auditFilterChips,auditScope,auditParams,auditFacetValues,auditFacetLabel,objek} from '../src/utils/auditLog.js';

const baris=(ekstra={})=>({id:'12:0',log_id:12,indeks:0,created_at:'2026-12-01T03:00:00Z',branch_code:'TST_01',user_name:'tester01',
  sql:'SELECT 1',final_sql:'SELECT 1 LIMIT 100',gate:'',hasil:'lolos',alasan:'',meta:false,duplikat:false,tunggal:false,
  attempt:{ok:true,sql:'SELECT 1',final_sql:'SELECT 1 LIMIT 100',gate:''},...ekstra});

test('sqlRowView tiga nilai hasil dan label',()=>{
  assert.deepEqual(sqlRowView(baris()).hasil,{kode:'lolos',label:'Lolos',nada:'ok'});
  assert.deepEqual(sqlRowView(baris({hasil:'ditolak_gerbang',gate:'whitelist'})).hasil,{kode:'ditolak_gerbang',label:'Ditolak gerbang',nada:'ditolak'});
  assert.deepEqual(sqlRowView(baris({hasil:'gagal_eksekusi',gate:'eksekusi'})).hasil,{kode:'gagal_eksekusi',label:'Gagal eksekusi',nada:'gagal'});
  assert.deepEqual(Object.keys(HASIL_SQL_LABEL),['lolos','ditolak_gerbang','gagal_eksekusi']);
  const view=sqlRowView(baris({hasil:'ditolak_gerbang',gate:'intent',alasan:'Periode tidak jelas'}));
  assert.equal(view.sql,'SELECT 1');
  assert.equal(view.gerbang,'Maksud pertanyaan');
  assert.equal(view.alasan,'Periode tidak jelas');
  assert.deepEqual(Object.keys(view).sort(),['alasan','gerbang','hasil','sql','tanda']);
  // gate kosong (percobaan lolos) tidak punya gerbang
  assert.equal(sqlRowView(baris()).gerbang,null);
  assert.equal(sqlRowView(baris({gate:null})).gerbang,null);
  assert.equal(sqlRowView(baris()).alasan,null);
});

test('tanda untuk meta, duplikat, dan tunggal',()=>{
  assert.deepEqual(sqlRowView(baris()).tanda,[]);
  assert.deepEqual(sqlRowView(baris({meta:true})).tanda,['meta']);
  assert.deepEqual(sqlRowView(baris({duplikat:true})).tanda,['duplikat']);
  assert.deepEqual(sqlRowView(baris({tunggal:true})).tanda,['tercatat tunggal']);
  assert.deepEqual(sqlRowView(baris({meta:true,duplikat:true,tunggal:true})).tanda,['meta','duplikat','tercatat tunggal']);
  // hanya true sungguhan yang menandai
  assert.deepEqual(sqlRowView(baris({meta:'true',duplikat:1,tunggal:'ya'})).tanda,[]);
});

test('sqlRowView tahan sql null dan elemen kosong',()=>{
  for(const row of [null,undefined,{},{attempt:null},'bukan objek',[],42,{sql:null,hasil:null,gate:null},{sql:'',hasil:''},{sql:'   '},{sql:123}]) {
    const view=sqlRowView(row);
    assert.equal(view.sql,null,JSON.stringify(row));
    assert.deepEqual(view.hasil,{kode:null,label:null,nada:'netral'},JSON.stringify(row));
    assert.equal(view.gerbang,null,JSON.stringify(row));
    assert.equal(view.alasan,null,JSON.stringify(row));
    assert.deepEqual(view.tanda,[],JSON.stringify(row));
  }
  // hasil tak dikenal: nilai mentah, bukan label tebakan; juga nama prototipe
  assert.deepEqual(sqlRowView({hasil:'hasil_baru'}).hasil,{kode:'hasil_baru',label:'hasil_baru',nada:'netral'});
  assert.deepEqual(sqlRowView({hasil:'__proto__'}).hasil,{kode:'__proto__',label:'__proto__',nada:'netral'});
  assert.equal(sqlRowView({gate:'gerbang_baru'}).gerbang,'gerbang_baru');
  assert.equal(sqlRowView({gate:'constructor'}).gerbang,'constructor');
});

test('gerbangLabel: 13 nilai backend berlabel Indonesia, nilai baru jatuh ke mentah',()=>{
  const nilai=['arguments','katalog','ambiguity','reference','intent','result_completeness','eksekusi','infra','explain','bentuk','whitelist','profil','budget'];
  assert.deepEqual(Object.keys(GERBANG_SQL_LABEL),nilai);
  for(const gerbang of nilai) assert.equal(gerbangLabel(gerbang).length>0,true,gerbang);
  assert.equal(gerbangLabel('gerbang_baru'),'gerbang_baru');
  assert.equal(gerbangLabel('__proto__'),'__proto__');
  assert.equal(gerbangLabel(''),null);
  assert.equal(gerbangLabel(null),null);
});

test('sqlFacets: hasil dan gerbang dari konstanta, tanpa provider',()=>{
  const facets=sqlFacets({providers:['openai']});
  assert.deepEqual(facets.map(facet=>[facet.key,facet.scopeKey]),[['hasil','hasils'],['gerbang','gerbangs']]);
  assert.deepEqual(auditFacetValues(facets[0]),['lolos','ditolak_gerbang','gagal_eksekusi']);
  assert.equal(auditFacetLabel(facets[0],'ditolak_gerbang'),'Ditolak gerbang');
  assert.equal(auditFacetValues(facets[1]).length,13);
  assert.equal(auditFacetLabel(facets[1],'whitelist'),GERBANG_SQL_LABEL.whitelist);
  assert.equal(auditFacetLabel(facets[1],'tak_dikenal'),'tak_dikenal');
  assert.equal(sqlFacets(null).length,2);
});

test('auditAppliedCount dan chip memakai hasils/gerbangs untuk facet SQL',()=>{
  const scope=auditScope(new URLSearchParams('hasil=lolos&hasil=gagal_eksekusi&gerbang=whitelist&fase=initial&provider=openai&status=error&category=data_query'));
  const facets=sqlFacets();
  assert.equal(auditAppliedCount(scope,facets),3);
  assert.equal(auditAppliedCount(scope,[facets[1]]),1);
  // fase basi dari URL tidak dihitung pada tampilan SQL
  assert.equal(auditAppliedCount(auditScope(new URLSearchParams('fase=initial&sumber=uji')),facets),0);
  const chips=auditFilterChips(scope,facets);
  assert.deepEqual(chips.map(chip=>chip.label),['Hasil: Lolos','Hasil: Gagal eksekusi',`Gerbang: ${GERBANG_SQL_LABEL.whitelist}`]);
  assert.deepEqual(chips[0].clear,{hasils:['gagal_eksekusi']});
  assert.deepEqual(chips[2].clear,{gerbangs:[]});
  assert.deepEqual(auditParams(scope,false).getAll('gerbang'),['whitelist']);
});

test('sqlPratinjau: satu baris, terpotong, tidak mengubah yang pendek',()=>{
  assert.equal(sqlPratinjau('SELECT 1'),'SELECT 1');
  assert.equal(sqlPratinjau('SELECT a,\n   b\n\tFROM t'),'SELECT a, b FROM t');
  const panjang=`SELECT ${'kolom, '.repeat(100)}x FROM t`;
  const hasil=sqlPratinjau(panjang,50);
  assert.equal(hasil.length,50);
  assert.equal(hasil.endsWith('…'),true);
  assert.equal(hasil.includes('\n'),false);
  assert.equal(sqlPratinjau('x'.repeat(50),50),'x'.repeat(50));
  assert.equal(sqlPratinjau('x'.repeat(51),50).length,50);
  assert.equal(sqlPratinjau(panjang).length<=160,true);
  for(const kosong of [null,undefined,'','   \n ',42,{}]) assert.equal(sqlPratinjau(kosong),null,String(kosong));
});

test('sqlFinalBeda: final_sql hanya bila ada dan berbeda dari sql',()=>{
  assert.equal(sqlFinalBeda(baris()),'SELECT 1 LIMIT 100');
  assert.equal(sqlFinalBeda(baris({final_sql:'SELECT 1'})),null);
  assert.equal(sqlFinalBeda(baris({final_sql:null})),null);
  assert.equal(sqlFinalBeda(baris({final_sql:'  '})),null);
  assert.equal(sqlFinalBeda(baris({sql:null})),'SELECT 1 LIMIT 100');
  for(const bad of [null,undefined,{},'x',[]]) assert.equal(sqlFinalBeda(bad),null);
});

test('sqlTeksBukti: teks apa adanya, objek jadi JSON, kosong jadi null',()=>{
  assert.equal(sqlTeksBukti('Estimasi cost'),'Estimasi cost');
  assert.equal(sqlTeksBukti({total_cost:12.5,plan_rows:3}),'{\n  "total_cost": 12.5,\n  "plan_rows": 3\n}');
  assert.equal(sqlTeksBukti(0),'0');
  for(const kosong of [null,undefined,'','  ',{},[]]) assert.equal(sqlTeksBukti(kosong),null,JSON.stringify(kosong));
  // nilai yang tak bisa diserialkan tidak melempar
  const melingkar={};melingkar.sendiri=melingkar;
  assert.equal(typeof sqlTeksBukti(melingkar),'string');
});

test('auditTautanLlm menyaring panggilan LLM per log induk (semua sumber dan periode) dan ditolak untuk id tak sah',()=>{
  assert.equal(auditTautanLlm(12),'/admin/audit-log/llm?log=12&sumber=semua&period=all');
  assert.equal(auditTautanLlm('12'),'/admin/audit-log/llm?log=12&sumber=semua&period=all');
  for(const bad of [null,undefined,'',0,-3,'abc','1.5','12:0',NaN]) assert.equal(auditTautanLlm(bad),null,String(bad));
  // kontrak: tab LLM membaca `log` sebagai induk
  const scope=auditScope(new URLSearchParams(auditTautanLlm(12).split('?')[1]));
  assert.deepEqual([scope.induk,scope.sumber,scope.period],['12','semua','all']);
  // tautan ke log induk di Aktivitas tidak berubah
  assert.equal(auditTautanLog(12),'/admin/audit-log?log_id=12&sumber=semua&period=all');
});

test('objek: satu helper bersama',()=>{
  assert.deepEqual(objek({a:1}),{a:1});
  for(const bad of [null,undefined,[],'x',3]) assert.deepEqual(objek(bad),{});
});

test('sqlJudul: nomor percobaan dari indeks, tunggal berlabel, tahan baris kosong',()=>{
  assert.equal(sqlJudul(baris()),'Log #12 · Percobaan ke-1');
  assert.equal(sqlJudul(baris({id:'12:3',indeks:3})),'Log #12 · Percobaan ke-4');
  assert.equal(sqlJudul(baris({tunggal:true})),'Log #12 · SQL tercatat tunggal');
  assert.equal(sqlJudul({log_id:9}),'Log #9');
  for(const bad of [null,undefined,{},'x',[],{log_id:null,indeks:2}]) assert.equal(sqlJudul(bad),'Query SQL',JSON.stringify(bad));
});
