import BlokHasil from './blok/BlokHasil';
import BlokPerbandingan from './blok/BlokPerbandingan';
import BlokTemuan from './blok/BlokTemuan';
import BlokDugaan from './blok/BlokDugaan';
import { barisDisorot, blokDariJawaban, pecahRingkasan, ringkasanBermakna } from '../../utils/blokJawaban';

/**
 * Jawaban beberapa tabel: kalimat pembuka lalu tiap blok (hasil atau perbandingan) berurutan,
 * masing-masing dengan ringkasan, grafik dan tabelnya sendiri. Berlaku untuk jawaban beberapa
 * blok, perbandingan antar tahun, dan jawaban multi-domain.
 */
export default function BlokJawaban({ answer, question, branchCode }) {
  const blok = blokDariJawaban(answer) || [];
  const konteks = { branchCode, question: question || answer.question, queryId: answer.query_id, conversationId: answer.conversation_id };
  const pembuka = pecahRingkasan(ringkasanBermakna(answer.ringkasan));
  const disorot = barisDisorot(blok);
  return (
    <div className="space-y-4">
      {pembuka.butir.length ? (
        <div className="text-sm text-body text-pretty">
          {pembuka.kepala && <p>{pembuka.kepala}</p>}
          <ul className="mt-1 list-disc space-y-1 pl-5 marker:text-muted">
            {pembuka.butir.map((butir) => <li key={butir}>{butir}</li>)}
          </ul>
        </div>
      ) : pembuka.kepala && <p className="text-sm text-body text-pretty">{pembuka.kepala}</p>}
      {blok.map((b) => {
        if (b.type === 'comparison') return <BlokPerbandingan key={b.id} blok={b} konteks={konteks} />;
        if (b.type === 'finding') return <BlokTemuan key={b.id} blok={b} />;
        if (b.type === 'hypothesis') return <BlokDugaan key={b.id} blok={b} />;
        return <BlokHasil key={b.id} blok={{ ...b, ringkasan: ringkasanBermakna(b.ringkasan) }} konteks={konteks} disorot={disorot[b.id]} />;
      })}
    </div>
  );
}
