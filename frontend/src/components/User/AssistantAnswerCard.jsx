import { useState } from 'react';
import { AlertTriangle, Database, Loader2, Lightbulb, Table2 } from 'lucide-react';
import { INCOMPLETE_ANSWER_NOTICE } from '../../utils/answerCompletion';
import { isJawabanPercakapan } from '../../utils/kartuJawaban';
import PartialAnswerNotice from './PartialAnswerNotice';
import UsageSummary from './UsageSummary';
import { formatDurasi, bersihkanRingkasan } from './jawaban/formatJawaban';
import { MarkdownNarrativeContent, FormattedExecutiveAnalysis } from './jawaban/NarasiMarkdown';
import KpiMetricBanner from './jawaban/KpiMetricBanner';
import { CatatanFilterBatalRetur, KonteksPresentasi } from './jawaban/CatatanPresentasi';
import GrafikHasil from './jawaban/GrafikHasil';
import TabelHasil from './jawaban/TabelHasil';
import { useTabelHasil } from './jawaban/useTabelHasil';
import useTurunanJawaban from './jawaban/useTurunanJawaban';
import useAksiKartu from './jawaban/useAksiKartu';
import KartuPercakapan from './jawaban/KartuPercakapan';
import BilahTabDomain from './jawaban/BilahTabDomain';
import BilahTampilan from './jawaban/BilahTampilan';

// Kartu jawaban asisten: narasi, tab domain, KPI, grafik, dan tabel hasil (atau teks percakapan).
// Props: answer (jawaban dari server); question (pertanyaan pengguna, untuk nama berkas dan deteksi komparasi);
// branchCode; onAsk(teks) mengirim pertanyaan lanjutan; onPilihKlarifikasi(pilihan) menjawab pilihan klarifikasi.
// Data turunan di jawaban/useTurunanJawaban, aksi (jelaskan, ekspor, salin) di jawaban/useAksiKartu.
export default function AssistantAnswerCard({
  answer,
  question,
  branchCode,
  onAsk,
  onPilihKlarifikasi,
}) {
  const [showExportExcel] = useState(true);
  const [showAuditSql, setShowAuditSql] = useState(false);
  const turunan = useTurunanJawaban(answer, question);
  const {
    validTabs, partialView, isMultiTab, currentTab, activeRows, activeColumns, activeSql, incompleteAnswer,
    isRincianTransaksi, smartInsights, isKomparasiTahunan, grafikConfig, effectiveChartType, chartContentKey,
    activeTab, userTabPreference, setUserTabPreference, setChartType, activeDomainTab, setActiveDomainTab,
  } = turunan;
  const { penjelasan, loadingExplain, isExporting, isCopied, handleExplain, handleExportExcel, handleCopyTable } = useAksiKartu({
    answer, question, branchCode, isMultiTab, validTabs, currentTab, activeRows, activeColumns, activeSql,
  });

  const durasi = formatDurasi(answer.duration_ms);

  const tabel = useTabelHasil(activeRows, activeColumns);

  if (isJawabanPercakapan(answer, activeColumns)) {
    return (
      <KartuPercakapan
        answer={answer}
        activeRows={activeRows}
        activeColumns={activeColumns}
        onPilihKlarifikasi={onPilihKlarifikasi}
        showAuditSql={showAuditSql}
        setShowAuditSql={setShowAuditSql}
      />
    );
  }

  return (
    <>
      <div className="space-y-3.5 py-1">
        <PartialAnswerNotice notice={partialView.notice}
          onContinue={onAsk && answer?.is_partial && answer?.failure?.cause === 'step_limit_reached'
            ? () => onAsk('Lanjutkan pemeriksaan pertanyaan sebelumnya. Tampilkan bagian yang belum selesai.')
            : undefined} />
        {/* Executive Dossier Header */}
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            {answer.is_partial && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-caution-50/80 border border-caution-200 text-caution-800 text-xs font-medium">
                <AlertTriangle size={12} />
                <span>{answer.result_quality === 'dimension_data_unavailable'
                  ? 'Rincian Dimensi Tidak Tersedia'
                  : 'Hasil Parsial'}</span>
              </span>
            )}
          </div>


        </div>

        {/* Narasi jawaban sebagai teks biasa, seperti balasan chat. Dulu dibungkus kotak
            bergaris dengan label "Catatan" dan huruf tebal sehingga jawaban utama terasa
            seperti catatan kaki laporan. */}
        {partialView.narrative && !incompleteAnswer && (
          <div className="font-sans text-[15px] leading-relaxed text-ink">
            <MarkdownNarrativeContent content={bersihkanRingkasan(partialView.narrative)} />
          </div>
        )}

        {/* HIGH-6 (T-6): disclosure transparan filter batal/retur */}
        <CatatanFilterBatalRetur status={answer.filter_batal_retur} />

        {/* Tombol On-Demand Explain (Mode Operasional) */}
        {answer.allow_explain && !penjelasan && (
          <div className="pt-0.5">
            <button
              type="button"
              onClick={handleExplain}
              disabled={loadingExplain}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-hairline rounded-md text-ink bg-canvas hover:bg-surface-soft transition-colors disabled:opacity-50 cursor-pointer shadow-kartu"
            >
              {loadingExplain ? <Loader2 size={12} className="animate-spin text-primary" /> : <Lightbulb size={12} className="text-primary" />}
              <span>{loadingExplain ? 'Menyusun analisis mendalam…' : 'Analisis Naratif Eksekutif'}</span>
            </button>
          </div>
        )}

        {/* Hasil Narasi Analisis Eksekutif On-Demand (Terformat rapi tanpa semut berbaris) */}
        {penjelasan && (
          <div className="bg-surface-card/70 border border-hairline rounded-lg p-4 space-y-3 animate-fadeIn">
            <div className="flex items-center gap-1.5 text-ink font-medium text-xs uppercase tracking-wider border-b border-hairline/60 pb-2">
              <Lightbulb size={13} className="text-primary" />
              <span>Analisis Eksekutif Data</span>
            </div>
            <FormattedExecutiveAnalysis text={penjelasan} />
          </div>
        )}

        {/* Multi-Domain Tab Bar - HANYA tampil jika minimal 2 tabel memiliki data */}
        {isMultiTab && (
          <BilahTabDomain validTabs={validTabs} activeDomainTab={activeDomainTab} onPilih={setActiveDomainTab} />
        )}

        {/* Executive KPI Metric Banner — Eksklusif untuk mode ringkasan/komparasi data agregat */}
        {incompleteAnswer && answer.failure?.code !== 'partial_result' && <div role="status" className="rounded-md border border-caution-200 bg-caution-50/80 p-3 text-xs leading-relaxed text-caution-900">{INCOMPLETE_ANSWER_NOTICE}</div>}
        {!incompleteAnswer && !isRincianTransaksi && !isKomparasiTahunan && (
          <KpiMetricBanner smartInsights={smartInsights} />
        )}

        {/* Transaction Ledger Header — Untuk tabel rincian transaksi mentah */}
        {isRincianTransaksi && currentTab.total_full_count && (
          <div className="flex items-center justify-between text-xs px-3 py-2 bg-surface-card/60 border border-hairline rounded-md text-muted shadow-kartu">
            <span className="flex items-center gap-1.5 font-medium text-ink">
              <Table2 size={13} className="text-primary" />
              <span>Buku Transaksi ({currentTab.title || 'Rincian Transaksi'})</span>
            </span>
            <span className="font-mono text-[11px] text-muted">
              Menampilkan {activeRows.length} faktur sampel dari total {currentTab.total_full_count.toLocaleString('id-ID')} transaksi
            </span>
          </div>
        )}

        {/* Konteks presentasi: gema filter + footnote rumus */}
        <KonteksPresentasi konteks={answer.konteks_presentasi} />

        {/* Switcher Tab & Toolbar Aksi: Kombinasi vs Grafik vs Tabel Data */}
        {activeRows.length > 0 && grafikConfig.cocok && (
          <BilahTampilan
            grafikConfig={grafikConfig}
            activeTab={activeTab}
            userTabPreference={userTabPreference}
            effectiveChartType={effectiveChartType}
            onTampilan={setUserTabPreference}
            onTipeGrafik={setChartType}
          />
        )}

        {/* Tampilan Konten: Grafik vs Tabel */}
        {grafikConfig.reason && <p className="text-xs text-muted">{grafikConfig.reason}</p>}
        {grafikConfig.chartTruncated && <p className="text-xs text-muted">Grafik menampilkan 50 dari {grafikConfig.sourceRowCount} kelompok. Tabel dan ekspor tetap memuat hasil yang tersedia.</p>}
        {activeRows.length === 0 ? (
          <div className="border border-dashed border-hairline rounded-lg px-4 py-6 text-center">
            <Database size={18} className="mx-auto text-muted/60 mb-1" aria-hidden="true" />
            <p className="text-sm text-body font-medium">Tidak ada data</p>
            <p className="text-xs text-muted mt-0.5">
              Tidak ditemukan data untuk cakupan laporan ini. Query selesai tanpa kesalahan.
            </p>
          </div>
        ) : (
          <div className="space-y-4 relative">
            {/* Visualisasi Grafik (Tampil jika mode 'hybrid' atau 'chart') */}
            {grafikConfig.cocok && (
              <GrafikHasil grafikConfig={grafikConfig} activeTab={activeTab} chartContentKey={chartContentKey}
                effectiveChartType={effectiveChartType} columnMetadata={currentTab.column_metadata || answer.column_metadata} />
            )}

            {/* Tabel Data (Tampil jika mode 'hybrid' atau 'table') */}
            {(activeTab === 'hybrid' || activeTab === 'table') && (
              <TabelHasil tabel={tabel} currentTab={currentTab} answer={answer} activeRows={activeRows} activeColumns={activeColumns}
                showExportExcel={showExportExcel} handleExportExcel={handleExportExcel} isExporting={isExporting}
                handleCopyTable={handleCopyTable} isCopied={isCopied} />
            )}
      </div>
    )}

        {/* Peringatan hasil terpotong (row cap 500 di executor) */}
        {answer.truncated && (
          <p className="flex items-center gap-1.5 text-xs text-error">
            <AlertTriangle size={13} className="shrink-0" />
            Hasil dipotong pada {answer.row_count} baris. Persempit pertanyaan
            untuk melihat sisanya.
          </p>
        )}


        {/* Meta info: durasi, lalu pemakaian dan sumber data (dulu di atas jawaban). */}
        {durasi && <p className="cetak-sembunyi text-[11px] text-muted tabular-nums">{durasi}</p>}
        <UsageSummary usage={answer.usage} />


      </div>

    </>
  );
}
