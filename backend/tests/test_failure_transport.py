import asyncio,json
from unittest.mock import AsyncMock,patch
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import require_user_role
from app.services.sql_guard import SqlGuardError
from app.services.query_failure import failure,public_failure

@pytest.mark.parametrize('stream',[False,True])
def test_user_receives_failure_identity_without_admin_detail(stream,monkeypatch):
    from app.routers import chat
    error=SqlGuardError('raw internal reason table_secret')
    error.failure_info=failure('query_cost_exceeded','preflight','postgresql',sql_executed=False,audit_id=99,
        admin_detail={'sql':'SELECT secret FROM table_secret','limit':100000,'estimate':118884})
    monkeypatch.setattr(chat,'cek_rate_limit',lambda *_:None)
    monkeypatch.setattr(chat,'get_core_pool',AsyncMock(return_value=object()))
    app.dependency_overrides[require_user_role]=lambda:{'user_id':4,'role':'user','allowed_branches':['TST_01']}
    try:
        with patch('app.services.vanna_engine.jalankan_mode_vanna',side_effect=error):
            response=TestClient(app).post('/chat/query-stream' if stream else '/chat/query',json={'question':'data','branch_code':'TST_01','mode':'vanna'})
        assert 'query_cost_exceeded' in response.text
        assert 'table_secret' not in response.text and 'admin_detail' not in response.text
        assert 'estimasi' in response.text and 'ubah kalimat' not in response.text
    finally:app.dependency_overrides.clear()

def test_history_and_partial_failure_are_role_sanitized():
    from app.routers.chat import _mask_sql_if_needed
    f=failure('partial_result','fanout','vanna',sql_executed=True,parts=[{'id':'servis','title':'Servis',
        'failure':failure('sql_invalid','preflight','postgresql',sql_executed=False,admin_detail={'sql':'SELECT password','message':'secret'})}])
    payload={'failure':f,'failure_context':f,'tabs':[{'failure':f['parts'][0]['failure']}],'source':'vanna_error'}
    user=_mask_sql_if_needed(payload,{'role':'user'})
    assert 'admin_detail' not in json.dumps(user) and 'password' not in json.dumps(user)
    admin=_mask_sql_if_needed(payload,{'role':'admin'})
    assert 'admin_detail' in json.dumps(admin)

def test_no_failure_category_is_guessed_from_legacy_message():
    from app.services.query_failure import from_exception
    error=SqlGuardError('timeout verifier cost melebihi budget')
    assert from_exception(error)['code']=='application_failure'

@pytest.mark.parametrize('text',[
    'Authorization: Bearer sample-secret-value',
    'password="sample secret value"',
    "api_key='sample secret value'",
])
def test_admin_error_redaction_covers_full_credential_value(text):
    from app.services.query_failure import redact
    cleaned=redact({'message':text})
    assert 'sample' not in cleaned['message']
    assert 'secret' not in cleaned['message'] and 'value' not in cleaned['message']
    assert '[REDACTED]' in cleaned['message']

def test_admin_projection_redacts_legacy_unsanitized_details():
    raw=failure('sql_invalid','preflight','postgresql',sql_executed=False)
    raw['admin_detail']={'message':'Authorization: Bearer sample-secret-value'}
    assert 'sample-secret-value' not in json.dumps(public_failure(raw,admin=True))
