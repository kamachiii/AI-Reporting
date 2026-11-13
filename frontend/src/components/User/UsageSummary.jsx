import { formatManualCosts, formatTokenUsage } from '../../utils/aiUsage';

/**
 * Pemakaian dan sumber data: seluruhnya di balik satu disclosure agar jawaban
 * tampil lebih dulu, bukan tagihan token.
 */
export default function UsageSummary({ usage }) {
  if (!usage) return null;
  const cost = formatManualCosts(usage.costs);
  const ringkas = `${formatTokenUsage(usage)} · ${usage.calls} panggilan AI`;
  return <details className="group text-[11px] text-muted tabular-nums">
    <summary className="inline-flex cursor-pointer items-center gap-1.5 py-1 hover:text-body">
      <span className="text-primary group-open:hidden">+</span>
      <span className="hidden text-primary group-open:inline">-</span>
      <span>Pemakaian dan sumber data</span>
    </summary>
    <div className="space-y-1 pt-1.5">
      <p>{ringkas}</p>
      <p>{cost ? `Estimasi biaya tarif manual: ${cost}${usage.cost_complete ? '' : ' (sebagian)'}` : usage.calls ? 'Biaya belum dihitung: tarif/usage belum tersedia' : 'Tidak ada panggilan AI'}</p>
      {!!usage.calls && <>
        <p>Input {(usage.reported_tokens?.input ?? 0).toLocaleString('id-ID')} · output {(usage.reported_tokens?.output ?? 0).toLocaleString('id-ID')} · cache terdata {usage.cached_input_tokens == null ? 'tidak diketahui' : usage.cached_input_tokens.toLocaleString('id-ID')}</p>
        {usage.cost_version !== 2 && <p>Perhitungan lama tanpa rincian cache; harga riwayat tidak dihitung ulang.</p>}
        {!!usage.cache_unknown_calls && <p>Rincian cache tidak diketahui pada {usage.cache_unknown_calls} panggilan; estimasi memakai tarif input biasa.</p>}
        {!!usage.cache_fallback_calls && <p>Tarif cache belum diisi; estimasi belum memperhitungkan diskon cache.</p>}
      </>}
    </div>
  </details>;
}
