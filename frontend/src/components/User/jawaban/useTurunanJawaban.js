// Data turunan kartu jawaban asisten, dihitung dari `answer`; tidak memanggil backend. Dipakai AssistantAnswerCard.
// Mengembalikan: partialView (catatan dan narasi jawaban parsial), blok (hasil yang ditampilkan, bentuk blok),
// incompleteAnswer (data ada tetapi jawaban AI belum selesai).
import { useMemo } from 'react';
import { validatedTabs } from '../../../utils/validatedTabs';
import { incompleteCurrentAnswer } from '../../../utils/answerCompletion';
import { partialAnswerPresentation } from '../../../utils/partialPresentation';
import { blokTunggal } from '../../../utils/blokJawaban';
import { pilihTabAktif } from '../../../utils/kartuJawaban';

export default function useTurunanJawaban(answer) {
  // Hasil kosong yang terverifikasi tetap menjaga domain dan periode yang diminta.
  const validTabs = useMemo(() => validatedTabs(answer), [answer]);
  const partialView = useMemo(() => partialAnswerPresentation(answer), [answer]);
  const currentTab = useMemo(() => pilihTabAktif({ validTabs, answer }), [validTabs, answer]);
  const blok = useMemo(() => blokTunggal(answer, currentTab), [answer, currentTab]);
  const incompleteAnswer = incompleteCurrentAnswer(currentTab);
  return { partialView, blok, incompleteAnswer };
}
