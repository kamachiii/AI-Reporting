// Analisis deret waktu Smart Insights: pengelompokan per periode, kelayakan tren, dan Δ%.

import { periodSortKey, periodLabelForRow } from './periodLabels.js';

// Mengelompokkan baris per periode bila hasil berupa deret waktu. `parsedData` dikembalikan
// (mungkin diganti per periode atau per dimensi) bersama kelayakan tren dan label rentangnya.
export function analisisTren({
  columns, rows, columnMetadata, resultMetadata, metricColIdx, monthIndex,
  monthColumn, yearColumn, parsedData: dataAwal, measureInfo, nonadditive,
}) {
  let parsedData = dataAwal;
  let comparableNonadditive=false;
  const dateIndex=columns.findIndex(column=>['day','week'].includes(columnMetadata[column]?.period_unit)
    || /^(?:tanggal|tgl\w*|date|periode_hari|periode_minggu)$/i.test(column)
       && rows.some(row=>/^\d{4}-\d{2}-\d{2}/.test(String(Array.isArray(row)?row[columns.indexOf(column)]:row?.[column]))));
  const temporalIndex=dateIndex>=0 ? dateIndex : monthIndex>=0 ? monthIndex : columns.findIndex(yearColumn);
  let trendFromLabel=null;
  let trendToLabel=null;
  let trendEligible=resultMetadata.complete!==false;
  if (temporalIndex>=0) {
    const read=(r,index)=>Array.isArray(r)?r[index]:r?.[columns[index]];
    const yearIndex=columns.findIndex(yearColumn);
    const periods=new Map();
    const selectedGroups=new Map();
    const entityIndices=columns.map((column,index)=>({column,index})).filter(({column,index})=>index!==metricColIdx && index!==temporalIndex
      && !monthColumn(column) && !yearColumn(column) && columnMetadata[column]?.kind!=='annotation'
      && !['money','quantity'].includes(columnMetadata[column]?.kind) && rows.some(row=>typeof read(row,index)==='string')).map(({index})=>index);
    for (const row of rows) {
      const raw=read(row,temporalIndex), year=yearIndex>=0?read(row,yearIndex):null;
      const dateMatch=String(raw).match(/^(\d{4})-(\d{2})-(\d{2})/);
      const key=dateIndex===temporalIndex && dateMatch ? Number(dateMatch[1]+dateMatch[2]+dateMatch[3])
        : monthColumn(columns[temporalIndex])?periodSortKey(raw,'month',year):Number(raw);
      if (key===null || !Number.isFinite(key)) { trendEligible=false;break; }
      const value=read(row,metricColIdx);
      if (value===null || value===undefined || value==='' || !Number.isFinite(Number(value))) {trendEligible=false;break;}
      const group=periods.get(key) || {label:yearColumn(columns[temporalIndex])?`Tahun ${raw}`:periodLabelForRow(columns,row,temporalIndex,columnMetadata) ?? String(raw),value:0,count:0};
      group.value+=Number(value);group.count+=1;periods.set(key,group);
      if(entityIndices.length) {
        const identities=selectedGroups.get(key) || new Set();identities.add(JSON.stringify(entityIndices.map(index=>read(row,index))));selectedGroups.set(key,identities);
      }
    }
    if(resultMetadata.coverage==='selected_groups' && resultMetadata.ranking?.cohort==='per_period' && selectedGroups.size>1) {
      const sets=[...selectedGroups.values()].map(set=>JSON.stringify([...set].sort()));
      if(sets.some(set=>set!==sets[0]))trendEligible=false;
    }
    const repeated=[...periods.values()].some(p=>p.count>1);
    comparableNonadditive=nonadditive && !repeated;
    if (repeated && measureInfo.additive!==true) trendEligible=false;
    if (repeated && !trendEligible) {
      const dimensions=columns.map((column,index)=>({column,index})).filter(({column,index})=>index!==metricColIdx
        && columnMetadata[column]?.kind!=='annotation'
        && !['money','quantity'].includes(columnMetadata[column]?.kind)
        && (index===temporalIndex || rows.some(row=>typeof read(row,index)==='string')));
      parsedData=rows.map(row=>({label:dimensions.map(({index})=>periodLabelForRow(columns,row,index,columnMetadata) ?? String(read(row,index)??'Tidak tersedia')).join(' · '),value:read(row,metricColIdx)}))
        .filter(item=>item.value!==null && item.value!==undefined && item.value!=='' && Number.isFinite(Number(item.value))).map(item=>({...item,value:Number(item.value)}));
    }
    if (trendEligible && (!nonadditive || comparableNonadditive)) {
      parsedData=[...periods.entries()].sort(([a],[b])=>a-b).map(([,p])=>p);
      trendFromLabel=parsedData[0]?.label.replace(/^Tahun /,'');trendToLabel=parsedData.at(-1)?.label.replace(/^Tahun /,'');
    }
  }
  return { parsedData, temporalIndex, trendFromLabel, trendToLabel, trendEligible, comparableNonadditive };
}

// Perubahan persen antara periode pertama dan terakhir (atau dua tahun yang diminta).
export function hitungDelta({
  columns, rows, resultMetadata, metricColIdx, yearColumn, parsedData, measureInfo, nonadditive,
  missingCount, temporalIndex, trendEligible, comparableNonadditive, trendFromLabel: dariAwal, trendToLabel: keAwal,
}) {
  let trendFromLabel = dariAwal;
  let trendToLabel = keAwal;
  let deltaPersen = null;
  let arahTren = 'sama'; // 'naik' | 'turun' | 'sama'
  let trenDariNol = false; // SUB-3 (MEDIUM-3): nilai awal 0 -> Δ% tak berhingga

  const isTimeSeriesCategory = temporalIndex>=0;
  let trendPoints=parsedData;
  const requestedYears=[...new Set((Array.isArray(resultMetadata.comparison_periods)?resultMetadata.comparison_periods:[])
    .map(String).filter(year=>/^20\d{2}$/.test(year)))].sort();
  if(requestedYears.length===2) {
    // A month modifier retains an annual comparison. Sum only established
    // additive complete groups, leaving table, peak and chart grain intact.
    trendPoints=[];
    const yearIndex=columns.findIndex(yearColumn);
    const yearTotals=new Map();
    let comparable=measureInfo.additive===true && trendEligible && missingCount===0 && resultMetadata.coverage!=='selected_groups';
    for(const row of rows) {
      const read=index=>Array.isArray(row)?row[index]:row?.[columns[index]];
      const year=yearIndex>=0?String(read(yearIndex)):String(read(temporalIndex)).match(/^(20\d{2})-\d{2}/)?.[1];
      if(!requestedYears.includes(year)) {comparable=false;break;}
      yearTotals.set(year,(yearTotals.get(year)||0)+Number(read(metricColIdx)));
    }
    if(comparable && requestedYears.every(year=>yearTotals.has(year))) {
      trendPoints=requestedYears.map(year=>({label:year,value:yearTotals.get(year)}));
      [trendFromLabel,trendToLabel]=requestedYears;
    } else {trendFromLabel=null;trendToLabel=null;}
  }

  if (isTimeSeriesCategory && trendPoints.length >= 2 && missingCount === 0 && trendEligible && (!nonadditive || comparableNonadditive)) {
    const valAwal = trendPoints[0].value;
    const valAkhir = trendPoints[trendPoints.length - 1].value;

    if (valAwal !== 0) {
      const delta = ((valAkhir - valAwal) / Math.abs(valAwal)) * 100;
      deltaPersen = delta.toFixed(1).replace(/\.0$/, '');
      if (delta > 0) arahTren = 'naik';
      else if (delta < 0) arahTren = 'turun';
    } else if (valAkhir !== 0) {
      // SUB-3 (MEDIUM-3): Δ% dari 0 tidak berhingga. Jangan biarkan kartu
      // jatuh ke label "Rata-Rata" yang tidak relevan; tandai dinamika dari
      // nol ("Baru") supaya arah tren tetap terbaca jujur.
      trenDariNol = true;
      arahTren = valAkhir > 0 ? 'naik' : 'turun';
    }
  }

  return { deltaPersen, arahTren, trenDariNol, trendFromLabel, trendToLabel };
}
