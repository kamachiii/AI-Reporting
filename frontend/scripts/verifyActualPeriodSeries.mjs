import fs from 'node:fs';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import { deteksiKecocokanGrafik } from '../src/utils/chartData.js';
import { selectPeriodSeries } from '../src/utils/periodSeries.js';

const file=new URL('../../output/chart-191-actual.json',import.meta.url);
const actual=JSON.parse(fs.readFileSync(file,'utf8'));
const answer=actual.answer;
const original=JSON.stringify(answer.rows);
const result=deteksiKecocokanGrafik(answer.columns,answer.rows,answer.column_metadata,{periods:answer.request_context.periods,ranking:answer.request_context.ranking});
assert.equal(answer.query_id,13207);
assert.equal(result.cocok,true);
assert.equal(result.sourceRowCount,191);
assert.equal(result.chartData.length,24);
assert.equal(result.series.length,11);
assert.equal(result.chartData[0]._periodLabel,'Januari 2024');
assert.equal(result.chartData.at(-1)._periodLabel,'Desember 2025');
let matched=0;
for (const [year,month,rank,model,unit] of answer.rows) {
  const series=result.series.find(s=>s.entityLabel===model.trim());
  assert.ok(series,model);
  assert.equal(series.metric,'unit');
  const point=result.chartData.find(p=>p._periodKey===`${year}-${String(month).padStart(2,'0')}`);
  assert.equal(point[series.key],unit);
  assert.equal(point._cellStatus[series.key],'value');
  assert.ok(rank>=1&&rank<=10);
  matched++;
}
const missing=result.chartData.reduce((count,p)=>count+result.series.filter(s=>!Object.hasOwn(p._cellStatus,s.key)).length,0);
assert.equal(missing,73);
assert.equal(JSON.stringify(answer.rows),original);
const firstEight=[...new Set(result.series.map(s=>s.entityKey))].slice(0,8);
assert.equal(selectPeriodSeries(result,firstEight).sourceRowCount,191);
const proof={audit_id:13207,conversation_id:actual.conversation_id,source_rows:191,matched_cells:matched,periods:24,series:11,
  first_period:result.chartData[0]._periodLabel,last_period:result.chartData.at(-1)._periodLabel,
  missing_cells:missing,source_zero_values:answer.rows.filter(r=>r[4]===0).length,
  ranking:result.ranking,rows_sha256:crypto.createHash('sha256').update(original).digest('hex'),
  series_labels:result.series.map(s=>s.label),source_rows_unchanged:true};
fs.writeFileSync(new URL('../../output/chart-191-pivot-verification.json',import.meta.url),JSON.stringify(proof,null,2));
console.log(JSON.stringify(proof));
