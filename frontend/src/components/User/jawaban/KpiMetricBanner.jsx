import { TrendingUp, TrendingDown, Award } from 'lucide-react';

export default function KpiMetricBanner({ smartInsights }) {
  if (smartInsights?.precisionNotice) return <p className="rounded-lg border border-hairline bg-surface-soft px-4 py-3 text-xs text-muted">{smartInsights.precisionNotice}</p>;
  if (!smartInsights || !smartInsights.hasInsights) return null;

  const {
    metricName,
    totalFormatted,
    rataRataFormatted,
    tertinggi,
    deltaPersen,
    arahTren,
    trenDariNol,
    semuaNilaiSama,
    semuaNilaiNol,
    jumlahData,
    isTimeSeries,
    categoryLabel,
    missingCount,
    trendFromLabel,trendToLabel,
    coverage,
    groupLabel,
    nonAdditive,
    valueRangeFormatted,
  } = smartInsights;

  const hasTren = deltaPersen !== null;
  const hasMultiple = jumlahData > 1;
  // SUB-1/SUB-3 (MEDIUM-3): nilai identik & tren dari nol butuh label netral
  // yang jujur, bukan "Puncak Tertinggi"/"Rata-Rata" yang tidak relevan.
  const adaDinamika = hasTren || trenDariNol === true;

  return (
    <div className="bg-surface-card/60 border border-hairline rounded-lg p-3.5 space-y-2.5 shadow-kartu">
      <div className="flex items-center justify-between text-muted text-[11px] border-b border-hairline/60 pb-2">
        <span className="inline-flex items-center gap-1.5 font-medium text-ink tracking-wide">
          <Award size={13} className="text-primary" />
          <span>Indikator Kinerja Utama (KPI)</span>
        </span>
        <span className="font-mono tabular-nums text-muted">{jumlahData} {smartInsights.groupLabel || 'kelompok hasil'}</span>
      </div>

      <div className={`grid grid-cols-1 ${hasMultiple ? 'sm:grid-cols-3' : ''} gap-2.5 pt-0.5`}>
        {/* Card 1: Total Akumulasi */}
        <div className="bg-canvas border border-hairline rounded-md p-3 flex flex-col justify-between">
          <div className="text-[10px] font-mono text-muted uppercase tracking-wider">
            {nonAdditive ? metricName || 'Nilai hasil' : missingCount ? `Subtotal ${metricName || 'Nilai'}` : metricName && /^(?:grand )?total\b/i.test(metricName) ? metricName : `Total ${metricName || 'Nilai'}`}
          </div>
          <div className="text-lg sm:text-xl font-medium font-sans text-ink tabular-nums mt-1">
            {(nonAdditive ? valueRangeFormatted : totalFormatted) || '—'}
          </div>
          <div className="text-[11px] text-muted truncate mt-1">
            {nonAdditive ? missingCount ? `Rentang nilai yang tersedia; ${missingCount} nilai kosong tetap di tabel` : semuaNilaiSama ? 'Nilai yang ditampilkan sama pada setiap kelompok' : jumlahData<=1 ? 'Nilai pada hasil query' : 'Rentang nilai pada kelompok hasil yang ditampilkan' : !totalFormatted ? 'Metrik/kelompok ini tidak dapat dijumlahkan sebagai total' : coverage==='selected_groups'?'Cakupan kelompok terpilih pada ranking':missingCount ? `${missingCount} nilai kosong tidak dihitung` : hasMultiple ? `Akumulasi dari ${jumlahData} ${groupLabel==='periode'?'kelompok periode':'kelompok hasil'}` : 'Nilai pada hasil query'}
          </div>
        </div>

        {hasMultiple && <>
        {/* Card 2: Rata-Rata atau Dinamika Tren */}
        <div className="bg-canvas border border-hairline rounded-md p-3 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-mono text-muted uppercase tracking-wider">
              {nonAdditive ? 'Kelompok dengan nilai' : adaDinamika ? 'Dinamika Tren' : 'Rata-Rata'}
            </span>
            {adaDinamika && (
              <span
                className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium font-mono tabular-nums ${
                  arahTren === 'naik'
                    ? 'bg-positive-50/90 text-positive-800 border border-positive-200/80'
                    : arahTren === 'turun'
                      ? 'bg-alert-50/90 text-alert-800 border border-alert-200/80'
                      : 'bg-surface-soft text-body border border-hairline'
                }`}
              >
                {arahTren === 'naik' ? <TrendingUp size={10} /> : arahTren === 'turun' ? <TrendingDown size={10} /> : null}
                <span>{trenDariNol ? 'Baru' : Number(deltaPersen) > 0 ? `+${deltaPersen}%` : `${deltaPersen}%`}</span>
              </span>
            )}
          </div>
          <div className="text-lg sm:text-xl font-medium font-sans text-ink tabular-nums mt-1">
            {nonAdditive ? jumlahData : trenDariNol ? 'Baru' : hasTren ? `${deltaPersen}%` : rataRataFormatted || '—'}
          </div>
          <div className="text-[11px] text-muted truncate mt-1">
            {nonAdditive ? 'Kelompok pada hasil yang ditampilkan, bukan total populasi' : trenDariNol
              ? 'Nilai periode awal 0, jadi Δ% tak berhingga'
              : hasTren ? `${trendFromLabel || 'Periode awal'} → ${trendToLabel || 'periode akhir'} · ${metricName}` : hasMultiple ? `Rata-rata per ${isTimeSeries ? 'periode' : categoryLabel || 'kelompok'}` : 'Nilai tercatat'}
          </div>
        </div>

        {/* Card 3: Puncak Tertinggi / Rekor */}
        <div className="bg-canvas border border-hairline rounded-md p-3 flex flex-col justify-between">
          <div className="text-[10px] font-mono text-muted uppercase tracking-wider">
            {tertinggi ? 'Puncak Tertinggi' : 'Status Performa'}
          </div>
          <div className="text-lg sm:text-xl font-medium font-sans text-ink tabular-nums mt-1 truncate">
            {tertinggi ? tertinggi.nilaiFormatted : semuaNilaiSama ? valueRangeFormatted : '—'}
          </div>
          <div className="text-[11px] text-muted truncate mt-1" title={tertinggi ? tertinggi.label : ''}>
            {tertinggi
              ? `${isTimeSeries ? 'Periode' : categoryLabel || 'Kelompok'}: ${tertinggi.label}`
              : semuaNilaiSama
                ? (semuaNilaiNol ? 'Nilai hasil query sama-sama nol' : `Semua ${isTimeSeries ? 'periode' : 'kelompok'} bernilai sama`)
                : 'Hanya satu baris data'}
          </div>
        </div>
        </>}
      </div>
    </div>
  );
}
