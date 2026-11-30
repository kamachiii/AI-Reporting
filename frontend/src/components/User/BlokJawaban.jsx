import AssistantAnswerCard from './AssistantAnswerCard';
import { blokSebagaiJawaban, labelJenisBlok } from '../../utils/blokJawaban';

/**
 * Jawaban beberapa blok: ringkasan pembuka, lalu tiap blok (hasil atau perbandingan) berurutan
 * dengan ringkasan, tabel dan grafiknya sendiri. Setiap tabel/grafik memakai kartu jawaban biasa.
 */
export default function BlokJawaban({ answer, question, branchCode, createdAt, onAsk }) {
  return (
    <div className="space-y-6">
      {answer.ringkasan && <p className="text-sm text-ink text-pretty">{answer.ringkasan}</p>}
      {answer.blocks.map((blok) => (
        <section key={blok.id} aria-labelledby={`blok-${blok.id}`} className="space-y-2">
          <h3 id={`blok-${blok.id}`} className="flex items-baseline gap-2 font-serif text-base text-ink">
            <span className="font-mono text-[10px] uppercase tracking-wider text-muted">{labelJenisBlok(blok)}</span>
            {blok.title}
          </h3>
          <AssistantAnswerCard
            answer={blokSebagaiJawaban(blok, answer)}
            question={question}
            branchCode={branchCode}
            createdAt={createdAt}
            onAsk={onAsk}
          />
        </section>
      ))}
    </div>
  );
}
