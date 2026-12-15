import { ShieldCheck, Code2 } from 'lucide-react';
import UsageSummary from '../UsageSummary';
import PilihanKlarifikasi from '../PilihanKlarifikasi';
import { pilihanKlarifikasi } from '../../../utils/pilihanKlarifikasi';
import { teksMentahPercakapan } from '../../../utils/kartuJawaban';
import { bersihkanRingkasan } from './formatJawaban';
import { MarkdownNarrativeContent } from './NarasiMarkdown';

// Tampilan jawaban percakapan (teks saja, tanpa tabel/grafik): lencana jenis, ringkasan, pilihan klarifikasi, dan SQL audit lipat.
// Props: answer; activeRows dan activeColumns (tab aktif, dipakai membaca pesan dari hasil SQL basa-basi);
// onPilihKlarifikasi(pilihan); showAuditSql dan setShowAuditSql (state tombol SQL, dipegang induk).
export default function KartuPercakapan({ answer, activeRows, activeColumns, onPilihKlarifikasi, showAuditSql, setShowAuditSql }) {
  const isResultExplanation = answer?.intent === 'result_explanation';
  const isVerification = answer?.source === 'audit_verification' || answer?.metode === 'meta_verification';
  const textContent = bersihkanRingkasan(teksMentahPercakapan(answer, activeRows, activeColumns));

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
