// Data turunan kartu jawaban asisten beserta state tampilannya (tab domain, tampilan tabel/grafik, tipe grafik).
// Semua nilai dihitung dari `answer` dan `question`; tidak memanggil backend. Dipakai AssistantAnswerCard.
// Mengembalikan: validTabs, partialView, isMultiTab, currentTab, activeRows, activeColumns, activeSql,
// incompleteAnswer, isRincianTransaksi, smartInsights, isKomparasiTahunan, grafikConfig, effectiveChartType,
// chartContentKey, activeTab, plus state dan setter: userTabPreference, setUserTabPreference, setChartType,
// activeDomainTab, setActiveDomainTab.
import { useMemo, useState } from 'react';
import { deteksiKecocokanGrafik } from '../../../utils/chartData';
import { validatedTabs } from '../../../utils/validatedTabs';
import { incompleteCurrentAnswer } from '../../../utils/answerCompletion';
import { partialAnswerPresentation } from '../../../utils/partialPresentation';
import { hitungSmartInsights, isPerbandinganTahunan } from '../../../utils/smartInsights';
import { pilihTabAktif, deteksiRincianTransaksi, tampilanAktif, grafikBermakna } from '../../../utils/kartuJawaban';

export default function useTurunanJawaban(answer, question) {
  const [userTabPreference, setUserTabPreference] = useState(null); // 'hybrid' | 'table' | 'chart' | null
  const [chartType, setChartType] = useState(null); // explicit choice; multi-series time defaults to line
  const [activeDomainTab, setActiveDomainTab] = useState(0);

  // Empty verified results preserve the user's requested domain and period.
  const validTabs = useMemo(() => validatedTabs(answer), [answer]);
  const partialView = useMemo(() => partialAnswerPresentation(answer), [answer]);

  // Bar tab HANYA aktif jika ada minimal 2 tabel/domain yang memiliki data
  const isMultiTab = validTabs.length > 1;

  // Jika hanya ada 1 tab berisi data, langsung pakai tab tersebut; jika >= 2 pakai tab yang diklik user
  const currentTab = useMemo(
    () => pilihTabAktif({ isMultiTab, validTabs, activeDomainTab, answer }),
    [isMultiTab, validTabs, activeDomainTab, answer]
  );

  const activeRows = useMemo(() => currentTab.rows || [], [currentTab.rows]);
  const activeColumns = useMemo(() => currentTab.columns || [], [currentTab.columns]);
  const activeSql = currentTab.sql || answer.sql || '';
  const incompleteAnswer = incompleteCurrentAnswer(currentTab);

  // Mode Buku Rincian Transaksi (Ledger): Tiap baris adalah faktur/transaksi perorangan
  // Pada mode ini, KPI Metric Banner disembunyikan agar tidak memicu ilusi optik "total mengecil"
  const isRincianTransaksi = useMemo(
    () => deteksiRincianTransaksi({
      title: currentTab.title,
      label: currentTab.label,
      totalFullCount: currentTab.total_full_count,
      jumlahBaris: activeRows.length,
      columns: activeColumns,
    }),
    [currentTab.title, currentTab.label, currentTab.total_full_count, activeRows.length, activeColumns]
  );

  const smartInsights = useMemo(
    () => (incompleteAnswer || isRincianTransaksi || currentTab.truncated || answer.truncated ? null : hitungSmartInsights(activeColumns, activeRows, currentTab.column_metadata || answer.column_metadata, currentTab.result_metadata || answer.result_metadata)),
    [incompleteAnswer, isRincianTransaksi, currentTab.truncated, currentTab.column_metadata, currentTab.result_metadata, answer.truncated, answer.column_metadata, answer.result_metadata, activeColumns, activeRows]
  );
  const isKomparasiTahunan = useMemo(
    () => isPerbandinganTahunan(question || answer.question || '', activeColumns, activeRows),
    [question, answer.question, activeColumns, activeRows]
  );

  const grafikConfig = useMemo(
    () => (incompleteAnswer || isRincianTransaksi ? { cocok: false, shouldDefaultChart: false } : grafikBermakna(deteksiKecocokanGrafik(activeColumns, activeRows, currentTab.column_metadata || answer.column_metadata, currentTab.result_metadata || answer.result_metadata), activeRows.length)),
    [incompleteAnswer, isRincianTransaksi, activeColumns, activeRows, currentTab.column_metadata, answer.column_metadata, currentTab.result_metadata, answer.result_metadata]
  );
  const effectiveChartType = chartType || (grafikConfig.periodSeries ? 'line' : 'bar');
  // View toggles preserve the mounted chart. Refresh it only when its actual
  // data, presentation metadata or chart type changes.
  const chartContentKey = useMemo(
    () => ({ grafikConfig, chartType: effectiveChartType, metadata: currentTab.column_metadata || answer.column_metadata }),
    [grafikConfig, effectiveChartType, currentTab.column_metadata, answer.column_metadata]
  );

  const activeTab = useMemo(
    () => tampilanAktif(grafikConfig, userTabPreference),
    [grafikConfig, userTabPreference]
  );

  return {
    validTabs, partialView, isMultiTab, currentTab, activeRows, activeColumns, activeSql, incompleteAnswer,
    isRincianTransaksi, smartInsights, isKomparasiTahunan, grafikConfig, effectiveChartType, chartContentKey,
    activeTab, userTabPreference, setUserTabPreference, setChartType, activeDomainTab, setActiveDomainTab,
  };
}
