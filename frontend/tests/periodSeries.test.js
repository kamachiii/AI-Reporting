import test from 'node:test';
import assert from 'node:assert/strict';
import { deteksiKecocokanGrafik } from '../src/utils/chartData.js';
import { selectPeriodSeries } from '../src/utils/periodSeries.js';

test('urutan baris dan kolom tidak mengubah nilai, urutan periode, atau identitas seri',()=>{
  const columns=['year','month','branch','average'];
  const rows=[[2025,2,2,1.5],[2024,12,1,0],[2025,2,1,null]];
  const metadata={branch:{kind:'dimension'},average:{kind:'quantity',aggregation:'avg',additive:false}};
  const a=deteksiKecocokanGrafik(columns,rows,metadata);
  const b=deteksiKecocokanGrafik(['average','branch','month','year'],rows.toReversed().map(r=>[r[3],r[2],r[1],r[0]]),metadata);
  for (const result of [a,b]) {
    assert.equal(result.cocok,true);
    assert.deepEqual(result.chartData.map(row=>row._periodKey),['2024-12','2025-01','2025-02']);
    for (const [year,month,branch,value] of rows) {
      const point=result.chartData.find(p=>p._periodKey===`${year}-${String(month).padStart(2,'0')}`);
      const series=result.series.find(s=>s.entityLabel===String(branch));
      assert.equal(point[series.key],value);
    }
  }
});

test('kode identitas dan dimensi lain dipertahankan meski nama tampilan sama',()=>{
  const columns=['tahun','bulan','kode_model','nama_model','cabang','unit'];
  const rows=[[2024,1,'A','Model','X',1],[2024,1,'B','Model','X',2],[2024,1,'A','Model','Y',3]];
  const config=deteksiKecocokanGrafik(columns,rows,{nama_model:{kind:'dimension',dimension_role:'entity_name'},unit:{kind:'quantity'}});
  assert.equal(config.series.length,3);
  assert.equal(new Set(config.series.map(s=>s.label)).size,3);
  assert.deepEqual(config.series.map(s=>config.chartData[0][s.key]),[1,2,3]);
});

test('tanggal ISO menjadi bulan-tahun dan konflik periode atau presisi tetap ditolak',()=>{
  const config=deteksiKecocokanGrafik(['month','category','unit'],[['2025-02-01','A',3],['2024-12-01','B',5]]);
  assert.equal(config.cocok,true);
  assert.deepEqual(config.chartData.map(row=>row[config.categoryCol]),['Desember 2024','Januari 2025','Februari 2025']);
  assert.equal(deteksiKecocokanGrafik(['tahun','bulan','model','unit'],[[2024,'2025-02-01','A',3]]).cocok,false);
  assert.equal(deteksiKecocokanGrafik(['tahun','bulan','model','unit'],[[2024,13,'A',3]]).cocok,false);
  assert.equal(deteksiKecocokanGrafik(['tahun','bulan','model','unit'],[[2024,1,'A','9007199254740993']]).cocok,false);
});

test('pemilihan seri tidak memotong data dan sumbu dua satuan tetap benar',()=>{
  const config=deteksiKecocokanGrafik(['tahun','bulan','mekanik','unit','omzet'],[[2024,1,'A',1,2],[2024,2,'B',3,4]],{unit:{kind:'quantity'},omzet:{kind:'money'}});
  assert.equal(config.mixedUnits,true);
  const selected=selectPeriodSeries(config,[config.series[0].entityKey]);
  assert.equal(selected.series.length,2);
  assert.equal(selected.moneyCols.length,1);
  assert.equal(selected.sourceRowCount,2);
  assert.strictEqual(selected.chartData,config.chartData);
  assert.deepEqual(selectPeriodSeries(config,[]).series,[]);
});

test('bulan tanpa baris menjadi celah kalender, tidak menjadi transaksi nol',()=>{
  const rows=[[2024,12,'A',0],[2025,2,'A',4]];
  const config=deteksiKecocokanGrafik(['tahun','bulan','model','unit'],rows);
  assert.deepEqual(config.chartData.map(p=>p._periodKey),['2024-12','2025-01','2025-02']);
  assert.equal(config.chartData[1][config.series[0].key],undefined);
  assert.equal(config.sourceRowCount,2);
  assert.deepEqual(rows,[[2024,12,'A',0],[2025,2,'A',4]]);
});

test('identitas berbeda tidak boleh mendapat label seri yang sama setelah trim',()=>{
  const config=deteksiKecocokanGrafik(['tahun','bulan','model','unit'],[[2024,1,'A',1],[2024,1,' A ',2]]);
  assert.equal(config.cocok,false);
  assert.match(config.reason,/label/i);
});
