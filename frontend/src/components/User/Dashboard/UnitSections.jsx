import {
  ResponsiveContainer, BarChart, Bar, ComposedChart, Line, XAxis, YAxis,
  Tooltip, CartesianGrid, Cell,
} from 'recharts';
import { ClipboardList, Car, Wallet, AlertTriangle } from 'lucide-react';
import KpiCard from './KpiCard';
import MetricCard, { KartuKosong } from './MetricCard';
import AgingBar from './AgingBar';
import ChartTooltip from './ChartTooltip';
import {
  WARNA_GRAFIK, formatAngka, formatRupiah, formatSingkat, formatBulan,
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

export default function UnitSections({ data, memuat, ulangi }) {
  if (memuat && !data) return <RangkaMemuat />;

  const spk = baris0(data, 'spk');
  const jual = baris0(data, 'penjualan');
  const nilai = baris0(data, 'nilai_unit');
  const topTipe = metrik(data, 'top_tipe')?.rows || [];
  const topLeasing = (metrik(data, 'top_leasing')?.rows || [])
    .map((r) => ({ ...r, leasing: r.leasing || 'Tunai' }));
  const ar = baris0(data, 'ar_aging');

  const komponenNilai = nilai ? [
    { label: 'Rata-rata nilai jual akhir (hjakhir)', nilai: formatRupiah(nilai.avg_hjakhir) },
    { label: 'Rata-rata harga jual standar (hjunit)', nilai: formatRupiah(nilai.avg_hjunit) },
    { label: 'Rata-rata harga pokok (hpunit)', nilai: formatRupiah(nilai.avg_hpunit) },
    { label: 'Rata-rata DPP pembelian (hpdpp)', nilai: formatRupiah(nilai.avg_hpdpp) },
    { label: 'Rata-rata PPN pembelian (hpppn)', nilai: formatRupiah(nilai.avg_hpppn) },
  ] : [];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <KpiCard
          label="Total SPK"
          nilai={formatAngka(spk?.total)}
          sub={`Batal ${formatAngka(spk?.batal)} · Outstanding ${formatAngka(spk?.outstanding)}`}
          icon={ClipboardList}
        />
        <KpiCard
          label="Unit Terjual"
          nilai={formatAngka(jual?.unit)}
          sub={`Omzet ${formatSingkat(jual?.omzet)}`}
          icon={Car}
        />
        <KpiCard
          label="Diskon Penjualan"
          nilai={formatSingkat(jual?.diskon)}
          sub={`Revenue ${formatSingkat(nilai?.revenue)}`}
          icon={Wallet}
          aksen="text-accent-amber bg-accent-amber/10 border-accent-amber/20"
        />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <MetricCard
          judul="Tren SPK Bulanan"
          sub="Jumlah SPK per bulan pada periode"
          metrik={metrik(data, 'spk_bulanan')}
          onUlangi={ulangi}
        >
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={denganBulan(metrik(data, 'spk_bulanan')?.rows)} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e6dfd8" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#6c6a64' }} tickLine={false} axisLine={{ stroke: '#e6dfd8' }} />
                <YAxis tick={{ fontSize: 11, fill: '#6c6a64' }} tickLine={false} axisLine={false} width={40} allowDecimals={false} />
                <Tooltip content={<ChartTooltip />} cursor={{ fill: '#f5f0e8' }} />
                <Bar dataKey="total" name="SPK" fill={WARNA_GRAFIK.utama} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </MetricCard>

        <MetricCard
          judul="Tren Penjualan Bulanan"
          sub="Unit terjual (batang) & omzet (garis)"
          metrik={metrik(data, 'penjualan_bulanan')}
          onUlangi={ulangi}
        >
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={denganBulan(metrik(data, 'penjualan_bulanan')?.rows)} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e6dfd8" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#6c6a64' }} tickLine={false} axisLine={{ stroke: '#e6dfd8' }} />
                <YAxis yAxisId="kiri" tick={{ fontSize: 11, fill: '#6c6a64' }} tickLine={false} axisLine={false} width={40} allowDecimals={false} />
                <YAxis yAxisId="kanan" orientation="right" tick={{ fontSize: 11, fill: '#6c6a64' }} tickLine={false} axisLine={false} width={64} tickFormatter={(v) => formatSingkat(v)} />
                <Tooltip content={<ChartTooltip formatUang={['omzet']} />} cursor={{ fill: '#f5f0e8' }} />
                <Bar yAxisId="kiri" dataKey="unit" name="Unit" fill={WARNA_GRAFIK.teal} radius={[4, 4, 0, 0]} />
                <Line yAxisId="kanan" type="monotone" dataKey="omzet" name="Omzet" stroke={WARNA_GRAFIK.utama} strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </MetricCard>

        <MetricCard
          judul="Tipe Terlaris"
          sub="5 tipe dengan unit terbanyak"
          metrik={metrik(data, 'top_tipe')}
          onUlangi={ulangi}
        >
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topTipe} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e6dfd8" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11, fill: '#6c6a64' }} tickLine={false} axisLine={false} allowDecimals={false} />
                <YAxis type="category" dataKey="tipe" tick={{ fontSize: 11, fill: '#3d3d3a' }} tickLine={false} axisLine={false} width={150} />
                <Tooltip content={<ChartTooltip />} cursor={{ fill: '#f5f0e8' }} />
                <Bar dataKey="unit" name="Unit" radius={[0, 4, 4, 0]}>
                  {topTipe.map((r, i) => (
                    <Cell key={r.tipe} fill={i === 0 ? WARNA_GRAFIK.utama : WARNA_GRAFIK.teal} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </MetricCard>

        <MetricCard
          judul="Komposisi Pembiayaan"
          sub="Top leasing + tunai (kode bank kosong)"
          metrik={metrik(data, 'top_leasing')}
          onUlangi={ulangi}
        >
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topLeasing} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e6dfd8" vertical={false} />
                <XAxis dataKey="leasing" tick={{ fontSize: 11, fill: '#6c6a64' }} tickLine={false} axisLine={{ stroke: '#e6dfd8' }} />
                <YAxis tick={{ fontSize: 11, fill: '#6c6a64' }} tickLine={false} axisLine={false} width={40} allowDecimals={false} />
                <Tooltip content={<ChartTooltip />} cursor={{ fill: '#f5f0e8' }} />
                <Bar dataKey="total" name="SPK" radius={[4, 4, 0, 0]}>
                  {topLeasing.map((r) => (
                    <Cell key={r.leasing} fill={r.leasing === 'Tunai' ? WARNA_GRAFIK.hijau : WARNA_GRAFIK.amber} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </MetricCard>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <MetricCard
          judul="Komponen Nilai Unit"
          sub="Rata-rata per unit — transparan, bukan laba final"
          metrik={metrik(data, 'nilai_unit')}
          onUlangi={ulangi}
          kanan={(
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[11px] font-medium shrink-0">
              <AlertTriangle size={11} />
              Menunggu konfirmasi akuntansi
            </span>
          )}
        >
          <dl className="divide-y divide-hairline/60">
            {komponenNilai.map((k) => (
              <div key={k.label} className="flex items-center justify-between gap-3 py-2">
                <dt className="text-xs text-body font-sans">{k.label}</dt>
                <dd className="text-sm font-semibold text-ink tabular-nums whitespace-nowrap">{k.nilai}</dd>
              </div>
            ))}
          </dl>
          <p className="text-[11px] text-muted-soft font-sans mt-2 leading-relaxed">
            Angka laba unit belum ditampilkan karena komponen harga pokok tumpang tindih
            dan rumus final menunggu konfirmasi akuntansi dealer.
          </p>
        </MetricCard>

        <MetricCard
          judul="Umur Piutang"
          sub="Saldo per bucket keterlambatan"
          metrik={metrik(data, 'ar_aging')}
          onUlangi={ulangi}
        >
          {ar ? <AgingBar baris={ar} /> : <KartuKosong pesan="Tidak ada data pada periode ini." />}
        </MetricCard>
      </div>
    </div>
  );
}
