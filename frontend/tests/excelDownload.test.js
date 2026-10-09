import test from 'node:test';
import assert from 'node:assert/strict';
import { excelFilename, downloadExcel, XLSX_MIME } from '../src/utils/excelDownload.js';

test('nama laporan berasal dari header, mendukung filename UTF-8', () => {
  assert.equal(excelFilename('attachment; filename="Laporan_pembelian_TST_01.xlsx"','TST_01'),'Laporan_pembelian_TST_01.xlsx');
  assert.equal(excelFilename("attachment; filename=fallback.xlsx; filename*=UTF-8''Laporan%20Servis.xlsx",'TST_01'),'Laporan Servis.xlsx');
  assert.equal(excelFilename(undefined,'TST_01'),'Laporan_TST_01.xlsx');
});

test('nama selalu aman dan memiliki ekstensi Excel', () => {
  assert.equal(excelFilename('attachment; filename="../laporan"','TST_01'),'laporan.xlsx');
  assert.equal(excelFilename("attachment; filename*=UTF-8''%invalid",'TST_01'),'Laporan_TST_01.xlsx');
  assert.equal(excelFilename('attachment; filename=""','TST_01'),'Laporan_TST_01.xlsx');
});

test('unduhan menyertakan MIME Excel dan tidak mencabut URL sebelum browser memakainya', async () => {
  let savedBlob,anchor,cleanup;
  const env={document:{createElement(){anchor={click(){this.clicked=true;},remove(){this.removed=true;}};return anchor;},body:{appendChild(a){assert.equal(a,anchor);}}},
    URL:{createObjectURL(blob){savedBlob=blob;return 'blob:test';},revokeObjectURL(url){assert.equal(url,'blob:test');anchor.revoked=true;}},
    setTimeout(fn,delay){assert.ok(delay>=1000);cleanup=fn;}};
  const data=new Blob([new Uint8Array([80,75,3,4])]);
  const name=downloadExcel({data,headers:{'content-disposition':'attachment; filename="Laporan_2024.xlsx"'}},'TST_01',env);
  assert.equal(name,'Laporan_2024.xlsx');
  assert.equal(savedBlob.type,XLSX_MIME);
  assert.deepEqual(new Uint8Array(await savedBlob.arrayBuffer()),new Uint8Array([80,75,3,4]));
  assert.equal(anchor.download,name);
  assert.equal(anchor.clicked,true);
  assert.equal(anchor.revoked,undefined);
  cleanup();
  assert.equal(anchor.revoked,true);
});
