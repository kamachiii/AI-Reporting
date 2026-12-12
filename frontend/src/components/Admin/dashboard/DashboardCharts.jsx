import { memo,useState } from 'react';
import { ResponsiveContainer, BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip } from 'recharts';
import { dashboardStates,dashboardNumber,dashboardBucketLabel } from '../../../utils/adminDashboard';
import PemilihData from '../common/PemilihData';
import { formatManualCosts } from '../../../utils/aiUsage';
import KomposisiToken from './KomposisiToken';

const tooltipStyle={border:'1px solid var(--color-hairline)',borderRadius:8,fontSize:12,backgroundColor:'var(--color-surface)'};
const Empty=()=> <div className="flex h-56 items-center justify-center text-center text-xs leading-relaxed text-muted">Belum ada catatan dalam cakupan ini.</div>;
const kartu='min-w-0 rounded-xl border border-hairline bg-surface px-6 py-5';
const Judul=({children,keterangan})=><><h3 className="text-sm font-medium text-body">{children}</h3><p className="mt-1 text-xs leading-relaxed text-muted">{keterangan}</p></>;
const Legenda=({isi})=><ul className="mt-4 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted">{isi.map(([label,warna])=><li key={label} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{backgroundColor:warna}} aria-hidden="true" />{label}</li>)}</ul>;

// Warna token sengaja netral: merah/coral dipakai khusus untuk kegagalan di seluruh dashboard.
const WARNA_TOKEN='var(--color-muted)',WARNA_PERKIRAAN='var(--color-chart-stone)';

function DashboardCharts({ data, cakupan }) {
  const [currency,setCurrency]=useState('');
  if(data.activity.total===0 && data.usage.summary.calls===0) return <section className="rounded-xl border border-dashed border-hairline bg-surface px-6 py-6"><h3 className="text-sm font-medium text-body">Belum ada aktivitas dalam cakupan ini</h3><p className="mt-2 text-xs leading-relaxed text-muted">Tidak ada audit atau panggilan AI tercatat untuk periode dan cabang yang dipilih. Pilih rentang atau cabang lain untuk melihat grafik.</p></section>;
  const scope=data.scope;
  const timeline=data.timeline.map(row=>({...row,label:dashboardBucketLabel(row.date,scope.grain,scope.year_stride)}));
  const currencies=[...new Set(data.cost_timeline.filter(row=>row.currency && row.estimated_cost!=null).map(row=>row.currency))];
  const selected=currencies.includes(currency) ? currency : currencies[0];
  const prices=data.cost_timeline.filter(row=>row.currency===selected).map(row=>({...row,label:dashboardBucketLabel(row.date,scope.grain,scope.year_stride),value:row.estimated_cost==null ? null : Number(row.estimated_cost)}));
  const timeLabel={hour:'jam',day:'tanggal',month:'bulan',year:scope.year_stride>1 ? `${scope.year_stride} tahun` : 'tahun'}[scope.grain];
  const chartFrame='h-56 w-full min-w-0';
  const sumbu={fontSize:11,tickLine:false,axisLine:false,stroke:'var(--color-muted)'};
  return <div className="space-y-4">
    <section className={kartu}>
      <Judul keterangan={`Jumlah aktivitas per ${timeLabel}, menurut status.`}>Aktivitas aplikasi</Judul>
      <Legenda isi={dashboardStates.map(([,name,color])=>[name,color])} />
      {timeline.some(row=>row.total>0) ? <div className={`${chartFrame} mt-3`} role="img" aria-label="Grafik jumlah aktivitas berdasarkan waktu dan status"><ResponsiveContainer width="100%" height="100%"><BarChart data={timeline} margin={{top:12,right:8,left:-15,bottom:0}}><CartesianGrid vertical={false} stroke="var(--color-chart-grid)" /><XAxis dataKey="label" {...sumbu} minTickGap={24} /><YAxis {...sumbu} allowDecimals={false} /><Tooltip contentStyle={tooltipStyle} cursor={{fill:'var(--color-surface-soft)'}} formatter={(value,name)=>[dashboardNumber(value),dashboardStates.find(row=>row[0]===name)?.[1] || name]} />{dashboardStates.map(([key,,color])=><Bar key={key} dataKey={key} stackId="activity" fill={color} maxBarSize={42} isAnimationActive={false} />)}</BarChart></ResponsiveContainer></div> : <Empty />}
    </section>
    <div className={cakupan ? '' : 'grid items-start gap-4 lg:grid-cols-2'}>
      <section className={kartu}>
        <Judul keterangan={`Token yang dilaporkan provider per ${timeLabel}, termasuk cache. Perkiraan dipakai bila provider tidak melaporkan.`}>Pemakaian token</Judul>
        <Legenda isi={[['Token provider',WARNA_TOKEN],['Perkiraan',WARNA_PERKIRAAN]]} />
        {timeline.some(row=>row.reported_tokens || row.estimated_tokens) ? <div className={`${chartFrame} mt-3`} role="img" aria-label="Grafik token provider dan perkiraan"><ResponsiveContainer width="100%" height="100%"><BarChart data={timeline} margin={{top:12,right:8,left:-12,bottom:0}}><CartesianGrid vertical={false} stroke="var(--color-chart-grid)" /><XAxis dataKey="label" {...sumbu} minTickGap={24} /><YAxis {...sumbu} tickFormatter={value=>new Intl.NumberFormat('id-ID',{notation:'compact'}).format(value)} /><Tooltip contentStyle={tooltipStyle} cursor={{fill:'var(--color-surface-soft)'}} formatter={(value,name)=>[dashboardNumber(value),name==='reported_tokens' ? 'Token provider' : 'Perkiraan']} /><Bar dataKey="reported_tokens" stackId="tokens" fill={WARNA_TOKEN} maxBarSize={42} isAnimationActive={false} /><Bar dataKey="estimated_tokens" stackId="tokens" fill={WARNA_PERKIRAAN} fillOpacity={0.45} maxBarSize={42} isAnimationActive={false} /></BarChart></ResponsiveContainer></div> : <Empty />}
        <KomposisiToken summary={data.usage.summary} costs={data.usage.summary.costs || []} cakupan={cakupan} />
      </section>
      {/* Biaya per provider adalah angka platform. Admin perusahaan/cabang
          melihat pemakaian dan kuota wilayahnya, bukan tarif lintas provider. */}
      {!cakupan && <section className={kartu}>
        <div className="flex flex-wrap items-start justify-between gap-2"><div><Judul keterangan={`Estimasi ${selected || 'biaya'} per ${timeLabel} dari tarif saat panggilan. Mata uang tidak dicampur.`}>Estimasi biaya</Judul></div>{currencies.length>1 && <PemilihData label="Mata uang grafik biaya" judul="Pilih mata uang grafik biaya" nilai={selected} cadangan={selected || "Mata uang"} pilihan={currencies.map(value=>({value,label:value}))} onPilih={nilai=>setCurrency(nilai)} cariPlaceholder="Cari mata uang" kelasTombol="px-2 py-1.5 text-xs" />}</div>
        {prices.some(row=>row.value!=null) ? <div className={`${chartFrame} mt-7`} role="img" aria-label={`Grafik estimasi biaya ${selected}`}><ResponsiveContainer width="100%" height="100%"><LineChart data={prices} margin={{top:12,right:12,left:-12,bottom:0}}><CartesianGrid vertical={false} stroke="var(--color-chart-grid)" /><XAxis dataKey="label" {...sumbu} minTickGap={24} /><YAxis {...sumbu} tickFormatter={value=>new Intl.NumberFormat('id-ID',{maximumSignificantDigits:3}).format(value)} /><Tooltip contentStyle={tooltipStyle} formatter={(value,_name,item)=>[`${formatManualCosts([{currency:selected,estimated_cost:item.payload.estimated_cost}])}${item.payload.unpriced_calls ? ' (sebagian)' : ''}`,'Estimasi biaya']} /><Line dataKey="value" stroke="var(--color-chart-sage)" strokeWidth={2} dot={{r:3,fill:'var(--color-chart-sage)'}} connectNulls={false} isAnimationActive={false} /></LineChart></ResponsiveContainer></div> : <Empty />}
      </section>}
    </div>
  </div>;
}

export default memo(DashboardCharts);
