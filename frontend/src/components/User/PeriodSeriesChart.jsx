import { useMemo, useState } from 'react';
import { Search, SlidersHorizontal } from 'lucide-react';
import { ResponsiveContainer, BarChart, Bar, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import { DEFAULT_VISIBLE_ENTITIES, MAX_VISIBLE_ENTITIES, selectPeriodSeries } from '../../utils/periodSeries';

const SERIES_COLORS = ['var(--color-series-1)','var(--color-series-2)','var(--color-series-3)','var(--color-series-4)','var(--color-series-5)','var(--color-series-6)','var(--color-series-7)','var(--color-series-8)','var(--color-series-9)','var(--color-series-10)','var(--color-series-11)','var(--color-series-12)','var(--color-series-13)','var(--color-series-14)','var(--color-series-15)','var(--color-series-16)','var(--color-series-17)','var(--color-series-18)','var(--color-series-19)','var(--color-series-20)'];

function PeriodTooltip({ active, label, config, formatValue }) {
  if (!active) return null;
  const point=config.chartData.find(row=>row[config.categoryCol]===label);
  if (!point) return null;
  return <div className="max-w-[min(20rem,calc(100vw-2rem))] max-h-72 overflow-y-auto rounded-md border border-hairline bg-canvas p-3 text-xs shadow-sm">
    <p className="mb-2 font-medium text-ink">{label}</p>
    <dl className="space-y-1.5">{config.series.map(series=>{
      const status=point._cellStatus[series.key];
      return <div key={series.key} className="flex items-start justify-between gap-3">
        <dt className="min-w-0 break-words text-body">{series.label}</dt>
        <dd className="shrink-0 font-mono tabular-nums text-ink">{status==='value' ? formatValue(point[series.key],series.metric,series.kind) : status==='null' ? 'NULL' : 'Tidak ada baris'}</dd>
      </div>;
    })}</dl>
  </div>;
}

export default function PeriodSeriesChart({ config, type, formatAxis, formatValue }) {
  const entities=useMemo(()=>[...new Map(config.series.map(series=>[series.entityKey,{key:series.entityKey,label:series.entityLabel}])).values()],[config.series]);
  const [selected,setSelected]=useState(()=>entities.slice(0,DEFAULT_VISIBLE_ENTITIES).map(entity=>entity.key));
  const [search,setSearch]=useState('');
  const [choosing,setChoosing]=useState(false);
  const shown=useMemo(()=>selectPeriodSeries(config,selected),[config,selected]);
  const visibleChoices=entities.filter(entity=>entity.label.toLocaleLowerCase('id-ID').includes(search.trim().toLocaleLowerCase('id-ID')));
  const Chart=type==='line'?LineChart:BarChart;
  const toggle=(key)=>setSelected(current=>current.includes(key)?current.filter(item=>item!==key):current.length<MAX_VISIBLE_ENTITIES?[...current,key]:current);
  return <div className="min-w-0 space-y-3" data-testid="period-series-chart">
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
      <p className="text-body" aria-live="polite"><span className="font-medium tabular-nums text-ink">{selected.length} dari {entities.length} kelompok</span> · {config.chartData.length} bulan · {config.sourceRowCount} baris hasil</p>
      <button type="button" aria-expanded={choosing} onClick={()=>setChoosing(open=>!open)} className="inline-flex min-h-10 items-center gap-1.5 rounded-md border border-hairline bg-canvas px-3 text-ink hover:bg-surface-soft"><SlidersHorizontal size={13} aria-hidden="true"/>Pilih seri</button>
    </div>
    {choosing && <section aria-label="Pilihan seri grafik" className="rounded-md border border-hairline bg-canvas p-3 space-y-3">
      <label className="flex items-center gap-2 rounded-md border border-hairline bg-surface px-2.5"><Search size={14} aria-hidden="true"/><input type="search" aria-label="Cari model atau kelompok" placeholder="Cari model atau kelompok…" value={search} onChange={event=>setSearch(event.target.value)} className="min-h-10 min-w-0 flex-1 bg-transparent text-base sm:text-xs"/></label>
      <div className="flex flex-wrap items-center gap-3 text-xs"><button type="button" onClick={()=>setSelected(entities.slice(0,MAX_VISIBLE_ENTITIES).map(entity=>entity.key))} className="min-h-9 text-primary underline underline-offset-2">{entities.length<=MAX_VISIBLE_ENTITIES?'Pilih semua':`Pilih ${MAX_VISIBLE_ENTITIES} pertama`}</button><button type="button" onClick={()=>setSelected([])} className="min-h-9 text-muted underline underline-offset-2">Kosongkan pilihan</button><span className="text-muted">Maksimal {MAX_VISIBLE_ENTITIES} kelompok sekaligus.</span></div>
      <div className="max-h-56 overflow-y-auto overscroll-contain grid gap-1 sm:grid-cols-2">
        {visibleChoices.map(entity=><label key={entity.key} className="flex min-h-11 cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-xs hover:bg-surface-soft"><input type="checkbox" checked={selected.includes(entity.key)} disabled={!selected.includes(entity.key)&&selected.length>=MAX_VISIBLE_ENTITIES} onChange={()=>toggle(entity.key)} className="h-4 w-4 shrink-0 accent-primary"/><span className="min-w-0 break-words">{entity.label}</span></label>)}
        {!visibleChoices.length&&<p className="py-3 text-xs text-muted">Tidak ada kelompok yang cocok.</p>}
      </div>
    </section>}
    <p className="text-[11px] leading-relaxed text-muted">Pilihan hanya mengubah grafik. Seluruh {config.sourceRowCount} baris tetap tersedia di tabel dan Excel. {config.ranking?.cohort==='per_period'&&config.ranking?.period_unit==='year'?'Kelompok ranking ditentukan terpisah per tahun. ':''}{config.missingNote}</p>
    {selected.length ? <>
      <div className="h-72 min-w-0 sm:h-80" data-testid="period-chart-plot">
        <ResponsiveContainer width="100%" height="100%"><Chart data={shown.chartData} margin={{top:10,right:8,left:0,bottom:5}}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--color-hairline)"/>
          <XAxis dataKey={shown.categoryCol} interval="preserveStartEnd" minTickGap={20} tick={{fontSize:10,fill:'var(--color-muted)'}} tickLine={false} tickFormatter={value=>String(value).replace(/^(\S+) (\d{4})$/,(_,month,year)=>`${month.slice(0,3)} ${year}`)}/>
          <YAxis yAxisId="primary" width={48} tick={{fontSize:10,fill:'var(--color-muted)'}} tickFormatter={value=>formatAxis(value,shown.hasCurrencyCol&&!shown.mixedUnits)}/>
          {shown.mixedUnits&&<YAxis yAxisId="money" orientation="right" width={62} tickFormatter={value=>formatAxis(value,true)}/>}
          <Tooltip filterNull={false} content={<PeriodTooltip config={shown} formatValue={formatValue}/>}/>
          {shown.series.map(series=>{
            const color=SERIES_COLORS[config.series.findIndex(item=>item.key===series.key)%SERIES_COLORS.length];
            const common={dataKey:series.key,name:series.label,isAnimationActive:false,yAxisId:shown.mixedUnits&&series.kind==='money'?'money':'primary'};
            return type==='line'?<Line key={series.key} {...common} type="linear" stroke={color} strokeWidth={2} dot={{r:2}} connectNulls={false}/>:<Bar key={series.key} {...common} fill={color} maxBarSize={18} radius={[2,2,0,0]}/>;
          })}
        </Chart></ResponsiveContainer>
      </div>
      <ul aria-label="Seri yang ditampilkan" className="grid gap-x-4 gap-y-2 text-[11px] sm:grid-cols-2">{shown.series.map(series=><li key={series.key} className="flex min-w-0 items-start gap-2"><span className="mt-1 h-2 w-2 shrink-0 rounded-full" style={{backgroundColor:SERIES_COLORS[config.series.findIndex(item=>item.key===series.key)%SERIES_COLORS.length]}}/><span className="break-words text-body">{series.label}</span></li>)}</ul>
    </>:<p className="py-10 text-center text-sm text-muted">Pilih setidaknya satu kelompok untuk menampilkan grafik.</p>}
  </div>;
}
