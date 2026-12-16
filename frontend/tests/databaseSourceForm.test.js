import test from 'node:test';
import assert from 'node:assert/strict';
import { databaseForm, databasePayload, changeDatabaseEngine, changeDatabaseTls, databaseFormErrors } from '../src/utils/databaseSourceForm.js';

test('engine defaults and native port change without overwriting custom port', () => {
  const first=databaseForm();
  const changed=changeDatabaseEngine(first,'sqlserver');
  assert.equal(changed.db_port,'1433');
  assert.equal(changed.schemas,'dbo');
  assert.equal(changeDatabaseEngine({...first,db_port:'15432'},'mysql').db_port,'15432');
});

test('legacy PostgreSQL edit retains options and password is never restored', () => {
  const form=databaseForm({db_name:'dms',db_password:'encrypted',db_port:5432});
  const payload=databasePayload(form,1);
  assert.equal(form.db_password,'');
  assert.equal(payload.db_engine,'postgresql');
  assert.equal(payload.connection_options,undefined);
  assert.deepEqual(payload.db_schemas,['public']);
});

test('MySQL database is the schema and metadata remains structured', () => {
  const form={...changeDatabaseEngine(databaseForm(),'mysql'),db_name:'dealer'};
  const payload=databasePayload(form);
  assert.deepEqual(payload.db_schemas,['dealer']);
  assert.equal(payload.connection_options.tls_mode,'verify');
  const edit=databaseForm({...payload,db_schemas:JSON.stringify(payload.db_schemas),connection_options:JSON.stringify(payload.connection_options)});
  assert.equal(edit.schemas,'dealer');
});

test('ClickHouse uses HTTP/TLS ports, preserves custom ports and selected database', () => {
  const form={...changeDatabaseEngine(databaseForm(),'clickhouse'),db_name:'fixture'};
  assert.equal(form.db_port,'8443');
  assert.equal(changeDatabaseTls(form,'disable').db_port,'8123');
  assert.equal(changeDatabaseTls({...form,db_port:'18123'},'disable').db_port,'18123');
  assert.deepEqual(databasePayload(form).db_schemas,['fixture']);
});

test('CA options are cleared and omitted from payload when certificate verification is disabled', () => {
  const verified={...changeDatabaseEngine(databaseForm(),'postgresql'),ca_file:'/etc/dms/private-ca.pem',server_hostname:'db.internal'};
  for(const tls_mode of ['require','disable']){
    const changed=changeDatabaseTls(verified,tls_mode);
    assert.equal(changed.ca_file,'');
    assert.equal(changed.server_hostname,'');
    assert.deepEqual(databasePayload(changed).connection_options,{tls_mode,ca_file:null,server_hostname:null});
  }
});

test('CA and certificate hostname are only restored for supported verified engines', () => {
  const postgres=databaseForm({db_engine:'postgresql',connection_options:{tls_mode:'verify',ca_file:'/etc/dms/ca.pem',server_hostname:'ignored'}});
  assert.equal(postgres.ca_file,'/etc/dms/ca.pem');
  assert.equal(postgres.server_hostname,'');
  const sqlserver=databaseForm({db_engine:'sqlserver',connection_options:{tls_mode:'verify',ca_file:'/etc/dms/ca.pem',server_hostname:'db.internal'}});
  assert.equal(sqlserver.ca_file,'');
  assert.equal(sqlserver.server_hostname,'db.internal');
  assert.deepEqual(databasePayload(sqlserver).connection_options,{tls_mode:'verify',ca_file:null,server_hostname:'db.internal'});
});

test('connection step checks identity and endpoint without requiring credentials early', () => {
  const blank=databaseForm();
  const errors=databaseFormErrors(blank,{step:0});
  assert.ok(errors.name && errors.db_host && errors.db_name);
  assert.equal(errors.db_password,undefined);
  assert.deepEqual(databaseFormErrors({...blank,name:'DMS',db_host:'localhost',db_name:'dealer'},{step:0}),{});
});

test('port must be an integer in range and custom ports survive engine changes', () => {
  const valid={...databaseForm(),name:'DMS',db_host:'localhost',db_name:'dealer'};
  for(const port of ['','0','65536','12.5','NaN'])assert.ok(databaseFormErrors({...valid,db_port:port},{step:0}).db_port);
  assert.equal(databaseFormErrors({...valid,db_port:'18123'},{step:0}).db_port,undefined);
});

test('new source requires password while editing retains the stored credential', () => {
  const form={...databaseForm(),name:'DMS',db_host:'localhost',db_name:'dealer',db_username:'reader'};
  assert.ok(databaseFormErrors(form,{step:1}).db_password);
  assert.deepEqual(databaseFormErrors(form,{step:1,isEdit:true}),{});
  assert.ok(databaseFormErrors({...form,db_username:'   '},{step:1,isEdit:true}).db_username);
});

test('all five engine defaults create the same payload after changing UI steps', () => {
  for(const engine of ['postgresql','mysql','mariadb','sqlserver','clickhouse']){
    const form={...changeDatabaseEngine(databaseForm(),engine),name:'DMS',db_host:'localhost',db_name:'dealer',db_username:'reader',db_password:'synthetic'};
    assert.deepEqual(databaseFormErrors(form,{step:1}),{});
    assert.equal(databasePayload(form).db_engine,engine);
    assert.equal(databasePayload(form).db_password,'synthetic');
  }
});

test('leaving ClickHouse HTTP uses the next engine default instead of retaining 8123', () => {
  const http=changeDatabaseTls(changeDatabaseEngine(databaseForm(),'clickhouse'),'disable');
  assert.equal(changeDatabaseEngine(http,'sqlserver').db_port,'1433');
  assert.equal(changeDatabaseEngine({...http,db_port:'18123'},'sqlserver').db_port,'18123');
});

test('alasan hak akun: daftar dan kode SQL Server ditampilkan, akun SELECT-only kosong', async () => {
  const { alasanHakAkun } = await import('../src/utils/databaseSourceForm.js');
  assert.deepEqual(alasanHakAkun({ account_requirement: 'select_only', permission_reason: ['superuser', 'izin tulis tabel'] }),
    ['superuser', 'izin tulis tabel']);
  assert.deepEqual(alasanHakAkun({ account_requirement: 'select_only', permission_reason: 'elevated_role' }),
    ['peran administrator (sysadmin/db_owner/db_securityadmin)']);
  assert.deepEqual(alasanHakAkun({ permissions_ready: true }), []);
  assert.deepEqual(alasanHakAkun(undefined), []);
});

test('mesin sebelumnya tidak dikenal: port tidak diubah, mesin baru tetap diterapkan', () => {
  const asal={...databaseForm(),db_engine:'oracle',db_port:'1521',schemas:'lama',ca_file:'/x.pem',server_hostname:'h'};
  const hasil=changeDatabaseEngine(asal,'sqlserver');
  assert.equal(hasil.db_engine,'sqlserver');
  assert.equal(hasil.db_port,'1521');
  assert.equal(hasil.schemas,'dbo');
  assert.equal(hasil.tls_mode,'verify');
  assert.equal(hasil.ca_file,'');
  assert.equal(hasil.server_hostname,'');
  const kosong=changeDatabaseEngine({...databaseForm(),db_engine:undefined,db_port:'5432'},'mysql');
  assert.equal(kosong.db_engine,'mysql');
  assert.equal(kosong.db_port,'5432');
});

test('mesin tujuan tidak dikenal: formulir dikembalikan apa adanya', () => {
  const form=databaseForm();
  assert.equal(changeDatabaseEngine(form,'oracle'),form);
});

test('payload dengan mesin tidak dikenal memakai nama database sebagai skema, tanpa galat', () => {
  const form={...databaseForm(),db_engine:'oracle',db_name:'dealer',schemas:''};
  assert.deepEqual(databasePayload(form).db_schemas,['dealer']);
});
