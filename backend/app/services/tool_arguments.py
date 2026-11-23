"""Inspect official SDK decoder envelopes without repairing model arguments.

Vanna wraps invalid JSON as _raw, and non-object JSON as value. These are
transport failures, not evidence that the model omitted a SQL statement. Never
extract, close, move or execute fields from the raw text.
"""
import json


def argument_audit(issue):
    """A small allowlist, never raw arguments or decoder exception strings."""
    if not isinstance(issue,dict) or issue.get('code') not in {'invalid_json','object_required','undecoded_envelope'}:return {}
    result={'code':issue['code']}
    for key in ('position','length'):
        value=issue.get(key)
        if type(value) is int and value>=0:result[key]=value
        elif key=='position' and key in issue and value is None:result[key]=None
    if issue.get('reason')=='nesting_too_deep':result['reason']=issue['reason']
    return result


def argument_issue(arguments):
    if not isinstance(arguments,dict):return {'code':'object_required'}
    if set(arguments)=={'value'} and not isinstance(arguments['value'],dict):
        return {'code':'object_required'}
    if set(arguments)!={'_raw'}:return None
    raw=arguments['_raw']
    if not isinstance(raw,str):return {'code':'object_required'}
    try:value=json.loads(raw)
    except json.JSONDecodeError as error:
        return {'code':'invalid_json','position':error.pos,'length':len(raw)}
    except RecursionError:
        return {'code':'invalid_json','position':None,'length':len(raw),'reason':'nesting_too_deep'}
    return {'code':'object_required' if not isinstance(value,dict) else 'undecoded_envelope'}


def argument_feedback(name,issue):
    if issue.get('code')=='invalid_json':
        location=(f"posisi {issue['position']} dari {issue['length']} karakter"
                  if isinstance(issue.get('position'),int) else 'struktur JSON terlalu dalam')
        reason=f'Argumen tool bukan JSON lengkap/valid ({location}). '
    else:reason='Argumen tool belum berupa satu objek JSON sesuai schema. '
    if name=='run_sql':
        guidance=('Kirim ulang satu objek lengkap: sql dan result_role berada di tingkat teratas, '
            'sejajar dengan request_interpretation yang opsional. Tutup seluruh objek/daftar JSON. '
            'Pertahankan SQL yang Anda susun, jangan menggantinya karena kesalahan format. '
            'Jika konteks tidak berubah, request_interpretation boleh dihilangkan; '
            'jangan menyalin ulang definisi yang sudah tersimpan.')
    elif name=='respond_to_conversation':
        guidance=('Kirim satu objek JSON lengkap. Untuk memilih hasil, gunakan kind data_answer, '
            'result_id dari hasil milik permintaan ini, dan answer opsional; '
            'jangan mengirim request_interpretation pada data_answer.')
    else:guidance='Kirim ulang satu objek JSON lengkap memakai field yang tercantum pada schema tool. '
    return reason+'Panggilan ini belum menjalankan tool. '+guidance


# --- Ringkasan penolakan validasi untuk audit (tanpa nilai argumen) ---------
import re as _re

_VALIDATOR_CODES = (
    ('Kind data_answer wajib memilih result_id', 'data_answer_requires_result_id'),
    ('answer hanya untuk kind data_answer', 'answer_only_for_data_answer'),
    ('supporting_answers hanya untuk kind data_answer', 'supporting_only_for_data_answer'),
    ('Pertanyaan spesifik hanya untuk klarifikasi', 'clarification_fields_only_for_clarification'),
    ('Pemahaman permintaan hanya dipakai pada klarifikasi', 'interpretation_only_for_clarification'),
    ('Klarifikasi spesifik wajib menyebut informasi', 'clarification_requires_missing_information'),
    ('Penolakan harus menyebut kategori alasan', 'refusal_requires_reason'),
)
_FIELD_RE = _re.compile(r'^([A-Za-z_]\w*(?:\.(?:[A-Za-z_]\w*|\d+))*)\s*\n\s*[^\n]*\[type=([a-z_]+),', _re.M)
_NAMA_RE = _re.compile(r'^[A-Za-z_]\w{0,59}$')
_KINDS = {'greeting', 'thanks', 'help', 'clarification', 'refusal', 'failure_explanation', 'data_answer'}


def validation_summary(error, arguments) -> dict:
    """Field/aturan yang dilanggar + nama field terkirim; nilai TIDAK disimpan.

    Teks galat pydantic memuat input_value (isi argumen model), jadi hanya pola
    path+type dan kode aturan validator milik aplikasi yang diambil.
    """
    teks = str(error or '')
    hasil: dict = {}
    fields = [{'path': path[:80], 'type': kind[:40]} for path, kind in _FIELD_RE.findall(teks)][:12]
    if fields:
        hasil['fields'] = fields
    rules = [code for marker, code in _VALIDATOR_CODES if marker in teks]
    if rules:
        hasil['rules'] = rules
    elif 'Value error' in teks and not fields:
        hasil['rules'] = ['value_error_other']
    if isinstance(arguments, dict):
        keys = sorted(k for k in arguments if isinstance(k, str) and _NAMA_RE.match(k))[:20]
        hasil['sent_keys'] = keys
        if arguments.get('kind') in _KINDS:
            hasil['kind'] = arguments['kind']
    return hasil


def validation_audit(summary) -> dict:
    """Allowlist ulang saat disimpan ke audit (pertahanan berlapis)."""
    if not isinstance(summary, dict):
        return {}
    hasil: dict = {}
    fields = [{'path': str(f.get('path'))[:80], 'type': str(f.get('type'))[:40]}
              for f in summary.get('fields') or [] if isinstance(f, dict)
              and isinstance(f.get('path'), str) and _re.fullmatch(r'[\w.]{1,80}', f['path'])
              and isinstance(f.get('type'), str) and _re.fullmatch(r'[a-z_]{1,40}', f['type'])][:12]
    if fields:
        hasil['fields'] = fields
    allowed_rules = {code for _, code in _VALIDATOR_CODES} | {'value_error_other'}
    rules = [r for r in summary.get('rules') or [] if r in allowed_rules]
    if rules:
        hasil['rules'] = rules
    keys = [k for k in summary.get('sent_keys') or [] if isinstance(k, str) and _NAMA_RE.match(k)][:20]
    if 'sent_keys' in summary:
        hasil['sent_keys'] = keys
    if summary.get('kind') in _KINDS:
        hasil['kind'] = summary['kind']
    return hasil
