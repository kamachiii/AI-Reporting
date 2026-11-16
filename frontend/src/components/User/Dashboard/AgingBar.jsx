import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Cell,
} from 'recharts';
import ChartTooltip from './ChartTooltip';
import { keAngka, formatSingkat } from './formatka';

const BAKET = [
  { kunci: 'belum_jt', label: 'Belum JT', warna: '#35704a' },
  { kunci: 'jt30', label: '≤ 30 hr', warna: '#2a6f66' },
  { kunci: 'jt60', label: '31–60 hr', warna: '#e8a55a' },
  { kunci: 'jt90', label: '61–90 hr', warna: '#9e4f35' },
  { kunci: 'jt_lebih90', label: '> 90 hr', warna: '#c64545' },
];

export default function AgingBar({ baris, tinggi = 220 }) {
  const data = BAKET.map((b) => ({
    nama: b.label,
    nilai: Math.max(0, keAngka(baris?.[b.kunci])),
    warna: b.warna,
  }));
  const total = data.reduce((s, d) => s + d.nilai, 0);

  return (
    <div>
      <p className="text-xs text-muted font-sans mb-2">
        Total: <span className="font-semibold text-ink tabular-nums">{formatSingkat(total)}</span>
      </p>
      <div style={{ height: tinggi }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e6dfd8" vertical={false} />
            <XAxis dataKey="nama" tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={{ stroke: '#e6dfd8' }} interval={0} angle={-12} height={44} dy={6} />
            <YAxis tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={false} tickFormatter={(v) => formatSingkat(v)} width={72} />
            <Tooltip content={<ChartTooltip formatUang={['nilai']} />} cursor={{ fill: '#f5f0e8' }} />
            <Bar dataKey="nilai" name="Nominal" radius={[4, 4, 0, 0]}>
              {data.map((d) => (
                <Cell key={d.nama} fill={d.warna} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
