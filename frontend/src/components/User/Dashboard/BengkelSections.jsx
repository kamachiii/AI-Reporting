import {
  ResponsiveContainer, BarChart, Bar, ComposedChart, Line, XAxis, YAxis,
  Tooltip, CartesianGrid, Cell,
} from 'recharts';
import { ClipboardList, Receipt, Package } from 'lucide-react';
import KpiCard from './KpiCard';
import MetricCard, { KartuKosong } from './MetricCard';
import AgingBar from './AgingBar';
import ChartTooltip from './ChartTooltip';
import {
  WARNA_GRAFIK, keAngka, formatAngka, formatSingkat, formatBulan,
} from './formatka';

const metrik = (data, nama) => data?.metrik?.[nama] || null;
const baris0 = (data, nama) => metrik(data, nama)?.rows?.[0] || null;

function denganBulan(rows) {
  return (rows || []).map((r) => ({ ...r, label: formatBulan(r.bulan) }));
}

function RangkaMemuat() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      {[0, 1, 2].map((i) => (
        <div key={i} className="bg-surface-card border border-hairline rounded-lg p-4 animate-pulse">
          <div className="h-3 w-24 bg-surface-soft rounded mb-2" />
          <div className="h-7 w-32 bg-surface-soft rounded" />
        </div>
      ))}
    </div>
  );
}

export default function BengkelSections({ data, memuat, ulangi }) {
  if (memuat && !data) return <RangkaMemuat />;

  const wo = baris0(data, 'wo');
  const faktur = baris0(data, 'faktur');
  const labaProxy = keAngka(faktur?.revenue) - keAngka(faktur?.discount);
  const woSa = metrik(data, 'wo_per_sa')?.rows || [];
  const stock = metrik(data, 'stock_menipis')?.rows || [];
  const ar = baris0(data, 'ar_aging');
  const ap = baris0(data, 'ap_aging');

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <KpiCard
          label="Unit Entry WO"
          nilai={formatAngka(wo?.unit_entry)}
          sub={`Batal ${formatAngka(wo?.batal)}`}
          icon={ClipboardList}
        />
        <KpiCard
          label="Faktur Servis"
          nilai={formatAngka(faktur?.faktur)}
          sub={`Revenue ${formatSingkat(faktur?.revenue)}`}
          icon={Receipt}
        />
        <KpiCard
          label="Laba Kotor (Proxy)"
          nilai={formatSingkat(labaProxy)}
          sub="Revenue − diskon"
          icon={Package}
          aksen="text-accent-teal bg-accent-teal/10 border-accent-teal/20"
        />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <MetricCard
          judul="Tren Unit Entry Bulanan"
          sub="WO servis per bulan pada periode"
          metrik={metrik(data, 'wo_bulanan')}
          onUlangi={ulangi}
        >
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={denganBulan(metrik(data, 'wo_bulanan')?.rows)} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e6dfd8" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={{ stroke: '#e6dfd8' }} />
                <YAxis tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={false} width={44} allowDecimals={false} />
                <Tooltip content={<ChartTooltip />} cursor={{ fill: '#f5f0e8' }} />
                <Bar dataKey="unit_entry" name="Unit Entry" fill={WARNA_GRAFIK.teal} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </MetricCard>

        <MetricCard
          judul="Tren Revenue Servis Bulanan"
          sub="Revenue (garis), jasa & parts (batang)"
          metrik={metrik(data, 'faktur_bulanan')}
          onUlangi={ulangi}
        >
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={denganBulan(metrik(data, 'faktur_bulanan')?.rows)} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e6dfd8" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={{ stroke: '#e6dfd8' }} />
                <YAxis tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={false} width={64} tickFormatter={(v) => formatSingkat(v)} />
                <Tooltip content={<ChartTooltip formatUang={['revenue', 'jasa', 'parts']} />} cursor={{ fill: '#f5f0e8' }} />
                <Bar dataKey="jasa" name="Jasa" stackId="a" fill={WARNA_GRAFIK.teal} />
                <Bar dataKey="parts" name="Parts" stackId="a" fill={WARNA_GRAFIK.amber} radius={[4, 4, 0, 0]} />
                <Line type="monotone" dataKey="revenue" name="Revenue" stroke={WARNA_GRAFIK.utama} strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </MetricCard>

        <MetricCard
          judul="WO per Service Advisor"
          sub="10 SA dengan unit entry terbanyak"
          metrik={metrik(data, 'wo_per_sa')}
          onUlangi={ulangi}
        >
          <div style={{ height: 260 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={woSa} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e6dfd8" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={false} allowDecimals={false} />
                <YAxis type="category" dataKey="sa" tick={{ fontSize: 11, fill: '#3d3d3a' }} tickLine={false} axisLine={false} width={110} />
                <Tooltip content={<ChartTooltip />} cursor={{ fill: '#f5f0e8' }} />
                <Bar dataKey="unit_entry" name="Unit Entry" radius={[0, 4, 4, 0]}>
                  {woSa.map((r, i) => (
                    <Cell key={r.sa} fill={i < 3 ? WARNA_GRAFIK.utama : WARNA_GRAFIK.teal} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </MetricCard>

        <MetricCard
          judul="Stok Menipis"
          sub="10 part dengan sisa terendah"
          metrik={metrik(data, 'stock_menipis')}
          onUlangi={ulangi}
        >
          {stock.length === 0 ? (
            <KartuKosong pesan="Tidak ada data pada periode ini." />
          ) : (
            <div className="relative overflow-x-auto">
              <table className="w-full text-sm font-sans">
                <thead>
                  <tr className="text-left text-[11px] uppercase tracking-wide text-muted border-b border-hairline">
                    <th className="py-2 pr-3 font-medium">Kode Part</th>
                    <th className="py-2 font-medium text-right">Sisa</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline/60">
                  {stock.map((r) => {
                    const sisa = keAngka(r.sisa);
                    return (
                      <tr key={r.kode_parts}>
                        <td className="py-2 pr-3 font-mono text-xs text-ink">{r.kode_parts}</td>
                        <td className={`py-2 text-right tabular-nums font-semibold ${sisa <= 0 ? 'text-error' : sisa <= 2 ? 'text-warning' : 'text-ink'}`}>
                          {formatAngka(sisa)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </MetricCard>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <MetricCard
          judul="Umur Piutang Bengkel"
          sub="Saldo per bucket keterlambatan"
          metrik={metrik(data, 'ar_aging')}
          onUlangi={ulangi}
        >
          {ar ? <AgingBar baris={ar} /> : <KartuKosong pesan="Tidak ada data pada periode ini." />}
        </MetricCard>

        <MetricCard
          judul="Umur Hutang"
          sub="Saldo per bucket keterlambatan"
          metrik={metrik(data, 'ap_aging')}
          onUlangi={ulangi}
        >
          {ap ? <AgingBar baris={ap} /> : <KartuKosong pesan="Tidak ada data pada periode ini." />}
        </MetricCard>
      </div>

      <p className="text-[11px] text-muted-soft font-sans leading-relaxed">
        Revenue servis = grandtotal faktur · Laba kotor (proxy) = revenue − diskon ·
        Estimasi biaya WO selalu nol di database ini sehingga tidak dipakai.
      </p>
    </div>
  );
}
