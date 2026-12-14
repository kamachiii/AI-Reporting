import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {AKSI_ADMIN,auditAksiLabel,auditAksiTujuan,auditAksiTab,adminFacets,adminRowView,auditStates,auditStatus,auditAppliedCount,auditFilterChips,auditScope,auditParams,auditFacetValues,auditFacetLabel,auditTautanLog} from '../src/utils/auditLog.js';
import {TAB_ADMIN} from '../src/utils/tabAdmin.js';
import {bolehTab} from '../src/utils/aksesAdmin.js';

const adminSistem={role:'admin',is_platform_admin:true};
const baris=(ekstra={})=>({id:41,created_at:'2026-12-01T03:00:00Z',user_id:7,user_name:'root',branch_code:'GLOBAL',aksi:'user-create',objek:'budi',
  status:'success',result_status:'success',error_message:null,...ekstra});

// --- Daftar aksi dibaca dari sumber backend (penulis: audit_admin, catat_admin_wajib, catat_admin dan aliasnya) ---
const akar=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..','..','backend','app');
const adaBackend=fs.existsSync(path.join(akar,'services','admin_audit.py'));
const berkasPy=dir=>fs.readdirSync(dir,{withFileTypes:true}).flatMap(e=>e.isDirectory() ? e.name==='__pycache__' ? [] : berkasPy(path.join(dir,e.name)) : e.name.endsWith('.py') ? [path.join(dir,e.name)] : []);
// Argumen ke-3 sebuah panggilan (aksi), sadar tanda kutip dan kurung bersarang.
function argumenKetiga(teks,mulai) {
  let kedalaman=0,koma=0,kutip='',awal=-1;
  for(let i=mulai;i<teks.length;i++) {
    const c=teks[i];
    if(kutip) {if(c==='\\') i++;else if(c===kutip) kutip='';continue;}
    if(c==='"' || c==="'") {kutip=c;continue;}
    if('([{'.includes(c)) {kedalaman++;continue;}
    if(')]}'.includes(c)) {if(kedalaman===0) return awal<0 ? '' : teks.slice(awal,i);kedalaman--;continue;}
    if(c===',' && kedalaman===0) {koma++;if(koma===2) awal=i+1;else if(koma===3) return teks.slice(awal,i);}
  }
  return '';
}
function aksiDariBackend() {
  const aksi=new Set(),tanpaLiteral=[];
  for(const berkas of berkasPy(akar)) {
    if(berkas.endsWith(path.join('services','admin_audit.py'))) continue;
    const teks=fs.readFileSync(berkas,'utf8');
    for(const m of teks.matchAll(/@audit_admin\(\s*(["'])([^"']+)\1/g)) aksi.add(m[2]);
    const nama=['catat_admin_wajib','catat_admin',...[...teks.matchAll(/^(\w+)\s*=\s*catat_admin\s*$/gm)].map(m=>m[1])];
    for(const n of nama) for(const m of teks.matchAll(new RegExp(`(?<![\\w.])${n}\\(`,'g'))) {
      if(/def\s+$/.test(teks.slice(Math.max(0,m.index-8),m.index))) continue;
      const argumen=argumenKetiga(teks,m.index+m[0].length);
      const literal=[...argumen.matchAll(/(["'])([a-z][a-z0-9-]*)\1/g)].map(l=>l[2]);
      if(!literal.length) tanpaLiteral.push(`${path.basename(berkas)}: ${n}(...,${argumen.trim()})`);
      for(const l of literal) aksi.add(l);
    }
  }
  return {aksi,tanpaLiteral};
}

test('peta aksi sama dengan aksi yang ditulis backend (dua arah)',{skip:adaBackend ? false : 'sumber backend tidak ada di checkout ini (backend/app/services/admin_audit.py)'},()=>{
  const {aksi,tanpaLiteral}=aksiDariBackend();
  assert.deepEqual(tanpaLiteral,[],'panggilan dengan aksi non-literal tidak bisa diverifikasi');
  assert.ok(aksi.size>=70,`terbaca terlalu sedikit aksi: ${aksi.size}`);
  const kunci=Object.keys(AKSI_ADMIN);
  assert.deepEqual(kunci.filter(k=>!aksi.has(k)),[],'kunci peta tanpa penulis di backend');
  assert.deepEqual([...aksi].filter(k=>!kunci.includes(k)).sort(),[],'aksi backend yang belum ada di peta');
  // aksi tanpa kunci `aksi` jatuh ke kategori (audit_kelas.KATEGORI_ADMIN); itu tampil apa adanya, bukan kunci peta
  const kelas=fs.readFileSync(path.join(akar,'services','audit_kelas.py'),'utf8');
  const kategori=[...kelas.match(/KATEGORI_ADMIN\s*=\s*\(([^)]*)\)/s)[1].matchAll(/"([^"]+)"/g)].map(m=>m[1]);
  assert.ok(kategori.length>=4);
  for(const k of kategori) assert.equal(Object.hasOwn(AKSI_ADMIN,k),false,k);
});

test('label aksi memetakan semua aksi audit_admin yang dikenal',()=>{
  const labels=Object.keys(AKSI_ADMIN).map(auditAksiLabel);
  for(const [aksi,label] of Object.entries({'user-create':'Buat pengguna','tenant-kb-save':'Simpan KB cabang','ai-quota-reset':'Reset kuota AI','company-admin-granted':'Beri admin perusahaan','katalog-metrik-sahkan':'Sahkan metrik katalog'}))
    assert.equal(auditAksiLabel(aksi),label,aksi);
  for(const aksi of Object.keys(AKSI_ADMIN)) {
    const label=auditAksiLabel(aksi);
    assert.equal(typeof label,'string',aksi);assert.ok(label.trim(),aksi);assert.notEqual(label,aksi,aksi);
  }
  assert.equal(new Set(labels).size,labels.length,'label ganda membuat pilihan filter ambigu');
});

test('aksi tak dikenal kembali apa adanya, nilai kosong berlabel Belum tercatat',()=>{
  assert.equal(auditAksiLabel('aksi-baru'),'aksi-baru');
  assert.equal(auditAksiLabel('admin_error_incident'),'admin_error_incident');
  for(const nama of ['__proto__','constructor','toString','hasOwnProperty']) assert.equal(auditAksiLabel(nama),nama);
  for(const kosong of [null,undefined,'','  ',42,{},[]]) assert.equal(auditAksiLabel(kosong),'Belum tercatat',String(kosong));
});

test('tujuan tab per aksi, tenant-kb-save menang atas tenant- dan company-admin- atas company-',()=>{
  const harapan={
    'tenant-kb-save':'/admin/basis-pengetahuan','tenant-create':'/admin/database-tenant','tenant-delete-permanent-commit':'/admin/database-tenant',
    'tenant-zona-waktu':'/admin/database-tenant','db-connection-test':'/admin/database-tenant',
    'user-update':'/admin/pengguna','pengguna-nonaktif':'/admin/pengguna',
    'company-create':'/admin/perusahaan-cabang','branch-status':'/admin/perusahaan-cabang',
    'company-admin-granted':'/admin/delegasi-admin','company-admin-revoked':'/admin/delegasi-admin','platform-admin-bootstrap':'/admin/delegasi-admin','platform-admin-revoked':'/admin/delegasi-admin',
    'ai-config-test-all':'/admin/ai-config','ai-provider-models':'/admin/ai-config','ai-quota-update':'/admin/kuota-ai',
    'global-kb-sync':'/admin/basis-pengetahuan','glosarium-perusahaan-save':'/admin/basis-pengetahuan',
    'katalog-relasi-status':'/admin/katalog-data','kategori-mode-sumber':'/admin/kategori-akses',
    'role-perusahaan-create':'/admin/role-perusahaan','role-kategori-set':'/admin/role-perusahaan','role-cakupan-update':'/admin/role-perusahaan',
  };
  for(const [aksi,tujuan] of Object.entries(harapan)) assert.equal(auditAksiTujuan(aksi),tujuan,aksi);
  assert.equal(auditAksiTab('tenant-kb-save'),'Knowledge Base');
  assert.equal(auditAksiTab('company-admin-granted'),'Delegasi Admin');
  assert.equal(auditAksiTab('aksi-baru'),null);
});

test('tujuan null untuk aksi tak dikenal dan aksi tanpa tab pemilik yang jelas',()=>{
  for(const aksi of ['aksi-baru','tenant-baru','user-baru','admin_error_incident',null,undefined,'',42,{},'__proto__','constructor']) {
    assert.equal(auditAksiTujuan(aksi),null,String(aksi));
    assert.equal(auditAksiTab(aksi),null,String(aksi));
  }
  // UI penyuntingnya tidak ada di tab mana pun (endpoint dipakai klien lain): tidak ditebak
  for(const aksi of ['role-create','role-update','role-source-update']) assert.equal(auditAksiTujuan(aksi),null,aksi);
});

test('setiap tujuan adalah tab nyata yang bisa dibuka admin sistem',()=>{
  const tujuan=Object.keys(AKSI_ADMIN).map(auditAksiTujuan).filter(Boolean);
  assert.ok(tujuan.length>50);
  for(const url of new Set(tujuan)) {
    const tab=TAB_ADMIN.find(item=>`/admin/${item.path}`===url);
    assert.ok(tab,`${url} bukan tab di TAB_ADMIN`);
    assert.equal(bolehTab(adminSistem,tab.akses),true,url);
  }
});

test('adminFacets: aksi dari peta berlabel Indonesia, hasil dari auditStates, kunci cakupan yang ada',()=>{
  const facets=adminFacets();
  assert.deepEqual(facets.map(facet=>[facet.key,facet.scopeKey]),[['aksi','aksis'],['hasil','result_statuses']]);
  assert.deepEqual(auditFacetValues(facets[0]),Object.keys(AKSI_ADMIN));
  assert.equal(auditFacetLabel(facets[0],'user-create'),'Buat pengguna');
  assert.equal(auditFacetLabel(facets[0],'aksi-lama'),'aksi-lama');
  assert.deepEqual(auditFacetValues(facets[1]),auditStates.map(([key])=>key));
  for(const [key,label] of auditStates) assert.equal(auditFacetLabel(facets[1],key),label);
});

test('auditAppliedCount dan chip menghitung facet tampilan admin saja, params ke backend benar',()=>{
  const scope=auditScope(new URLSearchParams('aksi=user-create&aksi=aksi-lama&result_status=error&result_status=bukan-status&status=error&category=data_query&provider=x&fase=initial&hasil=lolos'));
  const facets=adminFacets();
  // result_status tak sah dibuang auditScope; status/kategori/provider/fase/hasil basi tidak dihitung
  assert.equal(auditAppliedCount(scope,facets),3);
  assert.equal(auditAppliedCount(auditScope(new URLSearchParams('fase=initial&hasil=lolos&sumber=uji')),facets),0);
  assert.deepEqual(auditFilterChips(scope,facets).map(chip=>chip.label),['Aksi: Buat pengguna','Aksi: aksi-lama','Hasil: Gagal']);
  assert.deepEqual(auditFilterChips(scope,facets)[2].clear,{result_statuses:[]});
  const params=auditParams(scope,false);
  assert.deepEqual(params.getAll('aksi'),['user-create','aksi-lama']);
  assert.deepEqual(params.getAll('result_status'),['error']);
});

test('adminRowView: nilai tampil dari baris API',()=>{
  const view=adminRowView(baris());
  assert.deepEqual(view,{aksi:'Buat pengguna',aksiMentah:'user-create',objek:'budi',aktor:'root',cabang:'GLOBAL',hasil:'success',error:null,
    tujuan:'/admin/pengguna',tujuanLabel:'Pengguna',tautanLog:auditTautanLog(41)});
  assert.equal(view.tautanLog,'/admin/audit-log?log_id=41&sumber=semua&period=all');
  const gagal=adminRowView(baris({aksi:'tenant-kb-save',result_status:'error',error_message:'Cabang tidak ditemukan',objek:'?',branch_code:''}));
  assert.equal(gagal.hasil,'error');assert.equal(gagal.error,'Cabang tidak ditemukan');
  assert.equal(gagal.objek,null);assert.equal(gagal.cabang,null);assert.equal(gagal.tujuan,'/admin/basis-pengetahuan');
  // tanpa user_name: id pengguna; tanpa keduanya: null
  assert.equal(adminRowView(baris({user_name:null})).aktor,'#7');
  assert.equal(adminRowView(baris({user_name:null,user_id:null})).aktor,null);
});

test('adminRowView tahan baris kosong, aksi null/tak dikenal, objek dan error hilang',()=>{
  for(const bad of [null,undefined,{},'x',[],42]) {
    const view=adminRowView(bad);
    assert.equal(view.aksi,'Belum tercatat',JSON.stringify(bad));
    assert.equal(view.aksiMentah,null);assert.equal(view.objek,null);assert.equal(view.aktor,null);assert.equal(view.cabang,null);
    assert.equal(view.error,null);assert.equal(view.tujuan,null);assert.equal(view.tujuanLabel,null);assert.equal(view.tautanLog,null);
    assert.equal(view.hasil,'other');
  }
  const baru=adminRowView(baris({aksi:'admin_error_incident',objek:null,error_message:'   ',result_status:'tak-dikenal',status:'weird'}));
  assert.equal(baru.aksi,'admin_error_incident');assert.equal(baru.aksiMentah,'admin_error_incident');
  assert.equal(baru.objek,null);assert.equal(baru.error,null);assert.equal(baru.tujuan,null);assert.equal(baru.hasil,'other');
  // hasil mengikuti auditStatus yang sama dengan Aktivitas
  assert.equal(adminRowView(baris()).hasil,auditStatus(baris()));
  // objek dan error dirender sebagai teks: nilai non-teks tidak diubah jadi markup, hanya diabaikan
  assert.equal(adminRowView(baris({objek:{a:1},error_message:7})).objek,null);
  assert.equal(adminRowView(baris({objek:'<img src=x onerror=alert(1)>'})).objek,'<img src=x onerror=alert(1)>');
});
