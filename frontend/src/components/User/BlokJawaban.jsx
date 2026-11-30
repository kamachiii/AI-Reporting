import BlokHasil from './blok/BlokHasil';
import BlokPerbandingan from './blok/BlokPerbandingan';
import { blokDariJawaban, ringkasanBermakna } from '../../utils/blokJawaban';

/**
 * Jawaban beberapa tabel: kalimat pembuka lalu tiap blok (hasil atau perbandingan) berurutan,
 * masing-masing dengan ringkasan, grafik dan tabelnya sendiri. Berlaku untuk jawaban beberapa
 * blok, perbandingan antar tahun, dan jawaban multi-domain.
 */
export default function BlokJawaban({ answer, question, branchCode }) {
  const blok = blokDariJawaban(answer) || [];
  const konteks = { branchCode, question: question || answer.question, queryId: answer.query_id, conversationId: answer.conversation_id };
  const pembuka = ringkasanBermakna(answer.ringkasan);
  return (
    <div className="space-y-4">
      {pembuka && <p className="text-sm text-body text-pretty">{pembuka}</p>}
      {blok.map((b) => (b.type === 'comparison'
        ? <BlokPerbandingan key={b.id} blok={b} konteks={konteks} />
        : <BlokHasil key={b.id} blok={{ ...b, ringkasan: ringkasanBermakna(b.ringkasan) }} konteks={konteks} />))}
    </div>
  );
}
