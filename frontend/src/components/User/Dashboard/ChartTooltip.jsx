import { formatSingkat, formatAngka } from './formatka';

export default function ChartTooltip({ active, payload, label, formatUang = [] }) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="bg-canvas border border-hairline rounded-md shadow-sm px-3 py-2 text-xs font-sans">
      <p className="font-semibold text-ink mb-1">{label}</p>
      <div className="space-y-0.5">
        {payload.map((p) => {
          const uang = formatUang.includes(p.dataKey);
          const teks = uang ? formatSingkat(p.value) : formatAngka(p.value);
          return (
            <p key={String(p.dataKey)} className="text-body flex items-center gap-1.5">
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ backgroundColor: p.color || p.fill }}
              />
              <span className="text-muted">{p.name}:</span>
              <span className="font-semibold text-ink tabular-nums">{teks}</span>
            </p>
          );
        })}
      </div>
    </div>
  );
}
