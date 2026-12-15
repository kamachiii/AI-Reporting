import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {FASE_LABEL,HASIL_LLM_LABEL,HASIL_SQL_LABEL,GERBANG_SQL_LABEL,auditStates,llmFacets,sqlFacets} from '../src/utils/auditLog.js';

// Himpunan tertutup di backend (nilai sah filter) harus sama dengan peta label frontend. Tes ini membaca sumber Python
// dan gagal bila salah satu sisi menambah/menghapus nilai tanpa sisi lain (mencegah filter yang menawarkan nilai 422
// atau nilai sah yang tampil mentah).
const akar=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..','..','backend');
const adaBackend=fs.existsSync(akar);
const opt={skip:adaBackend ? false : 'Direktori backend/ tidak ada (frontend dijalankan terpisah).'};

const baca=relatif=>{
  const berkas=path.join(akar,'app','services',relatif);
  assert.ok(fs.existsSync(berkas),`Berkas backend tidak ditemukan: ${berkas}`);
  return fs.readFileSync(berkas,'utf8');
};
// Buang komentar `# ...` yang berada di luar string.
function tanpaKomentar(teks) {
  let hasil='',kutip='';
  for(let i=0;i<teks.length;i++) {
    const c=teks[i];
    if(kutip) {hasil+=c;if(c==='\\') hasil+=teks[++i] ?? '';else if(c===kutip) kutip='';continue;}
    if(c==='"' || c==="'") {kutip=c;hasil+=c;continue;}
    if(c==='#') {while(i<teks.length && teks[i]!=='\n') i++;hasil+='\n';continue;}
    hasil+=c;
  }
  return hasil;
}
const literal=teks=>{const m=/^(["'])(.*)\1$/s.exec(teks.trim());return m ? m[2] : null;};
// Konstanta string sederhana (`A = "x"`) dan buka-bungkus (`A, B = "x", "y"`) untuk menyelesaikan nama di dalam himpunan.
function konstantaString(teks) {
  const peta=new Map();
  for(const m of teks.matchAll(/^(\w+(?:\s*,\s*\w+)*)\s*=\s*(.+)$/gm)) {
    const nama=m[1].split(',').map(n=>n.trim()),nilai=m[2].split(',').map(literal);
    if(nama.length===nilai.length && nilai.every(v=>v!==null)) nama.forEach((n,i)=>peta.set(n,nilai[i]));
  }
  return peta;
}
// Isi di dalam kurung pembuka pertama setelah `NAMA =` (tuple, set, frozenset(...), dst.), sadar string dan kurung bersarang.
// `tambahan`: sumber lain yang mendefinisikan konstanta bernama yang dipakai himpunan (mis. `audit_nilai.py`).
function himpunanPython(teks,nama,berkas,tambahan='') {
  const bersih=tanpaKomentar(teks);
  const awal=new RegExp(`^${nama}\\s*(?::[^=\\n]+)?=\\s*`,'m').exec(bersih);
  assert.ok(awal,`Konstanta ${nama} tidak ditemukan di ${berkas}; sesuaikan tes ini bila namanya berubah.`);
  let i=awal.index+awal[0].length;
  while(i<bersih.length && !'([{'.includes(bersih[i])) {
    assert.ok(bersih[i]!=='\n',`Konstanta ${nama} di ${berkas} bukan tuple/set/frozenset literal.`);
    i++;
  }
  const buka=bersih[i],tutup={'(':')','[':']','{':'}'}[buka];
  let kedalaman=0,kutip='',mulai=i+1;
  for(;i<bersih.length;i++) {
    const c=bersih[i];
    if(kutip) {if(c==='\\') i++;else if(c===kutip) kutip='';continue;}
    if(c==='"' || c==="'") {kutip=c;continue;}
    if('([{'.includes(c)) kedalaman++;
    else if(')]}'.includes(c)) {kedalaman--;if(kedalaman===0) {
      assert.equal(c,tutup,`Kurung ${nama} di ${berkas} tidak seimbang.`);
      return elemen(bersih.slice(mulai,i),nama,berkas,konstantaString(`${bersih}\n${tanpaKomentar(tambahan)}`));
    }}
  }
  assert.fail(`Konstanta ${nama} di ${berkas} tidak ditutup.`);
}
function elemen(isi,nama,berkas,peta) {
  const hasil=[];
  isi=isi.trim();
  if(/^[(\[{]/.test(isi) && /[)\]}]$/.test(isi)) isi=isi.slice(1,-1); // frozenset({...}): buka satu lapis
  for(const mentah of isi.split(',')) {
    const bagian=mentah.trim();
    if(!bagian) continue;
    const nilai=literal(bagian) ?? (peta.has(bagian) ? peta.get(bagian) : null);
    assert.notEqual(nilai,null,`Elemen "${bagian}" di ${nama} (${berkas}) bukan string literal atau konstanta string yang dikenal.`);
    hasil.push(nilai);
  }
  assert.ok(hasil.length>0,`Konstanta ${nama} di ${berkas} kosong.`);
  return hasil;
}
const urut=daftar=>[...daftar].sort();
const sama=(frontend,backend,nama)=>assert.deepEqual(urut(frontend),urut(backend),`${nama}: frontend dan backend berbeda. Perbarui kedua sisi bersamaan.`);
const nilaiOpsi=(facets,kunci)=>{
  const facet=facets().find(f=>f.key===kunci);
  assert.ok(facet,`Facet ${kunci} tidak ditemukan.`);
  return facet.options.map(o=>o.value);
};

const TURUNAN='audit_log_turunan.py',ADMIN='audit_log_admin.py',NILAI='audit_nilai.py';

test('FASE_VALID backend sama dengan FASE_LABEL dan opsi facet Fase',opt,()=>{
  const be=himpunanPython(baca(TURUNAN),'FASE_VALID',TURUNAN);
  sama(Object.keys(FASE_LABEL),be,'FASE_LABEL');
  sama(nilaiOpsi(llmFacets,'fase'),be,'opsi facet Fase');
});

test('HASIL_VALID backend sama dengan HASIL_LLM_LABEL; opsi filter tanpa usage_recording_failed',opt,()=>{
  const be=himpunanPython(baca(TURUNAN),'HASIL_VALID',TURUNAN);
  sama(Object.keys(HASIL_LLM_LABEL),be,'HASIL_LLM_LABEL');
  // usage_recording_failed sah dan berlabel, tetapi tidak pernah tersimpan di log, jadi sengaja tidak ditawarkan.
  assert.ok(be.includes('usage_recording_failed'),'HASIL_VALID tidak lagi memuat usage_recording_failed; perbarui pengecualian tes ini.');
  sama(nilaiOpsi(llmFacets,'hasil'),be.filter(v=>v!=='usage_recording_failed'),'opsi facet Hasil LLM');
});

test('HASIL_SQL_VALID backend sama dengan HASIL_SQL_LABEL dan opsi facet Hasil SQL',opt,()=>{
  const be=himpunanPython(baca(TURUNAN),'HASIL_SQL_VALID',TURUNAN,baca(NILAI));
  sama(Object.keys(HASIL_SQL_LABEL),be,'HASIL_SQL_LABEL');
  sama(nilaiOpsi(sqlFacets,'hasil'),be,'opsi facet Hasil SQL');
});

test('GERBANG_VALID backend sama dengan GERBANG_SQL_LABEL dan opsi facet Gerbang',opt,()=>{
  const be=himpunanPython(baca(TURUNAN),'GERBANG_VALID',TURUNAN,baca(NILAI));
  sama(Object.keys(GERBANG_SQL_LABEL),be,'GERBANG_SQL_LABEL');
  sama(nilaiOpsi(sqlFacets,'gerbang'),be,'opsi facet Gerbang');
});

test('RESULT_STATUS_VALID backend sama dengan kunci auditStates',opt,()=>{
  sama(auditStates.map(([kunci])=>kunci),himpunanPython(baca(ADMIN),'RESULT_STATUS_VALID',ADMIN),'auditStates');
});

test('pembaca konstanta Python: tuple, set, konstanta bernama, komentar, dan galat yang jelas',()=>{
  const sumber=['A, B = "x", "y"','C = "z"','DAFTAR = (  # komentar',' "satu", "dua",  # lagi',' A, C,',')','HIMPUNAN = frozenset({"p", "q"})'].join('\n');
  assert.deepEqual(himpunanPython(sumber,'DAFTAR','uji.py'),['satu','dua','x','z']);
  assert.deepEqual(himpunanPython(sumber,'HIMPUNAN','uji.py'),['p','q']);
  assert.throws(()=>himpunanPython(sumber,'HILANG','uji.py'),/HILANG tidak ditemukan/);
  assert.throws(()=>himpunanPython('X = ("a", tak_dikenal)','X','uji.py'),/tak_dikenal/);
});
