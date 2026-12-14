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
    'database_tls_failed':'Koneksi database gagal memenuhi pengaturan TLS atau verifikasi sertifikat. Minta admin memeriksa TLS sumber.',
    'token_quota_exhausted':'Batas token tenant untuk siklus berjalan telah habis. Hubungi admin atau tunggu periode berikutnya.',
    'usd_quota_exhausted':'Batas estimasi USD tenant untuk siklus berjalan telah habis. Hubungi admin atau tunggu periode berikutnya.',
    'monthly_usd_quota_exhausted':'Anggaran estimasi USD bulanan tenant habis. Hubungi admin atau tunggu periode berikutnya.',
    'token_quota_reservation_insufficient':'Sisa kuota token belum cukup untuk mengamankan panggilan AI berikutnya.',
    'usd_quota_reservation_insufficient':'Sisa anggaran estimasi USD belum cukup untuk mengamankan panggilan AI berikutnya.',
    'monthly_usd_quota_reservation_insufficient':'Sisa anggaran estimasi USD bulanan belum cukup untuk mengamankan panggilan AI berikutnya.',
    'usd_quota_unverifiable':'Kuota estimasi USD tidak dapat dipastikan dari pemakaian yang tercatat.',
    'usd_quota_pricing_unavailable':'Panggilan AI dihentikan karena harga USD model belum dapat dipastikan.',
    'quota_configuration_unavailable':'Konfigurasi kuota tenant tidak tersedia; panggilan AI dihentikan.',
    'ai_subscription_scheduled':'Layanan AI tenant belum aktif karena masa berlangganan belum dimulai.',
    'ai_subscription_expired':'Layanan AI tenant tidak tersedia karena masa berlangganan telah berakhir.',
    'ai_subscription_suspended':'Layanan AI tenant sedang dinonaktifkan oleh admin.',
    'access_denied':'Permintaan membutuhkan data yang tidak diizinkan untuk akun Anda.',
    'role_scope_unavailable':'Izin role belum dapat diverifikasi. Permintaan dihentikan dan admin diberi catatan.',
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
    'source_schema_stale':'Skema sumber data cabang ini perlu disegarkan setelah koneksi databasenya diubah. Permintaan belum dikirim ke AI. Hubungi admin untuk menjalankan refresh skema.',
    'application_failure':'Permintaan gagal diproses karena kendala aplikasi.',
}

CAUSE_MESSAGES = {
    ('application_failure', 'result_metadata_unavailable'):
        'Aplikasi gagal membaca informasi kolom hasil. Hasil belum dapat ditampilkan; '
        'kondisi data belum dapat disimpulkan.',
    ('generation_failure', 'invalid_tool_arguments'):
        'AI belum mengirim argumen tool yang valid. Query belum diperiksa atau dijalankan untuk permintaan ini.',
    ('generation_failure', 'answer_result_not_selected'):
        'AI menjalankan query, tetapi belum memilih hasil utama untuk jawaban ini. '
        'Hasil pendukung tidak ditampilkan sebagai pengganti laporan.',
    ('partial_result', 'supporting_query_failed'):
        'Hasil utama tersedia, tetapi pemeriksaan pendukung gagal. Permintaan belum selesai seluruhnya.',
    ('partial_result', 'narrative_incomplete'):
        'Data berhasil diambil, tetapi AI gagal menyelesaikan jawaban. '
        'Hasil utama dari permintaan ini ditampilkan; jawaban belum selesai.',
    ('partial_result', 'step_limit_reached'):
        'Hasil yang tervalidasi sudah ditampilkan, tetapi AI berhenti sebelum '
        'menyelesaikan seluruh pemeriksaan. Jawaban ini belum lengkap; '
        'sempitkan pertanyaannya atau minta rincian satu bagian saja.',
    ('access_denied', 'table_outside_schema'):
        'Data yang diminta berada di luar skema yang tersedia untuk akun ini: tabelnya tidak '
        'diizinkan atau tidak ada pada skema efektif. Tidak ada angka yang ditampilkan. '
        'Hubungi admin bila data ini seharusnya dapat diakses.',
    ('sql_invalid', 'invalid_value_conversion'):
        'Query gagal karena nilai pada data tidak dapat dikonversi ke tipe yang diminta. '
        'Periksa konversi tipe pada query; hasil kegagalan ini bukan bukti data kosong atau nilai nol.',
}


def safe_reason(code, cause=None):
    if not isinstance(cause,str):cause=None
    return CAUSE_MESSAGES.get((code, cause), MESSAGES[code])


def stops_sql_repair(identity):
    """Data, application and cleanup faults must not cause substitute SQL.

    This uses the recorded driver failure only. It does not inspect SQL meaning,
    metrical contracts, provider text, or reject equivalent SQL structures.
    """
    return isinstance(identity,dict) and (identity.get('code') in {'cleanup_failed','application_failure'} or
        identity.get('code')=='sql_invalid' and identity.get('cause')=='invalid_value_conversion')

def failure(code,stage,component,*,sql_executed=None,audit_id=None,admin_detail=None,**extra):
    assert code in MESSAGES
    return {'version':1,'code':code,'stage':stage,'component':component,
            'sql_executed':sql_executed,'safe_reason':safe_reason(code,extra.get('cause')),
            **({'audit_id':audit_id} if type(audit_id) is int else {}),
            **({'admin_detail':redact(admin_detail)} if admin_detail else {}),**extra}

def public_failure(value,*,admin=False):
    """Explicit allowlist, including nested fanout failures; no raw SQL/errors."""
    if not isinstance(value,dict) or value.get('code') not in MESSAGES:return None
    clean={k:value[k] for k in ('version','code','stage','component','sql_executed','audit_id','cleanup_completed','cancelled') if k in value}
    cause=value.get('cause')
    if isinstance(cause,str) and (value['code'],cause) in CAUSE_MESSAGES:
        clean['cause']=cause
    clean['safe_reason']=safe_reason(value['code'],clean.get('cause'))
    if isinstance(value.get('parts'),list):
        clean['parts']=[{'id':p.get('id'),'title':p.get('title'),'failure':public_failure(p.get('failure'),admin=admin)} for p in value['parts'] if isinstance(p,dict)]
    if admin and isinstance(value.get('admin_detail'),dict):clean['admin_detail']=redact(value['admin_detail'])
    return clean


def failure_explanation_message(value):
    """Explain recorded parts using safe identities, never driver/provider text."""
    clean=public_failure(value)
    if clean is None:
        return redact(value.get('safe_reason')) if isinstance(value,dict) and value.get('safe_reason') else 'Bukti rinci kegagalan belum tersedia.'
    messages=[clean['safe_reason']]
    def describe(parts,path='',depth=0):
        for part in parts[:8]:
            detail=part.get('failure')
            if not detail:continue
            label=path+redact(str(part.get('title') or 'Bagian laporan')[:160])
            before=len(messages)
            if detail.get('parts') and depth<3:describe(detail['parts'],label+' / ',depth+1)
            if len(messages)==before:
                sentence=label+': '+detail['safe_reason']
                if sentence not in messages:messages.append(sentence)
    describe(clean.get('parts') or [])
    return ' '.join(messages)

def http_status(value,default):
    return {'token_quota_exhausted':429,'usd_quota_exhausted':429,'monthly_usd_quota_exhausted':429,
            'token_quota_reservation_insufficient':429,'usd_quota_reservation_insufficient':429,
            'monthly_usd_quota_reservation_insufficient':429,'usd_quota_unverifiable':429,
            'usd_quota_pricing_unavailable':429,'quota_configuration_unavailable':503,
            'ai_subscription_scheduled':403,'ai_subscription_expired':403,'ai_subscription_suspended':403,
            'query_timeout':504,'request_timeout':504,'provider_failure':503,'sql_invalid':422,
            'role_scope_unavailable':503,'source_schema_stale':503,'cleanup_failed':500}.get((value or {}).get('code'),default)

def galat_skema_usang(alasan):
    """Galat konfigurasi sumber: snapshot skema rusak atau usang (koneksi diubah tanpa refresh skema).

    Tetap SqlGuardError agar penanganan lama menangkapnya, tetapi identitasnya sendiri sejak dilempar,
    bukan 'pemeriksaan query gagal'. Penyebab hanya untuk admin; pengguna menerima pesan aman.
    """
    from app.services.sql_guard import SqlGuardError
    galat=SqlGuardError(alasan)
    galat.failure_info=failure('source_schema_stale','application','source_schema',sql_executed=False,
        admin_detail={'reason':alasan})
    return galat

def from_verdict(verdict):
    if isinstance(verdict.get('failure'),dict):return verdict['failure']
    # Legacy verdict: absence of identity is not proof of security/timeout.
    return failure('query_check_failed','application_check','sql_guard',sql_executed=False,
        admin_detail={'gate':verdict.get('gate'),'reason':verdict.get('reason'),'detail':verdict.get('detail')})

def _stored_tenant_failure(exc,*,stage,sql_executed,cleanup_completed):
    stored=getattr(exc,'failure_info',None)
    if isinstance(stored,dict) and stored.get('code') in MESSAGES:
        cleanup_failed=stored['code']=='cleanup_failed'
        return {**stored,'stage':stored.get('stage','cleanup') if cleanup_failed else stage,
                'sql_executed':sql_executed,
                **({'cleanup_completed':False if cleanup_failed else cleanup_completed}
                   if cleanup_completed is not None else {})}
    return None


def _application_tenant_failure(exc,*,stage,sql_executed,cleanup_completed):
    from app.services.database_source import current_source
    return failure('preflight_unavailable' if stage=='preflight' else 'application_failure',stage,'application',
        sql_executed=sql_executed,
        admin_detail={'exception_type':type(exc).__name__,'source_engine':current_source().db_engine},
        **({'cause':'result_metadata_unavailable'} if stage=='result_metadata' else {}),
        **({'cleanup_completed':cleanup_completed} if cleanup_completed is not None else {}))


def from_tenant_exception(exc,*,stage='execution',sql_executed=False,cleanup_completed=None):
    """Native identity needs driver evidence, not an assumed PostgreSQL source."""
    options={'stage':stage,'sql_executed':sql_executed,'cleanup_completed':cleanup_completed}
    stored=_stored_tenant_failure(exc,**options)
    if stored is not None:return stored
    if isinstance(exc,asyncpg.PostgresError):return from_postgres(exc,**options)
    return _application_tenant_failure(exc,**options)


def from_postgres(exc,*,stage='execution',sql_executed: bool | None=False,cleanup_completed=None):
    options={'stage':stage,'sql_executed':sql_executed,'cleanup_completed':cleanup_completed}
    stored=_stored_tenant_failure(exc,**options)
    if stored is not None:return stored
    # Keep the legacy entry point safe if a new caller passes an application
    # error here. SQLSTATE-shaped attributes alone do not prove a PG driver.
    if not isinstance(exc,asyncpg.PostgresError):return _application_tenant_failure(exc,**options)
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
                   **({'cause':'invalid_value_conversion'} if state=='22P02' else {}),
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
