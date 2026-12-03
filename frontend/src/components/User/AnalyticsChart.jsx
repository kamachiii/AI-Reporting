import { memo } from 'react';
import { ResponsiveContainer, BarChart, Bar, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts';
import PeriodSeriesChart from './PeriodSeriesChart';
import { aturanLabelSumbuX } from '../../utils/labelSumbu';

function AnalyticsChart({ config, type, columnMetadata, formatAxis, formatValue, formatHeader, colors, tooltip }) {
  if (config.periodSeries) return <PeriodSeriesChart key={JSON.stringify(config.series.map(series=>series.entityKey))} config={config} type={type} formatAxis={formatAxis} formatValue={formatValue}/>;
  const Chart = type === 'line' ? LineChart : BarChart;
  const labelX = aturanLabelSumbuX(config.chartData?.length || 0);
  return <ResponsiveContainer width="100%" height="100%">
    <Chart data={config.chartData} margin={{ top: 10, right: 15, left: 10, bottom: 5 }}>
      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--color-hairline)" />
      <XAxis dataKey={config.categoryCol} tick={{ fontSize: 11, fill: 'var(--color-muted)' }} tickLine={{ stroke: 'var(--color-hairline)' }} {...labelX} />
      <YAxis yAxisId="primary" width={85} tickMargin={6} tick={{ fontSize: 11, fill: 'var(--color-muted)' }} tickLine={{ stroke: 'var(--color-hairline)' }} tickFormatter={value => formatAxis(value, config.hasCurrencyCol && !config.mixedUnits)} />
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
          ? <Line key={col} {...shared} type="monotone" stroke={colors[index % colors.length]} strokeWidth={2.5} dot={{ r: 3.5, strokeWidth: 1.5, fill: 'var(--color-canvas)' }} activeDot={{ r: 6 }} />
          : <Bar key={col} {...shared} fill={colors[index % colors.length]} radius={[3, 3, 0, 0]} maxBarSize={44} />;
      })}
    </Chart>
  </ResponsiveContainer>;
}

export default memo(AnalyticsChart);
