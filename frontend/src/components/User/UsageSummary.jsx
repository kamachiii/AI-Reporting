import { formatManualCosts, formatTokenUsage } from '../../utils/aiUsage';

export default function UsageSummary({ usage }) {
  if (!usage) return null;
  const cost = formatManualCosts(usage.costs);
  return <div className="text-[11px] text-muted tabular-nums font-mono flex flex-wrap gap-x-3 gap-y-1 py-1">
    <span>{formatTokenUsage(usage)} · {usage.calls} panggilan AI</span>
    <span>{cost ? `Estimasi biaya tarif manual: ${cost}${usage.cost_complete ? '' : ' (sebagian)'}` : usage.calls ? 'Biaya belum dihitung: tarif/usage belum tersedia' : 'Tidak ada panggilan AI'}</span>
    {!!usage.calls && <details className="w-full"><summary className="cursor-pointer text-muted">Detail pemakaian</summary><div className="space-y-1 pt-1">
      <p>Input {(usage.reported_tokens?.input ?? 0).toLocaleString('id-ID')} · output {(usage.reported_tokens?.output ?? 0).toLocaleString('id-ID')} · cache terdata {usage.cached_input_tokens == null ? 'tidak diketahui' : usage.cached_input_tokens.toLocaleString('id-ID')}</p>
      {usage.cost_version !== 2 && <p>Perhitungan lama tanpa rincian cache; harga riwayat tidak dihitung ulang.</p>}
      {!!usage.cache_unknown_calls && <p>Rincian cache tidak diketahui pada {usage.cache_unknown_calls} panggilan; estimasi memakai tarif input biasa.</p>}
      {!!usage.cache_fallback_calls && <p>Tarif cache belum diisi; estimasi belum memperhitungkan diskon cache.</p>}
    </div></details>}
  </div>;
}
