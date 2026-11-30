"""Resolve exports from exact owned persisted answers, without tenant SQL.

Messages are historically TEXT and may be plain text or legacy JSON. Candidate
filtering never casts arbitrary history to jsonb; ownership and the top-level
query ID are checked before any result is used. There is no latest-result fallback.
"""
import json

from fastapi import HTTPException

from app.services.answer_completion import audit_report_notice


CLIENT_DATA_NOTICE = 'Data berasal dari kiriman pengguna; tidak diambil ulang dari database.'
SQL_DISEMBUNYIKAN = '(SQL tidak ditampilkan untuk role Anda)'
TRUNCATED_NOTICE = 'Hasil terpotong: Excel hanya memuat baris yang tersimpan dan tampil, bukan seluruh populasi.'
MISSING_SNAPSHOT = ('Hasil tersimpan laporan ini belum tersedia atau tidak lengkap. '
                    'Jalankan kembali pertanyaannya untuk membuat laporan baru; data browser tidak dipakai sebagai pengganti.')


def _object(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return {}
    return value if isinstance(value, dict) else {}


def _stored_template_scope(answer, parent=None):
    """Label the saved form choice, never recompute a recurring period now."""
    from app.services.template_scope import TemplateScope, scope_label
    from pydantic import ValidationError
    context=_object(answer.get('request_context'))
    if 'template_scope' not in context and parent is not None:
        context=_object(parent.get('request_context'))
    saved=context.get('template_scope')
    if not isinstance(saved,dict):return None
    try:scope=TemplateScope.model_validate(saved)
    except (ValidationError,ValueError):return None
    if not scope.start and scope.grain=='question':return None
    return scope_label(scope)


def _reference_error():
    # A reference mismatch is denied without consulting or connecting to a
    # possibly changed database. Neither audited nor supplied SQL is executed.
    raise HTTPException(422, detail='Rujukan SQL atau tab tidak sesuai dengan hasil tersimpan laporan ini.')


def _sql_key(sql):
    # Keep literals/quoted identifiers/case intact. Only outer whitespace and
    # a trailing statement terminator may differ; this is not SQL rewriting.
    return str(sql or '').strip().rstrip(';').strip()


def _sql_references(payload):
    values = [payload.sql] + [t.get('sql') for t in (payload.tabs or []) if isinstance(t, dict)]
    for value in values:
        if not value:
            continue
        text = value.strip()
        # Public SQL is deliberately hidden by the existing role policy.
        if text in {SQL_DISEMBUNYIKAN, '-- [Protected Enterprise SQL Query: Eksekusi Terverifikasi]'}:
            continue
        if text:
            yield text


async def load_owned_answer(core_pool, query_id, user_id, branch_code, *, conversation_id=None):
    audit = await core_pool.fetchrow(
        'SELECT generated_sql, ai_json_filter, prompt_text FROM audit_logs '
        'WHERE id=$1 AND user_id=$2 AND branch_code=$3', query_id, user_id, branch_code)
    if not audit:
        raise HTTPException(404, detail='Laporan tidak ditemukan.')
    # IDs in nested context are candidates only. Strict top-level equality
    # prevents an explanation referring to this result from replacing it.
    pattern = rf'"query_id"[[:space:]]*:[[:space:]]*{query_id}[[:space:]]*[,}}]'
    before_id = None
    while True:
        candidates = await core_pool.fetch(
            # Materialize the owned scope before regex. EXPLAIN proved that
            # the unbounded regex otherwise ran before cheap ownership/chat
            # filters, detoasting thousands of unrelated message bodies.
            'WITH owned AS MATERIALIZED (SELECT m.id, m.conversation_id, m.content FROM messages m '
            'JOIN conversations c ON c.id=m.conversation_id '
            "WHERE c.user_id=$1 AND c.branch_code=$2 AND m.role='assistant' "
            'AND ($4::bigint IS NULL OR m.id<$4) '
            'AND ($5::bigint IS NULL OR c.id=$5)) '
            'SELECT * FROM owned WHERE content ~ $3 ORDER BY id DESC LIMIT 100',
            user_id, branch_code, pattern, before_id, conversation_id)
        for candidate in candidates:
            answer = _object(candidate['content'])
            if type(answer.get('query_id')) is int and answer['query_id'] == query_id:
                if (answer.get('conversation_id') is not None
                        and answer['conversation_id'] != candidate['conversation_id']):
                    raise HTTPException(409, detail=MISSING_SNAPSHOT)
                return dict(audit), answer
        if len(candidates) < 100:
            break
        next_id = candidates[-1]['id']
        if before_id is not None and next_id >= before_id:
            break
        before_id = next_id
    raise HTTPException(409, detail=MISSING_SNAPSHOT)


def _table(value, *, client=False):
    rows, columns = value.get('rows'), value.get('columns')
    status = 400 if client else 409
    message = 'Bentuk data ekspor tidak valid.' if client else MISSING_SNAPSHOT
    if (not isinstance(rows, list) or not isinstance(columns, list) or not columns
            or any(not isinstance(c, str) or not c for c in columns)
            or len(set(columns)) != len(columns)):
        raise HTTPException(status, detail=message)
    if client and (len(rows) > 1000 or len(columns) > 50):
        raise HTTPException(400, detail='Ekspor data kiriman dibatasi 1000 baris dan 50 kolom per lembar.')
    for row in rows:
        if isinstance(row, dict):
            valid = all(c in row for c in columns)
        else:
            valid = isinstance(row, list) and len(row) == len(columns)
        if not valid:
            raise HTTPException(status, detail=message)
    return {'rows': rows, 'columns': columns,
            'column_metadata': value.get('column_metadata') if isinstance(value.get('column_metadata'), dict) else {}}


def _notice(answer, metadata):
    notices = []
    for notice in (audit_report_notice(metadata), audit_report_notice(answer)):
        if notice and notice not in notices:
            notices.append(notice)
    if answer.get('is_partial') or answer.get('tab_gagal'):
        partial = 'Hasil parsial: sebagian permintaan belum terjawab.'
        if partial not in notices:
            notices.append(partial)
        missing = answer.get('tab_gagal')
        if isinstance(missing, list):
            labels = [str(t.get('title') or t.get('label') or t.get('id'))
                      for t in missing if isinstance(t, dict) and (t.get('title') or t.get('label') or t.get('id'))]
            if labels:
                notices.append('Bagian belum tersedia: ' + ', '.join(labels) + '.')
    total = answer.get('total_full_count')
    known_more = type(total) is int and isinstance(answer.get('rows'), list) and total > len(answer['rows'])
    if answer.get('truncated') or answer.get('is_truncated') or known_more:
        notices.append(TRUNCATED_NOTICE)
    return ' '.join(notices) or None


def build_snapshot_export(payload, audit, answer):
    metadata = _object(audit.get('ai_json_filter'))
    # Jawaban beberapa blok diekspor seperti tab: tiap blok satu lembar, dipilih lewat id blok.
    tabs = (answer.get('tabs') if isinstance(answer.get('tabs'), list)
            else answer.get('blocks') if isinstance(answer.get('blocks'), list) else [])
    stored_sql = {_sql_key(s) for s in [audit.get('generated_sql'), answer.get('sql')]
                  + list((_object(metadata.get('tabs_sql'))).values())
                  + [t.get('sql') for t in tabs if isinstance(t, dict)] if isinstance(s, str) and s.strip()}
    if any(_sql_key(sql) not in stored_sql for sql in _sql_references(payload)):
        _reference_error()
    notice = _notice(answer, metadata)
    question = answer.get('question') or audit.get('prompt_text') or 'Laporan Data Dealer'
    result = {'question': question, 'branch_code': payload.branch_code, 'report_notice': notice,
              'result_origin': f'Hasil tersimpan · Log #{payload.query_id}',
              'report_context':answer.get('query_context'),
              'report_scope':_stored_template_scope(answer)}
    if not tabs:
        if payload.tabs or payload.tab_id:
            _reference_error()
        result.update(_table(answer), tab_name=None)
        return result
    if any(not isinstance(t, dict) for t in tabs):
        raise HTTPException(409, detail=MISSING_SNAPSHOT)

    def select(selector):
        identity = selector.get('id')
        title = selector.get('tab_name') or selector.get('title') or selector.get('label')
        matches = [t for t in tabs if (str(t.get('id')) == str(identity) if identity is not None else
                   title and title in {t.get('title'), t.get('label'), t.get('tab_name')})]
        if len(matches) != 1:
            _reference_error()
        return matches[0]

    if payload.tabs:
        selected = [select(t) for t in payload.tabs]
    elif payload.tab_id or payload.tab_name:
        selected = [select({'id': payload.tab_id, 'tab_name': payload.tab_name})]
    else:
        selected = tabs
    if len({id(t) for t in selected}) != len(selected):
        _reference_error()
    if len(selected) < len(tabs):
        subset = f'Cakupan ekspor: {len(selected)} dari {len(tabs)} bagian laporan; bagian lain tidak disertakan.'
        notice = ' '.join(n for n in (notice, subset) if n)
        result['report_notice'] = notice
    sheets = []
    for tab in selected:
        table = _table(tab)
        tab_notice = _notice(tab, {})
        table.update(tab_name=tab.get('title') or tab.get('label') or tab.get('id') or 'Laporan',
                     report_context=tab.get('query_context') or answer.get('query_context'),
                     report_scope=_stored_template_scope(tab,answer),
                     report_notice=' '.join(dict.fromkeys(n for n in (notice, tab_notice) if n)) or None)
        sheets.append(table)
    if len(sheets) == 1:
        result.update(sheets[0])
    else:
        result['tabs'] = sheets
    return result


def build_client_export(payload):
    if any(_sql_references(payload)) or payload.tab_id:
        _reference_error()
    result = {'question': payload.question, 'branch_code': payload.branch_code,
              'tab_name': payload.tab_name, 'report_notice': CLIENT_DATA_NOTICE}
    if payload.tabs:
        if len(payload.tabs) > 20:
            raise HTTPException(400, detail='Maksimal 20 lembar per ekspor.')
        result['tabs'] = [{**_table(t, client=True),
                           'tab_name': t.get('tab_name') or t.get('title') or t.get('label') or f'Lembar {i+1}'}
                          for i, t in enumerate(payload.tabs)]
    else:
        result.update(_table({'rows': payload.rows, 'columns': payload.columns}, client=True))
    return result
