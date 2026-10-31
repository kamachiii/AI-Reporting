"""Input ambiguity for alternative vehicle-model mappings, without inspecting SQL."""
import re
from copy import deepcopy


def explicit_model_source(question, *, pending=False):
    text=(question or '').strip().casefold()
    choices=set()
    for clause in re.split(r'[.!?;\n]', text):
        if re.search(r'\b(?:jangan|bukan|tanpa|atau)\b',clause):
            continue
        directive=bool(re.search(r'\b(?:pakai|gunakan|berdasarkan|ambil|pilih|mengikuti)\b',clause))
        if not directive and not pending:
            continue
        if re.search(r'\b(?:pesanan(?:\s+transaksi)?|spk|untt_pesanankendaraan)\b',clause):
            choices.add('order')
        if re.search(r'\b(?:master\s+(?:stok\s+)?kendaraan|stok\s+kendaraan|data\s+kendaraan|untt_datakendaraan)\b',clause):
            choices.add('vehicle')
    return next(iter(choices)) if len(choices)==1 else None


def confirmed_model_source(spec, question, pending=None):
    result=deepcopy(spec or {})
    is_pending=(pending or {}).get('slot')=='domains.penjualan.model_source'
    choice=explicit_model_source(question,pending=is_pending)
    reply=(question or '').strip().casefold().rstrip('.)')
    if not choice and is_pending and reply in {'a','b','1','2'}:
        options=(pending or {}).get('options') or []
        index={'a':0,'1':0,'b':1,'2':1}[reply]
        if len(options)==2:
            resolved=[explicit_model_source(label,pending=True) for label in options]
            if set(resolved)=={'order','vehicle'}:choice=resolved[index]
        elif reply in {'a','b'}:
            # Older histories may store only a question. A letter is usable
            # only when that exact letter has an explicit, unambiguous label.
            text=(pending or {}).get('question') or ''
            markers=list(re.finditer(r'\(([ab])\)\s*',text,re.I))
            resolved={}
            for i,marker in enumerate(markers):
                label=text[marker.end():markers[i+1].start() if i+1<len(markers) else len(text)]
                label=re.sub(r'[,;\s]*atau\s*$','',label,flags=re.I)
                resolved[marker[1].casefold()]=explicit_model_source(label,pending=True)
            if set(resolved.values())=={'order','vehicle'}:choice=resolved.get(reply)
    domain=result.get('domains',{}).get('penjualan')
    if choice and domain is not None:
        domain.update(model_source=choice,model_source_origin='user',model_source_evidence=question)
    return result


def model_source_choice_error(spec, question, runtime_kb):
    if not isinstance(runtime_kb,list):return None
    domain=(spec or {}).get('domains',{}).get('penjualan')
    # "For all models" on an annual total needs no model mapping or JOIN.
    # Only a requested model/type dimension requires choosing this mapping.
    if domain is None or 'model' not in ((spec or {}).get('dimensions') or []):return None
    hint=next((i for i in runtime_kb if i.get('id')=='definition:vehicle_model'),{})
    candidates=hint.get('model_source_candidates') or []
    if len(candidates)<2:return None
    if explicit_model_source(question):return None
    if domain.get('model_source_origin')=='user' and domain.get('model_source') in {c['key'] for c in candidates}:
        return None
    # Only an explicit, reviewed KB choice is a default. An application's
    # physical-schema hint or an AI citation cannot approve a business mapping.
    for item in runtime_kb:
        review=item.get('kb_review') or {}
        choice=review.get('model_source')
        candidate=next((c for c in candidates if c['key']==choice),None)
        if (review.get('business_authority_approved') is True and candidate
                and candidate['table'] in (item.get('tabel') or [])):
            return None
    labels='; '.join(c['label'] for c in candidates)
    return ('Sumber tipe/model penjualan belum dipilih: '+labels+'. '
        'Keduanya hanya kandidat fisik, bukan definisi resmi yang disahkan. '
        'Gunakan respond_to_conversation kind clarification dengan clarification_slot '
        'domains.penjualan.model_source. Susun satu pertanyaan spesifik untuk memilih '
        'tipe dari pesanan transaksi atau master stok kendaraan. Jangan menjalankan '
        'JOIN atau memilih MIN/MAX/any untuk menebak pilihan. Simpan jawaban pada '
        'request_interpretation.domain_updates.penjualan.model_source: order atau vehicle. '
        'Pilihan pengguna berlaku pada percakapan ini dan tidak mengesahkan KB seluruh cabang.')
