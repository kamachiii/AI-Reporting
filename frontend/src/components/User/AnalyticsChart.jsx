import { memo } from 'react';
import { ResponsiveContainer, BarChart, Bar, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts';
import PeriodSeriesChart from './PeriodSeriesChart';
import { aturanLabelSumbuX } from '../../utils/labelSumbu';

// Loaded only after a visible chart is requested. Formatting and the verified
// chart configuration stay with the answer; this component changes no values.
function AnalyticsChart({ config, type, columnMetadata, formatAxis, formatValue, formatHeader, colors, tooltip }) {
  if (config.periodSeries) return <PeriodSeriesChart key={JSON.stringify(config.series.map(series=>series.entityKey))} config={config} type={type} formatAxis={formatAxis} formatValue={formatValue}/>;
  const Chart = type === 'line' ? LineChart : BarChart;
  const labelX = aturanLabelSumbuX(config.chartData?.length || 0);
  return <ResponsiveContainer width="100%" height="100%">
    <Chart data={config.chartData} margin={{ top: 10, right: 15, left: 10, bottom: 5 }}>
      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e6dfd8" />
      <XAxis dataKey={config.categoryCol} tick={{ fontSize: 11, fill: '#636159' }} tickLine={{ stroke: '#e6dfd8' }} {...labelX} />
      <YAxis yAxisId="primary" width={85} tickMargin={6} tick={{ fontSize: 11, fill: '#636159' }} tickLine={{ stroke: '#e6dfd8' }} tickFormatter={value => formatAxis(value, config.hasCurrencyCol && !config.mixedUnits)} />
      {config.mixedUnits && <YAxis yAxisId="money" orientation="right" width={85} tickFormatter={value => formatAxis(value, true)} />}
      <Tooltip content={tooltip} />
      <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '10px' }} />
      {config.valueCols.map((col, index) => {
        const shared = {
          dataKey: col,
          name: config.series?.find(series => series.key === col)?.label || columnMetadata?.[col]?.label || formatHeader(col),
          isAnimationActive: false,
          yAxisId: config.mixedUnits && config.moneyCols.includes(col) ? 'money' : 'primary',
        };
        return type === 'line'
          ? <Line key={col} {...shared} type="monotone" stroke={colors[index % colors.length]} strokeWidth={2.5} dot={{ r: 3.5, strokeWidth: 1.5, fill: '#faf9f5' }} activeDot={{ r: 6 }} />
          : <Bar key={col} {...shared} fill={colors[index % colors.length]} radius={[3, 3, 0, 0]} maxBarSize={44} />;
      })}
    </Chart>
  </ResponsiveContainer>;
}

export default memo(AnalyticsChart);
