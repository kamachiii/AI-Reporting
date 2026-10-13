"""Failure identities from verdicts/exceptions; never infer from UI text/status."""
import asyncpg
import re

def redact(value):
    if isinstance(value,dict):
        return {k:('[REDACTED]' if str(k).lower() in {'password','api_key','access_token','refresh_token','authorization'} else redact(v)) for k,v in value.items()}
    if isinstance(value,list):return [redact(v) for v in value]
    if isinstance(value,str):
        return re.sub(
            r'''(?i)\b(password|api[_-]?key|access[_-]?token|refresh[_-]?token|authorization)\s*[:=]\s*(?:"[^"]*"|'[^']*'|(?:Bearer|Basic)\s+[^\s,;}]+|[^\s,;}]+)''',
            r'\1=[REDACTED]',value)
    return value

MESSAGES = {
    'access_denied':'Permintaan membutuhkan data yang tidak diizinkan untuk akun Anda.',
    'query_cost_exceeded':'Permintaan belum dijalankan karena estimasi beban query melebihi batas server.',
    'query_rows_estimate_exceeded':'Permintaan belum dijalankan karena estimasi jumlah baris melebihi batas server.',
    'query_row_limit_exceeded':'Query yang dibuat AI melewati batas jumlah baris yang diizinkan untuk tampilan ini.',
    'query_complexity_exceeded':'Permintaan belum dijalankan karena struktur query melewati batas pemeriksaan aplikasi.',
    'query_timeout':'Query dihentikan karena melewati batas waktu eksekusi.',
    'query_cancelled':'Eksekusi query dibatalkan.',
    'sql_invalid':'Query yang dibuat AI tidak dapat dijalankan karena kesalahan SQL.',
    'schema_reference_unresolved':'Rujukan tabel atau kolom pada query AI belum dapat dicocokkan dengan skema yang tersedia.',
    'sql_parser_unsupported':'Pemeriksaan aplikasi belum dapat memproses bentuk query yang dibuat AI.',
    'preflight_unavailable':'Pemeriksaan awal database belum dapat diselesaikan. Query belum dijalankan sebagai laporan.',
    'provider_failure':'Layanan AI gagal memproses permintaan.',
    'request_timeout':'Permintaan dihentikan karena melewati batas waktu pemrosesan keseluruhan.',
    'request_cancelled':'Permintaan dibatalkan karena koneksi terputus atau proses dibatalkan.',
    'cleanup_failed':'Pembatalan diminta, tetapi pembersihan resource belum berhasil dikonfirmasi. Minta admin memeriksa proses ini.',
    'partial_result':'Sebagian laporan berhasil, tetapi permintaan belum terjawab lengkap.',
    'generation_failure':'AI belum berhasil menyelesaikan jawaban untuk permintaan ini.',
    'query_check_failed':'Pemeriksaan query belum berhasil. Alasan rinci belum tersedia pada catatan ini.',
    'application_failure':'Permintaan gagal diproses karena kendala aplikasi.',
}

def failure(code,stage,component,*,sql_executed=None,audit_id=None,admin_detail=None,**extra):
    assert code in MESSAGES
    return {'version':1,'code':code,'stage':stage,'component':component,
            'sql_executed':sql_executed,'safe_reason':MESSAGES[code],
            **({'audit_id':audit_id} if type(audit_id) is int else {}),
            **({'admin_detail':redact(admin_detail)} if admin_detail else {}),**extra}

def public_failure(value,*,admin=False):
    """Explicit allowlist, including nested fanout failures; no raw SQL/errors."""
    if not isinstance(value,dict) or value.get('code') not in MESSAGES:return None
    clean={k:value[k] for k in ('version','code','stage','component','sql_executed','audit_id','cleanup_completed','cancelled') if k in value}
    clean['safe_reason']=MESSAGES[value['code']]
    if isinstance(value.get('parts'),list):
        clean['parts']=[{'id':p.get('id'),'title':p.get('title'),'failure':public_failure(p.get('failure'),admin=admin)} for p in value['parts'] if isinstance(p,dict)]
    if admin and isinstance(value.get('admin_detail'),dict):clean['admin_detail']=redact(value['admin_detail'])
    return clean

def http_status(value,default):
    return {'query_timeout':504,'request_timeout':504,'provider_failure':503,
            'cleanup_failed':500}.get((value or {}).get('code'),default)

def from_verdict(verdict):
    if isinstance(verdict.get('failure'),dict):return verdict['failure']
    # Legacy verdict: absence of identity is not proof of security/timeout.
    return failure('query_check_failed','application_check','sql_guard',sql_executed=False,
        admin_detail={'gate':verdict.get('gate'),'reason':verdict.get('reason'),'detail':verdict.get('detail')})

def from_postgres(exc,*,stage='execution',sql_executed=False,cleanup_completed=None):
    state=getattr(exc,'sqlstate',None)
    code='preflight_unavailable' if stage=='preflight' else 'application_failure'
    if state=='42501':code='access_denied'
    elif state and (state.startswith('42') or state.startswith('22') or state.startswith('0A')):code='sql_invalid'
    elif state=='57014':
        # Native PostgreSQL reason distinguishes statement timeout from external
        # cancellation. Do not search a generic application error string.
        code='query_timeout' if sql_executed and getattr(exc,'message',None)=='canceling statement due to statement timeout' else 'query_cancelled' if sql_executed else 'preflight_unavailable'
    detail={'exception_type':type(exc).__name__,'sqlstate':state}
    if isinstance(exc,asyncpg.PostgresError):
        for key in ('message','table_name','column_name','constraint_name'):
            if getattr(exc,key,None):detail[key]=getattr(exc,key)
    return failure(code,stage,'postgresql',sql_executed=sql_executed,admin_detail=detail,
                   **({'cleanup_completed':cleanup_completed} if cleanup_completed is not None else {}))

def from_exception(exc,*,code=None,sql_executed=None):
    stored=getattr(exc,'failure_info',None)
    if isinstance(stored,dict) and stored.get('code') in MESSAGES:return stored
    verdict=getattr(exc,'verification_failure',None) or getattr(exc,'verdict',None)
    if isinstance(verdict,dict):return from_verdict(verdict)
    if isinstance(exc,asyncpg.PostgresError):return from_postgres(exc,sql_executed=sql_executed)
    from app.services.chat_deadline import ChatRequestTimeout,ChatClientDisconnected,ChatCleanupError
    if isinstance(exc,ChatRequestTimeout):code='request_timeout'
    elif isinstance(exc,ChatClientDisconnected):code='request_cancelled'
    elif isinstance(exc,ChatCleanupError):code='cleanup_failed'
    elif isinstance(exc,PermissionError):code='access_denied'
    code=code or 'application_failure'
    stage='cleanup' if code=='cleanup_failed' else 'request' if code.startswith('request_') else 'provider' if code=='provider_failure' else 'generation' if code=='generation_failure' else 'application'
    return failure(code,stage,'chat' if stage=='request' else stage,sql_executed=sql_executed,
                   admin_detail={'exception_type':type(exc).__name__})
