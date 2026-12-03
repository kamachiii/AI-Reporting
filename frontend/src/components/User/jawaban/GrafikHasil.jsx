// Grafik hasil jawaban. Recharts tetap di balik batas lazy (AnalyticsChart) agar tidak masuk chunk awal.
import { Component, memo, lazy, Suspense, useState, useRef, useEffect } from 'react';
import { TrendingUp } from 'lucide-react';
import { formatSel, formatCompactAxis, formatHeaderKolom } from './formatJawaban';
const AnalyticsChart = lazy(() => import('../AnalyticsChart'));

const BAR_COLORS = ['var(--color-bar-1)', 'var(--color-bar-2)', 'var(--color-bar-3)', 'var(--color-bar-4)', 'var(--color-bar-5)', 'var(--color-bar-6)'];

/** Silent Error Boundary: Cegah error runtime chart agar tidak merusak UI user. */
class SilentChartErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error, info) {
    console.warn('AutoChart visualizer silent fallback to table:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

function CustomChartTooltip({ active, payload, label, columnMetadata = {} }) {
  if (active && payload && payload.length) {
    return (
      <div className="bg-canvas border border-hairline rounded-md p-2.5 shadow-mengambang text-xs space-y-1 z-50">
        <p className="font-semibold text-ink border-b border-hairline pb-1 mb-1.5">{label}</p>
        {payload.map((entry, index) => (
          <div key={index} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-muted">
              <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: entry.color }} />
              <span>{entry.name}:</span>
            </span>
            <span className="font-semibold text-ink font-mono">
              {formatSel(entry.value, entry.name, columnMetadata[entry.dataKey]?.kind)}
            </span>
          </div>
        ))}
      </div>
    );
  }
  return null;
}

/**
 * Executive KPI Metric Banner (Zero-Token).
 * Menyajikan kartu ringkasan eksekutif 3-kolom: Total Akumulasi, Dinamika Tren / Rata-Rata, dan Rekor Puncak.
 */
const ChartViewport = memo(function ChartViewport({ children }) {
  const node=useRef(null);
  const [visible,setVisible]=useState(false);
  useEffect(()=>{
    const observer=new IntersectionObserver(entries=>{
      if(entries[0].isIntersecting) {setVisible(true);observer.disconnect();}
    },{rootMargin:'150px'});
    if(node.current) observer.observe(node.current);
    return ()=>observer.disconnect();
  },[]);
  return <div ref={node} className="h-full w-full">{visible?children:<div className="h-full flex items-center justify-center text-xs text-muted">Grafik tersedia saat bagian ini dibuka.</div>}</div>;
}, (previous, next) => previous.contentKey === next.contentKey);

export default function GrafikHasil({ grafikConfig, activeTab, chartContentKey, effectiveChartType, columnMetadata }) {
  return (
              <div
                aria-hidden={activeTab === 'table'}
                inert={activeTab === 'table'}
                className={activeTab === 'table' ? 'absolute top-0 left-0 w-full invisible pointer-events-none' : ''}
              >
              <SilentChartErrorBoundary
                fallback={(
                  <p className="text-xs text-muted text-center py-4">
                    Grafik tidak dapat ditampilkan. Beralih ke tabel data.
                  </p>
                )}
              >
                <div className="border border-hairline rounded-lg p-3.5 bg-surface-card/30 shadow-kartu space-y-2">
                  <div className="flex items-center justify-between text-xs pb-1 border-b border-hairline">
                    <span className="font-medium text-ink flex items-center gap-1.5 font-sans">
                      <TrendingUp size={13} className="text-primary" />
                      {grafikConfig.title}
                    </span>
                    <span className="text-[10px] text-muted font-mono bg-canvas px-1.5 py-0.5 rounded-md border border-hairline">
                      {grafikConfig.chartData.length} data point
                    </span>
                  </div>
                  <div className={`${grafikConfig.periodSeries?'min-h-80':'h-64'} min-w-0 w-full pt-1`}>
                    <ChartViewport contentKey={chartContentKey}>
                      <Suspense fallback={<div role="status" className="flex h-full items-center justify-center text-xs text-muted">Memuat grafik…</div>}>
                        <AnalyticsChart config={grafikConfig} type={effectiveChartType}
                          columnMetadata={columnMetadata}
                          formatAxis={formatCompactAxis} formatValue={formatSel} formatHeader={formatHeaderKolom} colors={BAR_COLORS}
                          tooltip={<CustomChartTooltip columnMetadata={columnMetadata} />} />
                      </Suspense>
                    </ChartViewport>
                  </div>
                </div>
              </SilentChartErrorBoundary>
              </div>
            
  );
}
