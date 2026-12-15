import { useMemo, useState } from 'react';
import { AlertTriangle, Database, Layers, Loader2, Lightbulb, Car, Wrench, Package, Calendar, Table2, ShieldCheck, Code2, BarChart2, LineChart as LineChartIcon, Table as TableIcon } from 'lucide-react';
import useAksiJawaban from './useAksiJawaban';
import { deteksiKecocokanGrafik } from '../../utils/chartData';
import { validatedTabs } from '../../utils/validatedTabs';
import { incompleteCurrentAnswer, INCOMPLETE_ANSWER_NOTICE } from '../../utils/answerCompletion';
import { partialAnswerPresentation } from '../../utils/partialPresentation';
import PartialAnswerNotice from './PartialAnswerNotice';
import { downloadExcel } from '../../utils/excelDownload';
import { periodLabelForRow } from '../../utils/periodLabels';
import { hitungSmartInsights, isPerbandinganTahunan } from '../../utils/smartInsights';
import toast from 'react-hot-toast';
import UsageSummary from './UsageSummary';
import PilihanKlarifikasi from './PilihanKlarifikasi';
import { pilihanKlarifikasi } from '../../utils/pilihanKlarifikasi';
import { formatDurasi, formatHeaderKolom, bersihkanRingkasan, formatTanggalWaktu } from './jawaban/formatJawaban';
import { MarkdownNarrativeContent, FormattedExecutiveAnalysis } from './jawaban/NarasiMarkdown';
import KpiMetricBanner from './jawaban/KpiMetricBanner';
import { CatatanFilterBatalRetur, KonteksPresentasi } from './jawaban/CatatanPresentasi';
import GrafikHasil from './jawaban/GrafikHasil';
import TabelHasil from './jawaban/TabelHasil';
import { useTabelHasil } from './jawaban/useTabelHasil';

/** Ekstrak pesan error dari respons API (termasuk respons bertipe Blob). */
async function parseExportErrorMessage(err) {
  let errorMessage = 'Gagal mengekspor file Excel';
  const formatDetail = (detail) => {
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.map((d) => (typeof d === 'string' ? d : d.msg || JSON.stringify(d))).join(', ');
    }
    if (detail && typeof detail === 'object') return JSON.stringify(detail);
    return null;
  };

  if (err.response?.data instanceof Blob) {
    try {
      const text = await err.response.data.text();
      const json = JSON.parse(text);
      const detail = formatDetail(json.detail || json.message);
      if (detail) errorMessage = detail;
    } catch (decodeErr) {
      console.warn('Gagal membaca respons error blob:', decodeErr);
    }
  } else if (err.response?.data) {
    const detail = formatDetail(err.response.data.detail || err.response.data.message);
    if (detail) errorMessage = detail;
  } else if (err.message) {
    errorMessage = err.message;
  }
  return errorMessage;
}

export default function AssistantAnswerCard({
  answer,
  question,
  branchCode,
  onAsk,
  onPilihKlarifikasi,
}) {
  const [userTabPreference, setUserTabPreference] = useState(null); // 'hybrid' | 'table' | 'chart' | null
  const [chartType, setChartType] = useState(null); // explicit choice; multi-series time defaults to line
  const [penjelasan, setPenjelasan] = useState(null);
  const [loadingExplain, setLoadingExplain] = useState(false);
  const [activeDomainTab, setActiveDomainTab] = useState(0);
  const [isExporting, setIsExporting] = useState(false);
  const [isCopied, setIsCopied] = useState(false);
  const [showExportExcel] = useState(true);
  const [showAuditSql, setShowAuditSql] = useState(false);
  const { jelaskan, eksporExcel } = useAksiJawaban();

  // Empty verified results preserve the user's requested domain and period.
  const validTabs = useMemo(() => validatedTabs(answer), [answer]);
  const partialView = useMemo(() => partialAnswerPresentation(answer), [answer]);

  // Bar tab HANYA aktif jika ada minimal 2 tabel/domain yang memiliki data
  const isMultiTab = validTabs.length > 1;

  // Jika hanya ada 1 tab berisi data, langsung pakai tab tersebut; jika >= 2 pakai tab yang diklik user
  const currentTab = useMemo(() => {
    if (isMultiTab) {
      return validTabs[activeDomainTab] || validTabs[0];
    }
    if (validTabs.length === 1) {
      return validTabs[0];
    }
    return (answer.tabs && answer.tabs[0]) || answer;
  }, [isMultiTab, validTabs, activeDomainTab, answer]);

  const activeRows = useMemo(() => currentTab.rows || [], [currentTab.rows]);
  const activeColumns = useMemo(() => currentTab.columns || [], [currentTab.columns]);
  const activeSql = currentTab.sql || answer.sql || '';
  const incompleteAnswer = incompleteCurrentAnswer(currentTab);

  const durasi = formatDurasi(answer.duration_ms);

  // Mode Buku Rincian Transaksi (Ledger): Tiap baris adalah faktur/transaksi perorangan
  // Pada mode ini, KPI Metric Banner disembunyikan agar tidak memicu ilusi optik "total mengecil"
  const isRincianTransaksi = useMemo(() => {
    const title = String(currentTab.title || currentTab.label || '').toLowerCase();
    if (title.includes('rincian') || title.includes('detail')) {
      return true;
    }
    if (currentTab.total_full_count && currentTab.total_full_count > activeRows.length) {
      return true;
    }
    const colStr = activeColumns.map((c) => String(c).toLowerCase()).join(' ');
    const hasTxIdentifier = /nomor|norangka|nopolisi|invoice|nomor_pesanan|nomor_wo/.test(colStr);
    const hasNoAggregateCol = !activeColumns.some((c) => /total_|jumlah_|rata_|kontribusi/.test(String(c).toLowerCase()));
    return hasTxIdentifier && hasNoAggregateCol;
  }, [currentTab.title, currentTab.label, currentTab.total_full_count, activeRows.length, activeColumns]);

  const smartInsights = useMemo(
    () => (incompleteAnswer || isRincianTransaksi || currentTab.truncated || answer.truncated ? null : hitungSmartInsights(activeColumns, activeRows, currentTab.column_metadata || answer.column_metadata, currentTab.result_metadata || answer.result_metadata)),
    [incompleteAnswer, isRincianTransaksi, currentTab.truncated, currentTab.column_metadata, currentTab.result_metadata, answer.truncated, answer.column_metadata, answer.result_metadata, activeColumns, activeRows]
  );
  const isKomparasiTahunan = useMemo(
    () => isPerbandinganTahunan(question || answer.question || '', activeColumns, activeRows),
    [question, answer.question, activeColumns, activeRows]
  );

  const grafikConfig = useMemo(
    () => (incompleteAnswer || isRincianTransaksi ? { cocok: false, shouldDefaultChart: false } : deteksiKecocokanGrafik(activeColumns, activeRows, currentTab.column_metadata || answer.column_metadata, currentTab.result_metadata || answer.result_metadata)),
    [incompleteAnswer, isRincianTransaksi, activeColumns, activeRows, currentTab.column_metadata, answer.column_metadata, currentTab.result_metadata, answer.result_metadata]
  );
  const effectiveChartType=chartType || (grafikConfig.periodSeries?'line':'bar');
  // View toggles preserve the mounted chart. Refresh it only when its actual
  // data, presentation metadata or chart type changes.
  const chartContentKey = useMemo(
    () => ({ grafikConfig, chartType:effectiveChartType, metadata: currentTab.column_metadata || answer.column_metadata }),
    [grafikConfig, effectiveChartType, currentTab.column_metadata, answer.column_metadata]
  );

  const activeTab = useMemo(() => {
    if (!grafikConfig.cocok) return 'table';
    if (userTabPreference !== null) {
      if ((userTabPreference === 'chart' || userTabPreference === 'hybrid') && !grafikConfig.cocok) {
        return 'table';
      }
      return userTabPreference;
    }
    return grafikConfig.shouldDefaultChart ? 'hybrid' : 'table';
  }, [grafikConfig, userTabPreference]);

  const handleExplain = async () => {
    if (loadingExplain || !branchCode || !answer.query_id) return;
    setLoadingExplain(true);
    try {
      const res = await jelaskan({
        branchCode,
        queryId: answer.query_id,
        conversationId: answer.conversation_id,
        tabId: isMultiTab && currentTab ? currentTab.id : null,
      });
      setPenjelasan(res.narasi);
    } catch (err) {
      const detail = err.response?.data?.detail;
      toast.error(typeof detail === 'string' ? detail : 'Gagal memuat penjelasan naratif.');
    } finally {
      setLoadingExplain(false);
    }
  };

  const handleExportExcel = async () => {
    if (isMultiTab && validTabs.length > 0) {
      setIsExporting(true);
      try {
        const tabsPayload = validTabs.map((t) => ({
          tab_name: t.title || t.label,
          rows: t.rows || [],
          columns: t.columns || [],
          sql: t.sql || '',
          id: t.id,
        }));

        const res = await eksporExcel({
          branchCode,
          question: question || answer.question || 'Laporan Multi-Divisi',
          tabName: 'Multi-Divisi',
          rows: activeRows,
          columns: activeColumns,
          sql: activeSql,
          tabs: tabsPayload,
          queryId: answer.query_id,
          conversationId: answer.conversation_id,
        });
        const filename = downloadExcel(res, branchCode);
        toast.success(`${filename} berhasil diunduh (multi-sheet).`);
      } catch (err) {
        console.error('Gagal mengekspor Excel:', err);
        const errorMessage = await parseExportErrorMessage(err);
        toast.error(errorMessage);
      } finally {
        setIsExporting(false);
      }
      return;
    }

    if (activeRows.length === 0) {
      toast.error('Tidak ada data untuk diekspor');
      return;
    }
    setIsExporting(true);
    try {
      const tabLabel = currentTab ? (currentTab.label || currentTab.title) : null;
      const res = await eksporExcel({
        branchCode,
        question: question || answer.question || 'Laporan Data Dealer',
        tabName: tabLabel,
        tabId: currentTab?.id,
        rows: activeRows,
        columns: activeColumns,
        sql: activeSql,
        queryId: answer.query_id,
        conversationId: answer.conversation_id,
      });

      const filename = downloadExcel(res, branchCode);
      toast.success(`${filename} berhasil diunduh.`);
    } catch (err) {
      console.error('Gagal mengekspor Excel:', err);
      const errorMessage = await parseExportErrorMessage(err);
      toast.error(errorMessage);
    } finally {
      setIsExporting(false);
    }
  };

  const tabel = useTabelHasil(activeRows, activeColumns);

  const handleCopyTable = () => {
    if (activeRows.length === 0) return;
    const headerLine = activeColumns.map(formatHeaderKolom).join('\t');
    const rowLines = activeRows.map((row) => {
      const cells = Array.isArray(row) ? row : activeColumns.map((c) => row[c]);
      return cells.map((c, index) => {
        if (c === null || c === undefined) return '';
        const period = periodLabelForRow(activeColumns, row, index);
        if (period !== null) return period;
        const tglWaktu = formatTanggalWaktu(c);
        if (tglWaktu !== null) return tglWaktu;
        return String(c);
      }).join('\t');
    });
    const tsv = [headerLine, ...rowLines].join('\n');
    navigator.clipboard.writeText(tsv).then(() => {
      setIsCopied(true);
      toast.success('Data tabel disalin ke clipboard!');
      setTimeout(() => setIsCopied(false), 2000);
    }).catch(() => {
      toast.error('Gagal menyalin tabel.');
    });
  };

  const isDummySqlResponse = Boolean(
    activeColumns.length === 1 &&
    (String(activeColumns[0]).toLowerCase() === 'pesan' || String(activeColumns[0]).toLowerCase() === 'message' || String(activeColumns[0]).toLowerCase() === 'greeting')
  );

  const isConversational = Boolean(
    answer?.is_conversational_text ||
    answer?.source === 'conversational' ||
    answer?.source === 'audit_verification' ||
    answer?.metode === 'conversational' ||
    answer?.metode === 'conversational_explanation' ||
    answer?.metode === 'conversational_guide' ||
    answer?.metode === 'meta_verification' ||
    isDummySqlResponse
  );

  if (isConversational) {
    const isResultExplanation = answer?.intent === 'result_explanation';
    const isVerification = answer?.source === 'audit_verification' || answer?.metode === 'meta_verification';
    let rawText = answer.ringkasan || '';
    const dummyMatch = rawText.match(/Ditemukan \d+ baris hasil \(pesan:\s*(.*?)\)\.?$/i);
    if (dummyMatch && dummyMatch[1]) {
      rawText = dummyMatch[1];
    } else if (isDummySqlResponse && activeRows?.[0]) {
      const firstVal = Array.isArray(activeRows[0]) ? activeRows[0][0] : Object.values(activeRows[0])[0];
      if (firstVal && typeof firstVal === 'string') {
        rawText = firstVal;
      }
    }
    // Bersihkan karakter emoji
    rawText = rawText.replace(/[\u{1F300}-\u{1F9FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}]/gu, '').trim();
    const textContent = bersihkanRingkasan(rawText);

    return (
      <div className="space-y-3.5 py-1">
        {/* Header Badge */}
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap text-[11px] text-muted">
            {isVerification && <span className="inline-flex items-center gap-1.5 font-medium text-positive-800"><ShieldCheck size={13} />Pemeriksaan tercatat</span>}
            {!isVerification && isResultExplanation && <span>Penjelasan hasil sebelumnya</span>}
            {!isVerification && !isResultExplanation && answer?.metode === 'conversational_explanation' && <span>Penjelasan konteks</span>}
          </div>


        </div>

        <UsageSummary usage={answer.usage} />
        {/* Narrative Text */}
        <MarkdownNarrativeContent content={textContent} />
        <PilihanKlarifikasi pilihan={pilihanKlarifikasi(answer)} onPilih={onPilihKlarifikasi} />

        {/* Optional Collapsible Audited SQL Inspection */}
        {answer.sql && !String(answer.sql).includes('SQL tidak ditampilkan') && (
          <div className="pt-2 border-t border-hairline">
            <button
              type="button"
              onClick={() => setShowAuditSql(!showAuditSql)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-medium border border-hairline rounded-md text-muted hover:text-ink bg-canvas hover:bg-surface-soft transition-colors cursor-pointer"
            >
              <Code2 size={12} className="text-primary" />
              <span>{showAuditSql ? 'Sembunyikan SQL' : isResultExplanation ? 'Lihat SQL hasil yang dirujuk' : 'Periksa Logika Kueri SQL Audit'}</span>
            </button>
            {showAuditSql && (
              <div className="mt-2.5 p-3 rounded-md bg-surface-card/90 border border-hairline font-mono text-[11px] text-ink overflow-x-auto">
                <pre className="whitespace-pre-wrap">{answer.sql}</pre>
              </div>
            )}
          </div>
        )}

      </div>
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
          <div className="pt-1">
            <div className="flex items-center gap-1.5 p-1 bg-surface-card rounded-md border border-hairline overflow-x-auto">
              {validTabs.map((tab, idx) => {
                const isActive = (activeDomainTab >= validTabs.length ? 0 : activeDomainTab) === idx;
                return (
                  <button
                    key={tab.id || idx}
                    type="button"
                    onClick={() => {
                      setActiveDomainTab(idx);
                    }}
                    className={`flex items-center gap-2 px-3 py-1.5 rounded-md text-xs font-medium transition-all cursor-pointer whitespace-nowrap ${
                      isActive
                        ? 'bg-canvas shadow-kartu text-primary font-medium border border-hairline'
                        : 'text-muted hover:text-ink hover:bg-surface-soft/60'
                    }`}
                  >
                    {tab.icon === 'Car' ? <Car size={13} /> :
                     tab.icon === 'Wrench' ? <Wrench size={13} /> :
                     tab.icon === 'Package' ? <Package size={13} /> :
                     tab.icon === 'Calendar' ? <Calendar size={13} /> :
                     tab.icon === 'Table2' ? <Table2 size={13} /> :
                     <Layers size={13} />}
                    <span>{tab.title}</span>
                    <span className={`px-1.5 py-0.2 rounded-full text-[10px] ${
                      isActive ? 'bg-primary/10 text-primary' : 'bg-surface-card text-muted'
                    }`}>
                      {tab.total_full_count && tab.total_full_count > (tab.row_count ?? tab.rows?.length ?? 0)
                        ? `${tab.row_count ?? tab.rows?.length ?? 0} / ${tab.total_full_count.toLocaleString('id-ID')}`
                        : (tab.row_count ?? tab.rows?.length ?? 0)}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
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
          <div className="flex items-center justify-between pt-1 flex-wrap gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              {grafikConfig.cocok && (
                <div className="flex items-center gap-1 bg-surface-card p-0.5 rounded-md border border-hairline">
                  <button
                    type="button"
                    onClick={() => setUserTabPreference('hybrid')}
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
                    onClick={() => setUserTabPreference('chart')}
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
                    onClick={() => setUserTabPreference('table')}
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
                    onClick={() => setChartType('bar')}
                    className={`p-1 rounded-md text-xs transition-colors cursor-pointer ${
                      effectiveChartType === 'bar' ? 'bg-canvas shadow-kartu text-primary font-medium' : 'text-muted hover:text-ink'
                    }`}
                  >
                    <BarChart2 size={13} />
                  </button>
                  <button
                    type="button"
                    title="Grafik Garis Tren (Line)"
                    onClick={() => setChartType('line')}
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
