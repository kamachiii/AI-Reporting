import { Layers, BarChart2, LineChart as LineChartIcon, Table as TableIcon } from 'lucide-react';

// Bilah alat pemilih tampilan hasil: Kombinasi / Grafik / Tabel, dan (di mode grafik atau kombinasi) tipe grafik
// batang/garis. Induk hanya merendernya bila ada baris dan grafik cocok.
// Props: grafikConfig {cocok, shouldDefaultChart}; activeTab ('hybrid' | 'chart' | 'table'); userTabPreference (null bila
// pengguna belum memilih; titik penanda bawaan hanya tampil saat null); effectiveChartType ('bar' | 'line');
// onTampilan(nilai) mengubah tampilan; onTipeGrafik(nilai) mengubah tipe grafik.
export default function BilahTampilan({ grafikConfig, activeTab, userTabPreference, effectiveChartType, onTampilan, onTipeGrafik }) {
  return (
    <div className="flex items-center justify-between pt-1 flex-wrap gap-2">
      <div className="flex items-center gap-2 flex-wrap">
        {grafikConfig.cocok && (
          <div className="flex items-center gap-1 bg-surface-card p-0.5 rounded-md border border-hairline">
            <button
              type="button"
              onClick={() => onTampilan('hybrid')}
              title="Tampilkan grafik visual dan tabel data secara bertingkat"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                activeTab === 'hybrid' ? 'bg-canvas shadow-kartu text-primary font-medium border border-hairline' : 'text-muted hover:text-ink'
              }`}
            >
              <Layers size={12} />
              <span>Kombinasi</span>
              {grafikConfig.shouldDefaultChart && userTabPreference === null && (
                <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
              )}
            </button>
            <button
              type="button"
              onClick={() => onTampilan('chart')}
              title="Hanya tampilkan grafik visual"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                activeTab === 'chart' ? 'bg-canvas shadow-kartu text-primary font-medium border border-hairline' : 'text-muted hover:text-ink'
              }`}
            >
              <BarChart2 size={12} />
              <span>Grafik</span>
            </button>
            <button
              type="button"
              onClick={() => onTampilan('table')}
              title="Hanya tampilkan tabel data"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                activeTab === 'table' ? 'bg-canvas shadow-kartu text-ink font-medium border border-hairline' : 'text-muted hover:text-ink'
              }`}
            >
              <TableIcon size={12} />
              <span>Tabel</span>
            </button>
          </div>
        )}

        {/* Sub-toggle tipe chart jika di tab chart atau hybrid */}
        {grafikConfig.cocok && (activeTab === 'chart' || activeTab === 'hybrid') && (
          <div className="flex items-center gap-0.5 bg-surface-card p-0.5 rounded-md border border-hairline">
            <button
              type="button"
              title="Grafik Batang (Bar)"
              onClick={() => onTipeGrafik('bar')}
              className={`p-1 rounded-md text-xs transition-colors cursor-pointer ${
                effectiveChartType === 'bar' ? 'bg-canvas shadow-kartu text-primary font-medium' : 'text-muted hover:text-ink'
              }`}
            >
              <BarChart2 size={13} />
            </button>
            <button
              type="button"
              title="Grafik Garis Tren (Line)"
              onClick={() => onTipeGrafik('line')}
              className={`p-1 rounded-md text-xs transition-colors cursor-pointer ${
                effectiveChartType === 'line' ? 'bg-canvas shadow-kartu text-primary font-medium' : 'text-muted hover:text-ink'
              }`}
            >
              <LineChartIcon size={13} />
            </button>
          </div>
        )}

      </div>
    </div>
  );
}
