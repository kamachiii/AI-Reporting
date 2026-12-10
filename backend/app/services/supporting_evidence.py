"""Explicit supporting observations, never a shared pool of main-answer numbers."""
from copy import deepcopy
import re
from pydantic import BaseModel, ConfigDict, Field


class SupportingAnswer(BaseModel):
    model_config=ConfigDict(extra='forbid')
    result_id:str=Field(min_length=3,max_length=100)
    answer:str=Field(min_length=1,max_length=1200,
        description='Penjelasan hasil supporting ini saja, bukan pengganti hasil utama.')


def validate_supporting_answers(claims, available, *, question=''):
    """References are provided by the owned invocation/context, never the model."""
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    if len(claims)>8:raise ValueError('Pakai paling banyak 8 rujukan pemeriksaan pendukung.')
    output=[];seen=set()
    for raw in claims:
        claim=SupportingAnswer.model_validate(raw)
        reference=claim.result_id
        matched=[item for item in available if item.get('result_id')==reference
                 and item.get('result_role')=='supporting']
        if reference in seen or len(matched)!=1:
            raise ValueError(f'Rujukan supporting {reference} tidak unik atau tidak tersedia pada hasil milik permintaan/tab ini.')
        seen.add(reference);evidence=matched[0]
        if reference in claim.answer or re.search(r'\b(?:result_id|result_role|row_count|supporting_results)\b',claim.answer):
            raise ValueError(f'Penjelasan supporting {reference} harus memakai bahasa pengguna, tanpa ID atau field internal.')
        if not evidence.get('sql') or not evidence.get('columns'):
            raise ValueError(f'Rujukan supporting {reference} belum mempunyai bukti sumber.')
        proof={}
        _ringkasan_vanna_sdk_aman(question,claim.answer,evidence.get('rows') or [],evidence.get('row_count',0),
            columns=evidence['columns'],sql=evidence['sql'],diagnostics=proof,_evidence_only=True)
        if proof.get('decision')!='accepted':
            raise ValueError(f'Angka penjelasan supporting {reference} belum sesuai bukti sumber '
                f"({proof.get('reason')}); row_count={evidence.get('row_count')}, "
                f"nilai metrik={proof.get('metric_values')}. Bedakan baris hasil, COUNT nol, NULL dan nilai transaksi. "
                'Perbaiki penjelasan dari hasil yang sudah tersedia; jangan menjalankan ulang SQL hanya untuk memilih rujukan.')
        output.append({**deepcopy(evidence),'answer':claim.answer,'validation':proof})
    return output


MAKS_TOLAK_PENDUKUNG = 1


def validasi_pendukung_terbatas(claims, available, timing, *, question=''):
    """Validasi penjelasan pendukung dengan batas putaran perbaikan.

    Penjelasan pendukung bersifat tambahan; jawaban utama divalidasi terpisah. Setelah MAKS_TOLAK_PENDUKUNG
    tolakan, penjelasan yang masih tidak terbukti dibuang (tidak ditampilkan) alih-alih ditolak lagi: LCL_CH_02 #98
    (run #1110/#1126) menghabiskan 3-4 panggilan AI hanya untuk penjelasan tambahan padahal jawabannya sudah benar.
    Teks yang ditolak disimpan pendek di `_teks_ditolak` untuk audit (sebelumnya hanya alasannya).
    """
    try:
        return validate_supporting_answers(claims, available, question=question)
    except ValueError:
        if timing.get('supporting_rejections', 0) >= MAKS_TOLAK_PENDUKUNG:
            timing['supporting_dropped'] = timing.get('supporting_dropped', 0) + 1
            return []
        timing['supporting_rejections'] = timing.get('supporting_rejections', 0) + 1
        timing['_teks_ditolak'] = [str(c.get('answer', '') if isinstance(c, dict) else getattr(c, 'answer', ''))[:300]
                                   for c in claims[:8]]
        raise


def append_supporting_answers(message, claims):
    if not claims:return message
    return message+'\n\n**Pemeriksaan tambahan:**\n'+'\n'.join('- '+claim['answer'] for claim in claims)


def attach_supporting_context(response, by_tab):
    """Persist private evidence with its owned result; HTTP strips result_context."""
    if not any(by_tab.values()):return
    from app.services.previous_result_context import previous_result_context
    context=previous_result_context(response)
    if not context:return
    for tab in context['tabs']:
        snapshots=by_tab.get(tab['id'],[])
        if snapshots:tab['supporting_results']=deepcopy(snapshots)
    response['result_context']=context
