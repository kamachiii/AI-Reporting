import test from 'node:test';
import assert from 'node:assert/strict';
import { deteksiKecocokanGrafik } from '../src/utils/chartData.js';

test('pivot kosong dan nilai tidak tersedia tidak diganti transaksi nol dalam grafik', () => {
  const rows=[['Civic',null,3],['BR-V',29,null],['Nol nyata',0,0],['Kosong','  ',null]];
  const chart=deteksiKecocokanGrafik(['model','unit_2024','unit_2025'],rows,{
    model:{kind:'dimension',dimension_role:'entity_name'},unit_2024:{kind:'quantity'},unit_2025:{kind:'quantity'},
  });
  assert.equal(chart.chartData[0].unit_2024,null);
  assert.equal(chart.chartData[1].unit_2025,null);
  assert.equal(chart.chartData[2].unit_2024,0);
  assert.equal(chart.chartData[3].unit_2024,null);
  assert.deepEqual(rows,[['Civic',null,3],['BR-V',29,null],['Nol nyata',0,0],['Kosong','  ',null]]);
});

test('peringkat teknis tidak menjadi seri bisnis pada perbandingan tahunan', () => {
  const columns=['tahun','model','unit','ord'];
  const rows=[[2024,'A',354,1],[2025,'A',157,1],[2025,'B',3,10]];
  const chart=deteksiKecocokanGrafik(columns,rows,{
    tahun:{kind:'dimension',period_unit:'year'},model:{kind:'dimension',dimension_role:'entity_name'},
    unit:{kind:'quantity'},ord:{kind:'annotation',aggregation:'rank'},
  });
  assert.equal(chart.cocok,true);
  assert.deepEqual(chart.series.map(s=>s.metric),['unit','unit']);
  assert.equal(chart.chartData[0].series_2024_0,354);
  assert.equal(chart.chartData[0].series_2025_0,157);
  assert.equal(chart.chartData[1].series_2024_0,undefined);
  assert.deepEqual(rows,[[2024,'A',354,1],[2025,'A',157,1],[2025,'B',3,10]]);
});

test('typed money aliases and quantities use separate axes without changing numbers', () => {
  const chart=deteksiKecocokanGrafik(['bulan','x','y'],[[1,104,26636947500],[2,95,24437682300]],{
    x:{kind:'quantity'},y:{kind:'money'},
  });
  assert.equal(chart.mixedUnits,true);
  assert.deepEqual(chart.moneyCols,['y']);
  assert.equal(chart.chartData[0].x,104);
  assert.equal(chart.chartData[0].y,26636947500);
});

test('grafik memakai nama bulan, urutan SQL, dan angka metrik asli', () => {
  const rows = [[1, 100], [2, 47], [12, 160]];
  const chart = deteksiKecocokanGrafik(['month', 'unit_terjual'], rows);
  assert.equal(chart.title, 'Dinamika Tren Berdasarkan Bulan');
  assert.deepEqual(chart.chartData, [
    { month:'Januari', unit_terjual:100 },
    { month:'Februari', unit_terjual:47 },
    { month:'Desember', unit_terjual:160 },
  ]);
  assert.deepEqual(rows, [[1,100], [2,47], [12,160]]);
});
test('grafik lintas tahun memilih bulan dan tidak menjadikan tahun metrik', () => {
  const chart = deteksiKecocokanGrafik(['year', 'month', 'unit_terjual'], [[2023,1,68],[2024,1,100]]);
  assert.equal(chart.categoryCol, 'month');
  assert.deepEqual(chart.valueCols, ['unit_terjual']);
  assert.deepEqual(chart.chartData.map(row => row.month), ['Januari 2023','Januari 2024']);
});
test('grafik tanggal-bulan dan baris object memakai nama kolom, bukan urutan object', () => {
  const chart = deteksiKecocokanGrafik(['month', 'unit_terjual'], [
    { unit_terjual:2, month:'2014-10-01T00:00:00' },
    { unit_terjual:3, month:'2015-10-01T00:00:00' },
  ]);
  assert.deepEqual(chart.chartData, [{ month:'Oktober 2014', unit_terjual:2 }, { month:'Oktober 2015', unit_terjual:3 }]);
});
test('dimensi tahun dan bulan tanpa metrik tidak membuat grafik', () => {
  assert.equal(deteksiKecocokanGrafik(['year','month'], [[2024,1],[2024,2]]).cocok, false);
});

test('grafik memakai nama entitas terdeklarasi meskipun kode muncul lebih dulu', () => {
  const metadata = { nama_model:{kind:'dimension',dimension_role:'entity_name'}, jumlah_unit:{kind:'quantity'} };
  for (const columns of [['kode_model','nama_model','jumlah_unit'], ['jumlah_unit','nama_model','kode_model']]) {
    const rows = [{kode_model:'EVFBL',nama_model:'Vespa Sprint 150 MY24',jumlah_unit:48}];
    const chart = deteksiKecocokanGrafik(columns,rows,metadata);
    assert.equal(chart.categoryCol,'nama_model');
    assert.deepEqual(chart.chartData,[{nama_model:'Vespa Sprint 150 MY24',jumlah_unit:48}]);
    assert.equal(rows[0].kode_model,'EVFBL');
  }
});

test('nama entitas tidak mengganti sumbu waktu atau menebak metadata riwayat lama', () => {
  const metadata = { nama_model:{kind:'dimension',dimension_role:'entity_name'}, jumlah_unit:{kind:'quantity'} };
  const temporal=deteksiKecocokanGrafik(['bulan','nama_model','jumlah_unit'],[[1,'Vespa',48]],metadata,{periods:['2024']});
  assert.equal(temporal.isTimeSeries,true);
  assert.equal(temporal.chartData[0][temporal.categoryCol],'Januari 2024');
  assert.equal(deteksiKecocokanGrafik(['kode_model','jumlah_unit'],[['EVFBL',48]]).categoryCol,'kode_model');
});

test('huruf T pada nama model panjang tidak diperlakukan sebagai timestamp ISO', () => {
  const rows = [['SPRINT S','VESPA SPRINT S IGET 150 ABS',821],['SPRINT','VESPA SPRINT IGET 150 ABS',236]];
  const chart = deteksiKecocokanGrafik(['kode_model','nama_model','jumlah_unit'],rows,{
    nama_model:{kind:'dimension',dimension_role:'entity_name'},jumlah_unit:{kind:'quantity'},
  });
  assert.equal(chart.cocok,true);
  assert.deepEqual(chart.chartData.map(row=>row.nama_model),rows.map(row=>row[1]));
  const dated = deteksiKecocokanGrafik(['tanggal','jumlah_unit'],[['2025-01-02T00:00:00',48]]);
  assert.equal(dated.chartData[0].tanggal,'2025-01-02');
});

test('beberapa entitas per bulan dipivot tanpa memangkas 50 kelompok atau mencampur tahun', () => {
  const rows=[];
  for (const year of [2024,2025]) for (let month=1;month<=12;month++) for (const model of ['A','B','C']) rows.push([year,month,model,month+year]);
  const before=structuredClone(rows);
  const config=deteksiKecocokanGrafik(['tahun','bulan','model','unit'],rows,{model:{kind:'dimension',dimension_role:'entity_name'},unit:{kind:'quantity'}});
  assert.equal(config.cocok,true);
  assert.equal(config.periodSeries,true);
  assert.equal(config.chartData.length,24);
  assert.equal(config.series.length,3);
  assert.equal(config.sourceRowCount,72);
  assert.equal(config.chartData[0][config.categoryCol],'Januari 2024');
  assert.equal(config.chartData[12][config.categoryCol],'Januari 2025');
  for (const [year,month,model,value] of rows) {
    const point=config.chartData.find(p=>p._periodKey===`${year}-${String(month).padStart(2,'0')}`);
    assert.equal(point[config.series.find(s=>s.entityLabel===model).key],value);
  }
  assert.deepEqual(rows,before);
});

test('pivot membedakan baris hilang, NULL dan transaksi nol, tanpa menjumlahkan duplikat', () => {
  const columns=['tahun','bulan','cabang','unit'];
  const meta={cabang:{kind:'dimension'},unit:{kind:'quantity'}};
  const config=deteksiKecocokanGrafik(columns,[[2024,1,'A',0],[2024,1,'B',null],[2024,2,'B',3]],meta);
  assert.equal(config.cocok,true);
  const a=config.series.find(s=>s.entityLabel==='A').key;
  const b=config.series.find(s=>s.entityLabel==='B').key;
  assert.equal(config.chartData[0][a],0);
  assert.equal(config.chartData[0][b],null);
  assert.equal(config.chartData[1][a],undefined);
  assert.equal(config.chartData[0]._cellStatus[a],'value');
  assert.equal(config.chartData[0]._cellStatus[b],'null');
  assert.equal(config.chartData[1]._cellStatus[a],undefined);
  const duplicate=deteksiKecocokanGrafik(columns,[[2024,1,'A',1],[2024,1,'A',2]],meta);
  assert.equal(duplicate.cocok,false);
});

test('tahun tunggal dari metadata boleh melengkapi bulan; periode ambigu tetap ditolak', () => {
  const columns=['bulan','mekanik','jumlah'];const rows=[[2,'A',2],[2,'B',3]];
  const config=deteksiKecocokanGrafik(columns,rows,{}, {periods:['2024']});
  assert.equal(config.cocok,true);
  assert.equal(config.chartData[0][config.categoryCol],'Februari 2024');
  assert.equal(deteksiKecocokanGrafik(columns,rows).cocok,false);
  assert.equal(deteksiKecocokanGrafik(columns,rows,{}, {periods:['2024','2025']}).cocok,false);
});
