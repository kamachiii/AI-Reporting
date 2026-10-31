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
