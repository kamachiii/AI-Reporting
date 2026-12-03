import { memo } from 'react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts';
import { nilaiBerjenis, angkaID } from '../../../utils/formatBlok';
import { nominalRingkas } from '../../../utils/formatAngka';

const WARNA = ['#9e4f35', '#2a6f66'];

function sumbuY(kind) {
  return (nilai) => (kind === 'money' ? nominalRingkas(nilai) : angkaID(nilai, 0));
}

/** Batang sederhana: satu atau dua seri per kelompok. Tinggi tetap supaya blok berdampingan rapi. */
function GrafikBlok({ data, seri, kind, ringkasLabel }) {
  return (
    <div className="h-56 w-full" role="img" aria-label={ringkasLabel}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barGap={2}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e6dfd8" />
          <XAxis dataKey="k" tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={{ stroke: '#e6dfd8' }} interval="preserveStartEnd" />
          <YAxis width={54} tick={{ fontSize: 11, fill: '#636159' }} tickLine={false} axisLine={false} tickFormatter={sumbuY(kind)} />
          <Tooltip
            cursor={{ fill: 'rgba(158,79,53,0.06)' }}
            contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e6dfd8', background: '#faf9f5' }}
            formatter={(nilai, nama) => [nilaiBerjenis(nilai, kind), nama]}
          />
          {seri.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} iconType="square" iconSize={9} />}
          {seri.map((s, i) => (
            <Bar key={s.key} dataKey={s.key} name={s.label} fill={WARNA[i % WARNA.length]} radius={[3, 3, 0, 0]} maxBarSize={28} isAnimationActive={false} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export default memo(GrafikBlok);
