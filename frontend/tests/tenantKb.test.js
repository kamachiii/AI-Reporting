import test from 'node:test';
import assert from 'node:assert/strict';
import { kbEntries, writeKbEntry, removeKbEntry, kbChanges, parseKbObject, entryValues, KB_SECTIONS } from '../src/utils/tenantKb.js';

test('editing a definition preserves every other section and opaque document metadata', () => {
  const kb={glossary:[{istilah:'Omzet',arti:'Nilai akhir'}],knowledge_items:[{id:'old',metadata:{custom:{x:1}}}],tabel_dilarang:['secret'],nilai_map:{'t.status':{'0':'Aktif'}}};
  const before=JSON.stringify(kb);
  const next=writeKbEntry(kb,'glossary',0,{istilah:'Omzet',arti:'Definisi disahkan'});
  assert.equal(JSON.stringify(kb),before);
  assert.deepEqual(next.knowledge_items,kb.knowledge_items);
  assert.deepEqual(next.tabel_dilarang,kb.tabel_dilarang);
  assert.deepEqual(kbChanges(kb,next),[{key:'glossary',label:'Definisi & metrik',before:1,after:1}]);
});
test('column notes rename keys safely and reject collisions', () => {
  const kb={catatan_kolom:{'a.x':'lama','a.y':'lain'}};
  assert.throws(()=>writeKbEntry(kb,'catatan_kolom','a.x',{column:'a.y',note:'baru'}),/sudah ada/);
  const next=writeKbEntry(kb,'catatan_kolom','a.x',{column:'a.z',note:'baru'});
  assert.deepEqual(next.catatan_kolom,{'a.y':'lain','a.z':'baru'});
});
test('code zero is preserved and duplicate or empty code meanings are rejected', () => {
  const values={column:'a.status',values:[{code:'0',meaning:'Aktif'},{code:'1',meaning:'Batal'}]};
  const next=writeKbEntry({},'nilai_map',null,values);
  assert.deepEqual(next.nilai_map,{'a.status':{'0':'Aktif','1':'Batal'}});
  assert.throws(()=>writeKbEntry({},'nilai_map',null,{...values,values:[...values.values,{code:'0',meaning:'Lain'}]}),/duplikat/);
  assert.throws(()=>writeKbEntry({},'nilai_map',null,{...values,values:[{code:'0',meaning:''}]}),/wajib/);
});
test('new SQL example has explicit dialect and owner, old metadata survives edits', () => {
  const values={kind:'example',content:'Penjualan valid',question:'Total?',sql_example:'SELECT 1',db_engine:'clickhouse',source_reference:'Laporan resmi'};
  const created=writeKbEntry({},'knowledge_items',null,values,{branch:'FIX_CH',id:'new'});
  const item=created.knowledge_items[0];
  assert.deepEqual(item.metadata,{kb_scope:'tenant',branch_code:'FIX_CH',db_engine:'clickhouse',source_reference:'Laporan resmi'});
  item.metadata.extra={nested:true};
  const edited=writeKbEntry(created,'knowledge_items',0,{...entryValues('knowledge_items',kbEntries(created,'knowledge_items')[0]),content:'Revisi'},{branch:'FIX_CH'});
  assert.equal(edited.knowledge_items[0].id,'new');
  assert.deepEqual(edited.knowledge_items[0].metadata.extra,{nested:true});
  assert.throws(()=>writeKbEntry({},'knowledge_items',null,{...values,db_engine:''},{branch:'FIX_CH',id:'a'}),/dialek/);
});
test('legacy examples keep PostgreSQL default visible without rewriting on read', () => {
  const kb={knowledge_items:[{id:'legacy',kind:'example',content:'x',question:'q',sql_example:'SELECT 1',metadata:{kb_scope:'tenant',branch_code:'A'}}]};
  assert.equal(entryValues('knowledge_items',kbEntries(kb,'knowledge_items')[0]).db_engine,'postgresql');
  assert.equal(kb.knowledge_items[0].metadata.db_engine,undefined);
});
test('search includes labels and meanings and deletion touches only one entry', () => {
  const kb={nilai_map:{'t.status':{'0':'Aktif'}},glossary:[{istilah:'A',arti:'B'},{istilah:'C',arti:'D'}]};
  assert.match(kbEntries(kb,'nilai_map')[0].search,/aktif/);
  assert.deepEqual(removeKbEntry(kb,'glossary',0).glossary,[{istilah:'C',arti:'D'}]);
  assert.deepEqual(removeKbEntry(kb,'nilai_map','t.status').nilai_map,{});
});
test('JSON mode rejects arrays and preserves all existing sections on round trip', () => {
  assert.throws(()=>parseKbObject('[]'),/objek/);
  assert.throws(()=>parseKbObject('null'),/objek/);
  const kb={tabel_diizinkan:['a'],kolom_dikecualikan:['a.secret'],relasi_tabel:[]};
  assert.deepEqual(parseKbObject(JSON.stringify(kb)),kb);
  assert.deepEqual(kbChanges(kb,parseKbObject(JSON.stringify(kb))),[]);
});
test('legacy reference questions preserve optional fields and relations remain explicit', () => {
  const next=writeKbEntry({},'contoh_tanya',null,{tanya:'Per model',tables:'a, b',agg:'SUM(nilai)',time_range:''});
  assert.deepEqual(next.contoh_tanya,[{tanya:'Per model',tabel:['a','b'],agg:'SUM(nilai)'}]);
  assert.throws(()=>writeKbEntry({},'relasi_tabel',null,{tabel:'a'}),/wajib/);
  assert.equal(KB_SECTIONS.length,6);
});
