import { useState } from 'react';
import { Download } from 'lucide-react';
import toast from 'react-hot-toast';
import useAksiJawaban from '../useAksiJawaban';
import { downloadExcel } from '../../../utils/excelDownload';
import { pesanGalatEkspor } from '../../../utils/kartuJawaban';

/** Unduh Excel satu blok: server membuat lembar dari hasil tersimpan, dipilih lewat id blok. */
export default function UnduhBlok({ blok, konteks }) {
  const [sibuk, setSibuk] = useState(false);
  const { eksporExcel } = useAksiJawaban();
  const unduh = async () => {
    if (sibuk || blok.rows.length === 0) return;
    setSibuk(true);
    try {
      const res = await eksporExcel({
        branchCode: konteks.branchCode,
        question: konteks.question || 'Laporan Data Dealer',
        tabName: blok.title || blok.namaTab,
        // Jawaban satu tabel tidak punya id blok di server; hanya tab sungguhan yang dirujuk.
        tabId: blok.tunggal ? blok.idTab : blok.id,
        rows: blok.rows,
        columns: blok.columns,
        sql: blok.sql || '',
        queryId: konteks.queryId,
        conversationId: konteks.conversationId,
      });
      toast.success(`${downloadExcel(res, konteks.branchCode)} berhasil diunduh.`);
    } catch (err) {
      console.error('Gagal mengekspor Excel:', err);
      toast.error(await pesanGalatEkspor(err));
    } finally {
      setSibuk(false);
    }
  };
  return (
    <button
      type="button" onClick={unduh} disabled={sibuk || blok.rows.length === 0}
      aria-label={blok.title ? `Unduh Excel ${blok.title}` : 'Unduh Excel'} title="Unduh Excel"
      className="inline-flex min-h-9 items-center gap-1.5 rounded-md px-2 text-xs text-muted transition-colors hover:text-ink focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary disabled:opacity-40"
    >
      <Download size={14} aria-hidden="true" />Excel
    </button>
  );
}
