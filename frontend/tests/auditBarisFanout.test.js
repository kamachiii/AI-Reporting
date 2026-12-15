import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {llmRowView,sqlJudul,auditTautanLog,auditTautanLlm,auditTautanSql} from '../src/utils/auditLog.js';

const AKAR=join(fileURLToPath(new URL('.', import.meta.url)),'..','src','components','Admin','audit');
const sumber=nama=>readFileSync(join(AKAR,nama),'utf8');

// Id baris fan-out dari backend: `log:tab-tersandi:indeks` (tab "Stok/Gudang: A").
const ID_FANOUT='9:Stok%2FGudang%3A%20A:1';
const llm=(ekstra={})=>({id:'9:1',log_id:9,tab:'',indeks:1,provider_model:'gpt-4o',fase:'initial',hasil:'response',durasi_ms:10,
  token:{prompt:1,completion:2,cached:0,total:3},trace:{phase:'initial',outcome:'response'},...ekstra});
const sql=(ekstra={})=>({id:'9:1',log_id:9,tab:'',indeks:1,sql:'SELECT 1',hasil:'lolos',meta:false,duplikat:false,tunggal:false,
  attempt:{sql:'SELECT 1'},...ekstra});

test('baris LLM fan-out menampilkan label tab di judul, baris tingkat log tidak',()=>{
  assert.equal(llmRowView(llm({id:ID_FANOUT,tab:'Stok/Gudang: A'})).judul,'Log #9 · Tab Stok/Gudang: A · Panggilan ke-2');
  assert.equal(llmRowView(llm()).judul,'Log #9 · Panggilan ke-2');
  for(const tab of [undefined,null,'',5,{}]) assert.equal(llmRowView(llm({tab})).judul,'Log #9 · Panggilan ke-2',String(tab));
});

test('baris SQL fan-out menampilkan label tab di judul, baris tingkat log dan tunggal tidak',()=>{
  assert.equal(sqlJudul(sql({id:ID_FANOUT,tab:'Stok/Gudang: A'})),'Log #9 · Tab Stok/Gudang: A · Percobaan ke-2');
  assert.equal(sqlJudul(sql()),'Log #9 · Percobaan ke-2');
  assert.equal(sqlJudul(sql({tunggal:true,indeks:0})),'Log #9 · SQL tercatat tunggal');
  for(const tab of [undefined,null,'',5,{}]) assert.equal(sqlJudul(sql({tab})),'Log #9 · Percobaan ke-2',String(tab));
});

test('label tab dirender sebagai teks (nama tab berisi markup tidak diubah dan tidak diurai)',()=>{
  const tab='<b>Penjualan</b> é中';
  assert.equal(llmRowView(llm({tab})).judul,`Log #9 · Tab ${tab} · Panggilan ke-2`);
  assert.ok(!/dangerouslySetInnerHTML/.test(sumber('LogTurunanList.jsx')+sumber('LlmLogTab.jsx')+sumber('SqlLogTab.jsx')));
});

test('tautan silang dari baris fan-out memakai log_id, bukan id baris tersandi',()=>{
  const baris=llm({id:ID_FANOUT,tab:'Stok/Gudang: A'});
  for(const buat of [auditTautanLog,auditTautanLlm,auditTautanSql]) {
    const url=buat(baris.log_id);
    assert.ok(url && !url.includes('%2F') && !url.includes('Stok'),url);
  }
  assert.match(auditTautanSql(baris.log_id),/\?log=9&/);
  assert.match(auditTautanLog(baris.log_id),/log_id=9&/);
  // Memberi id baris sebagai id log ditolak: id baris tidak pernah dipakai sebagai tautan.
  for(const buat of [auditTautanLog,auditTautanLlm,auditTautanSql]) assert.equal(buat(ID_FANOUT),null);
});

test('id baris hanya kunci buram: tab dan panel tidak mengurai id, tautan memakai log_id',()=>{
  for(const nama of ['LlmLogTab.jsx','SqlLogTab.jsx','LlmDetailPanel.jsx','SqlDetailPanel.jsx','LogTurunanList.jsx','useBarisTerpilih.js']) {
    const isi=sumber(nama);
    assert.ok(!/\.id\.(split|slice|substring|match|replace)\(|decodeURIComponent|indexOf\(':'\)/.test(isi),nama);
  }
  assert.match(sumber('LlmDetailPanel.jsx'),/auditTautanLog\(row\?\.log_id\)/);
  assert.match(sumber('SqlDetailPanel.jsx'),/auditTautanLog\(row\?\.log_id\)/);
  // Pilihan baris mencocokkan id apa adanya (string utuh), termasuk bentuk fan-out.
  assert.match(sumber('LlmLogTab.jsx'),/item\.id===selectedId/);
  assert.match(sumber('SqlLogTab.jsx'),/item\.id===selectedId/);
  assert.match(sumber('LogTurunanList.jsx'),/key=\{row\.id\}/);
});
