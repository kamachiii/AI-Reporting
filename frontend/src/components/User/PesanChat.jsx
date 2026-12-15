import { useEffect, useState, useMemo, memo } from 'react';
import { motion } from 'framer-motion';
import toast from 'react-hot-toast';
import { RotateCcw, Copy, Check } from 'lucide-react';

import AssistantAnswerCard from './AssistantAnswerCard';
import BlokJawaban from './BlokJawaban';
import CatatanData from './blok/CatatanData';
import ClarificationCard from './ClarificationCard';
import UsageSummary from './UsageSummary';
import { blokDariJawaban, teksJawaban } from '../../utils/blokJawaban';
import { failureHeading } from '../../utils/errorChat';
import { jamPesan } from '../../utils/jamPesan';

// Setelah selang ini tanpa jawaban, pengguna diberi tahu bahwa menunggu lebih lama dari biasa
// dan boleh menghentikan permintaan (batas waktu server 5 menit).
const JEDA_PETUNJUK_LAMBAT_MS = 30000;

function ThinkingIndicator({ teks }) {
  const [lambat, setLambat] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLambat(true), JEDA_PETUNJUK_LAMBAT_MS);
    return () => clearTimeout(timer);
  }, []);
  return (
    <div className="space-y-1.5 py-1 px-1.5 text-xs select-none" aria-live="polite">
    <div className="flex items-center gap-3">
      <div className="flex items-center gap-1.5">
        <span className="w-2 h-2 rounded-full bg-primary/80 animate-pulse" style={{ animationDuration: '1.2s' }} />
        <span className="w-2 h-2 rounded-full bg-primary/60 animate-pulse" style={{ animationDuration: '1.2s', animationDelay: '0.2s' }} />
        <span className="w-2 h-2 rounded-full bg-primary/40 animate-pulse" style={{ animationDuration: '1.2s', animationDelay: '0.4s' }} />
      </div>
      <span className="text-body font-sans text-xs">{(teks || 'Menganalisis pertanyaan dan menyiapkan jawaban…').replace(/\bVanna(?: SDK)?\b/gi, 'AI')}</span>
    </div>
    {lambat && <p className="text-muted-soft leading-relaxed">Ini memakan waktu lebih lama dari biasanya. Anda bisa menunggu, atau menekan Berhenti lalu mencoba lagi.</p>}
    </div>
  );
}

const MessageBubble = memo(function MessageBubble({
  message, branchCode, onAsk, bolehPilih = false,
}) {
  const [showDebug, setShowDebug] = useState(false);
  if (message.role === 'user') {
    return (
      <motion.div
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2 }}
        className="flex justify-end py-1.5"
      >
        <div className="group max-w-[85%] sm:max-w-[75%] space-y-1">
          {/* Label tetap ada untuk pembaca layar; tidak lagi ditulis di tiap pesan. */}
          <span className="sr-only">Pertanyaan Anda</span>
          <div className="px-4 py-3 bg-surface-cream-strong text-ink rounded-lg text-sm leading-relaxed shadow-kartu border border-hairline font-sans">
            {message.text}
          </div>
          <JamPesan createdAt={message.createdAt} className="text-right pr-1" />
        </div>
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="group py-2 w-full space-y-1.5"
    >
      {/* Balasan asisten tanpa baris judul: tanpa ikon, nama, penanda "AI"/"Core Engine"
          (mesin selalu Vanna), maupun jam permanen. Label tetap ada untuk pembaca layar. */}
      <span className="sr-only">Jawaban asisten</span>

      {message.status === 'processing' ? (
        <div className="bg-canvas border border-hairline rounded-lg p-3 shadow-kartu max-w-sm">
          <ThinkingIndicator teks={message.tahap} />
        </div>
      ) : message.status === 'stopped' ? (
        <div role="status" className="flex max-w-2xl flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-hairline bg-surface-card px-4 py-3 text-xs text-body">
          <span>Jawaban dihentikan sebelum selesai.</span>
          {message.question && onAsk && (
            <button type="button" onClick={() => onAsk(message.question)}
              className="inline-flex min-h-8 items-center gap-1 rounded-md border border-hairline bg-canvas px-2.5 font-medium text-ink hover:bg-surface-soft transition-colors cursor-pointer">
              <RotateCcw size={11} aria-hidden="true" /><span>Tanya lagi</span>
            </button>
          )}
        </div>
      ) : message.status === 'error' ? (
        <div className="max-w-2xl bg-alert-50/80 border border-alert-200 rounded-lg px-4 py-3.5 shadow-kartu text-xs text-alert-900 leading-relaxed space-y-2">
          <div className="font-semibold flex items-center justify-between gap-1.5 text-danger-800">
            <span>{failureHeading(message.failure)}</span>
            {message.question && onAsk && (
              <button
                type="button"
                onClick={() => onAsk(message.question)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-alert-100 hover:bg-alert-200 text-alert-900 font-medium text-[11px] transition-colors cursor-pointer"
              >
                <RotateCcw size={11} />
                <span>Coba Lagi</span>
              </button>
            )}
          </div>
          <p>{message.text}</p>
          {message.failure?.audit_id && <p className="font-mono text-[10px] tabular-nums">Referensi pemeriksaan: #{message.failure.audit_id}</p>}
          {message.debugDetail && (
            <div className="pt-0.5">
              <button
                type="button"
                onClick={() => setShowDebug((v) => !v)}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-alert-900/80 hover:text-alert-900 underline underline-offset-2 cursor-pointer transition-colors"
              >
                {showDebug ? 'Sembunyikan Detail Teknis' : 'Detail Teknis'}
              </button>
              {showDebug && (
                <pre className="mt-1.5 overflow-x-auto rounded-md bg-alert-100/70 border border-alert-200 px-2.5 py-2 text-[10.5px] font-mono text-alert-900/90 whitespace-pre-wrap">
                  {JSON.stringify(message.debugDetail, null, 2)}
                </pre>
              )}
            </div>
          )}
        </div>
      ) : message.answer?.source === 'clarification' || message.answer?.status === 'clarification_needed' ? (
        <div className="w-full min-w-0">
          <ClarificationCard
            answer={message.answer}
            onAsk={onAsk}
          />
        </div>
      ) : (
        <div className="w-full min-w-0">
          {blokDariJawaban(message.answer) ? (
            <BlokJawaban
              answer={message.answer}
              question={message.question}
              branchCode={branchCode}
              createdAt={message.createdAt}
              onAsk={onAsk}
            />
          ) : (
            <>
              <AssistantAnswerCard
                answer={message.answer}
                question={message.question}
                branchCode={branchCode}
                createdAt={message.createdAt}
                onAsk={onAsk}
                onPilihKlarifikasi={bolehPilih ? onAsk : undefined}
              />
              <CatatanData temuan={message.answer?.temuan} />
            </>
          )}
        </div>
      )}
      {(message.status === 'error' || message.answer?.source === 'clarification') && <UsageSummary usage={message.usage || message.answer?.usage} />}
      <div className="flex items-center gap-3">
        <JamPesan createdAt={message.createdAt} />
        {message.status === 'done' && <SalinJawaban answer={message.answer} />}
      </div>
    </motion.div>
  );
});

/** Salin narasi jawaban (bukan data tabel). Tampil saat kursor di atas pesan, selalu tampil di layar sentuh. */
function SalinJawaban({ answer }) {
  const [tersalin, setTersalin] = useState(false);
  const teks = useMemo(() => teksJawaban(answer), [answer]);
  if (!teks || answer?.source === 'clarification' || answer?.status === 'clarification_needed') return null;
  const salin = () => {
    navigator.clipboard.writeText(teks).then(() => {
      setTersalin(true);
      setTimeout(() => setTersalin(false), 2000);
    }).catch(() => toast.error('Jawaban belum berhasil disalin.'));
  };
  return (
    <button type="button" onClick={salin} aria-label={tersalin ? 'Jawaban tersalin' : 'Salin teks jawaban'}
      className="inline-flex min-h-8 items-center gap-1 rounded px-1.5 text-[11px] text-muted opacity-0 transition-opacity duration-150 hover:text-ink focus-visible:opacity-100 focus-visible:ring-2 focus-visible:ring-primary/40 group-hover:opacity-100 group-focus-within:opacity-100 [@media(hover:none)]:opacity-100 cursor-pointer">
      {tersalin ? <Check size={12} aria-hidden="true" /> : <Copy size={12} aria-hidden="true" />}
      <span>{tersalin ? 'Tersalin' : 'Salin'}</span>
    </button>
  );
}

/** Jam pesan: tersembunyi, muncul saat kursor di atas pesan atau fokus papan ketik. */
function JamPesan({ createdAt, className = '' }) {
  const jam = jamPesan(createdAt);
  if (!jam) return null;
  return (
    <time
      dateTime={jam.iso}
      className={`block font-mono text-[10px] tabular-nums text-muted-soft opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100 [@media(hover:none)]:opacity-100 ${className}`}
    >
      {jam.teks}
    </time>
  );
}

export default MessageBubble;
