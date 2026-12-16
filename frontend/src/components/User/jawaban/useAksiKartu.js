// Aksi kartu jawaban asisten: analisis naratif on-demand, ekspor Excel, dan salin tabel ke papan klip, lengkap dengan
// status sibuk dan toast. Pemanggilan backend lewat useAksiJawaban. Dipakai AssistantAnswerCard.
// Argumen: answer, question, branchCode (props kartu) dan hasil useTurunanJawaban (isMultiTab, validTabs, currentTab,
// activeRows, activeColumns, activeSql). Mengembalikan penjelasan, loadingExplain, isExporting, isCopied,
// handleExplain, handleExportExcel, handleCopyTable.
import { useEffect, useRef, useState } from 'react';
import toast from 'react-hot-toast';
import useAksiJawaban from '../useAksiJawaban';
import { downloadExcel } from '../../../utils/excelDownload';
import { susunEksporMulti, susunEksporTunggal, susunTsvTabel, pesanGalatEkspor } from '../../../utils/kartuJawaban';
import { formatHeaderKolom, formatTanggalWaktu } from './formatJawaban';

export default function useAksiKartu({ answer, question, branchCode, isMultiTab, validTabs, currentTab, activeRows, activeColumns, activeSql }) {
  const [penjelasan, setPenjelasan] = useState(null);
  const [loadingExplain, setLoadingExplain] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [isCopied, setIsCopied] = useState(false);
  const timerSalin = useRef(null);
  // Penghitung waktu "Tersalin!" tidak boleh hidup lebih lama dari kartu.
  useEffect(() => () => clearTimeout(timerSalin.current), []);
  const { jelaskan, eksporExcel } = useAksiJawaban();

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
        const res = await eksporExcel(
          susunEksporMulti({ branchCode, question, answer, validTabs, activeRows, activeColumns, activeSql })
        );
        const filename = downloadExcel(res, branchCode);
        toast.success(`${filename} berhasil diunduh (multi-sheet).`);
      } catch (err) {
        console.error('Gagal mengekspor Excel:', err);
        const errorMessage = await pesanGalatEkspor(err);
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
      const res = await eksporExcel(
        susunEksporTunggal({ branchCode, question, answer, currentTab, activeRows, activeColumns, activeSql })
      );

      const filename = downloadExcel(res, branchCode);
      toast.success(`${filename} berhasil diunduh.`);
    } catch (err) {
      console.error('Gagal mengekspor Excel:', err);
      const errorMessage = await pesanGalatEkspor(err);
      toast.error(errorMessage);
    } finally {
      setIsExporting(false);
    }
  };

  const handleCopyTable = () => {
    if (activeRows.length === 0) return;
    // navigator.clipboard tidak ada di konteks tidak aman (HTTP biasa) atau peramban lama.
    if (typeof navigator.clipboard?.writeText !== 'function') {
      toast.error('Peramban ini tidak mendukung penyalinan otomatis. Pilih sel tabel lalu salin dengan Ctrl+C.');
      return;
    }
    const tsv = susunTsvTabel(activeColumns, activeRows, { formatHeader: formatHeaderKolom, formatTanggalWaktu });
    navigator.clipboard.writeText(tsv).then(() => {
      setIsCopied(true);
      toast.success('Data tabel disalin ke clipboard!');
      clearTimeout(timerSalin.current);
      timerSalin.current = setTimeout(() => setIsCopied(false), 2000);
    }).catch(() => {
      toast.error('Gagal menyalin tabel.');
    });
  };

  return { penjelasan, loadingExplain, isExporting, isCopied, handleExplain, handleExportExcel, handleCopyTable };
}
