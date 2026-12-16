import { useState } from 'react';
import { AlertTriangle, Database } from 'lucide-react';
import { INCOMPLETE_ANSWER_NOTICE } from '../../utils/answerCompletion';
import { blokDariJawaban } from '../../utils/blokJawaban';
import { isJawabanPercakapan } from '../../utils/kartuJawaban';
import PartialAnswerNotice from './PartialAnswerNotice';
import UsageSummary from './UsageSummary';
import BlokJawaban from './BlokJawaban';
import BlokHasil from './blok/BlokHasil';
import CatatanData from './blok/CatatanData';
import { formatDurasi, bersihkanRingkasan } from './jawaban/formatJawaban';
import { MarkdownNarrativeContent } from './jawaban/NarasiMarkdown';
import { CatatanFilterBatalRetur, KonteksPresentasi } from './jawaban/CatatanPresentasi';
import useTurunanJawaban from './jawaban/useTurunanJawaban';
import KartuPercakapan from './jawaban/KartuPercakapan';

function lanjutkanBila(answer, onAsk) {
  return onAsk && answer?.is_partial && answer?.failure?.cause === 'step_limit_reached'
    ? () => onAsk('Lanjutkan pemeriksaan pertanyaan sebelumnya. Tampilkan bagian yang belum selesai.')
    : undefined;
}

// Kartu jawaban asisten. Semua jawaban data tampil sebagai blok (judul, grafik, tabel, Excel per hasil): jawaban beberapa
// hasil lewat BlokJawaban, jawaban satu tabel lewat satu BlokHasil. Jawaban percakapan tampil sebagai teks.
// Props: answer (jawaban dari server); question (pertanyaan pengguna, untuk nama berkas); branchCode;
// onAsk(teks) mengirim pertanyaan lanjutan; onPilihKlarifikasi(pilihan) menjawab pilihan klarifikasi.
export default function AssistantAnswerCard({ answer, question, branchCode, onAsk, onPilihKlarifikasi }) {
  if (blokDariJawaban(answer)) {
    return <JawabanBeberapaHasil answer={answer} question={question} branchCode={branchCode} onAsk={onAsk} />;
  }
  return <JawabanSatuHasil answer={answer} question={question} branchCode={branchCode} onAsk={onAsk} onPilihKlarifikasi={onPilihKlarifikasi} />;
}

function JawabanBeberapaHasil({ answer, question, branchCode, onAsk }) {
  const { partialView } = useTurunanJawaban(answer);
  return (
    <div className="space-y-3.5">
      <PartialAnswerNotice notice={partialView.notice} onContinue={lanjutkanBila(answer, onAsk)} />
      <BlokJawaban answer={answer} question={question} branchCode={branchCode} />
    </div>
  );
}

function JawabanSatuHasil({ answer, question, branchCode, onAsk, onPilihKlarifikasi }) {
  const [showAuditSql, setShowAuditSql] = useState(false);
  const { partialView, blok, incompleteAnswer } = useTurunanJawaban(answer);
  const durasi = formatDurasi(answer.duration_ms);

  if (isJawabanPercakapan(answer, blok.columns)) {
    return (
      <KartuPercakapan
        answer={answer}
        activeRows={blok.rows}
        activeColumns={blok.columns}
        onPilihKlarifikasi={onPilihKlarifikasi}
        showAuditSql={showAuditSql}
        setShowAuditSql={setShowAuditSql}
      />
    );
  }

  const konteks = { branchCode, question: question || answer.question, queryId: answer.query_id, conversationId: answer.conversation_id };
  return (
    <>
      <div className="space-y-3.5 py-1">
        <PartialAnswerNotice notice={partialView.notice} onContinue={lanjutkanBila(answer, onAsk)} />
        {answer.is_partial && (
          <div className="flex items-center gap-2 flex-wrap">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-caution-50/80 border border-caution-200 text-caution-800 text-xs font-medium">
              <AlertTriangle size={12} />
              <span>{answer.result_quality === 'dimension_data_unavailable'
                ? 'Rincian Dimensi Tidak Tersedia'
                : 'Hasil Parsial'}</span>
            </span>
          </div>
        )}

        {/* Narasi jawaban sebagai teks biasa, seperti balasan chat. */}
        {partialView.narrative && !incompleteAnswer && (
          <div className="font-sans text-[15px] leading-relaxed text-ink">
            <MarkdownNarrativeContent content={bersihkanRingkasan(partialView.narrative)} />
          </div>
        )}

        {/* HIGH-6 (T-6): disclosure transparan filter batal/retur */}
        <CatatanFilterBatalRetur status={answer.filter_batal_retur} />

        {incompleteAnswer && answer.failure?.code !== 'partial_result' && <div role="status" className="rounded-md border border-caution-200 bg-caution-50/80 p-3 text-xs leading-relaxed text-caution-900">{INCOMPLETE_ANSWER_NOTICE}</div>}

        {/* Konteks presentasi: gema filter + footnote rumus */}
        <KonteksPresentasi konteks={answer.konteks_presentasi} />

        {blok.rows.length === 0 ? (
          <div className="border border-dashed border-hairline rounded-lg px-4 py-6 text-center">
            <Database size={18} className="mx-auto text-muted/60 mb-1" aria-hidden="true" />
            <p className="text-sm text-body font-medium">Tidak ada data</p>
            <p className="text-xs text-muted mt-0.5">
              Tidak ditemukan data untuk cakupan laporan ini. Query selesai tanpa kesalahan.
            </p>
          </div>
        ) : (
          <BlokHasil blok={blok} konteks={konteks} />
        )}

        {/* Meta info: durasi, lalu pemakaian dan sumber data. */}
        {durasi && <p className="cetak-sembunyi text-[11px] text-muted tabular-nums">{durasi}</p>}
        <UsageSummary usage={answer.usage} />
      </div>
      <CatatanData temuan={answer?.temuan} />
    </>
  );
}
