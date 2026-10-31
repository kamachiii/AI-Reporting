from types import SimpleNamespace
from unittest.mock import AsyncMock,MagicMock,patch
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import require_user_role
from app.services.template_catalog import template_catalog,search_words

@pytest.fixture
def anyio_backend(): return 'asyncio'

def test_search_normalizes_punctuation_unicode_and_whitespace():
    assert search_words('  REVISI — Café (bulanan) ') == ['revisi','cafe','bulanan']
    assert search_words('%_') == []
    assert search_words('ＷＯ ２０２４') == ['wo','2024']

@pytest.mark.anyio
async def test_search_before_page_bounds_parameterized_owner_and_no_mutation():
    conn=SimpleNamespace(fetchval=AsyncMock(return_value=23),fetch=AsyncMock(return_value=[{'id':23}]))
    rows,meta=await template_catalog(conn,17,page=3,per_page=10,q='WO 2024',sort='name')
    assert meta=={'page':3,'per_page':10,'total':23,'total_pages':3}
    assert rows==[{'id':23}]
    assert conn.fetchval.call_args.args[1:]==(17,['wo','2024'])
    sql,*args=conn.fetch.call_args.args
    assert args==[17,['wo','2024'],10,20]
    assert 'user_id=$1' in sql and 'questions::text' in sql and 'LIMIT $3 OFFSET $4' in sql
    assert "WO 2024" not in sql and 'lower(name),id' in sql
    _,meta=await template_catalog(conn,17,page=99)
    assert meta['page']==3

def test_page_api_bounded_readonly_snapshot_and_legacy_array():
    conn=MagicMock(fetchval=AsyncMock(return_value=0),fetch=AsyncMock(return_value=[]))
    conn.transaction.return_value.__aenter__=AsyncMock()
    conn.transaction.return_value.__aexit__=AsyncMock(return_value=False)
    pool=MagicMock(fetch=AsyncMock(return_value=[]))
    pool.acquire.return_value.__aenter__=AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__=AsyncMock(return_value=False)
    app.dependency_overrides[require_user_role]=lambda:{'user_id':17,'role':'user'}
    try:
        with patch('app.routers.chat_templates.get_core_pool',AsyncMock(return_value=pool)):
            client=TestClient(app)
            assert client.get('/chat/templates').json()==[]
            response=client.get('/chat/templates?page=1&q=judul')
            assert response.json()=={'data':[],'page':1,'per_page':10,'total':0,'total_pages':1}
            conn.transaction.assert_called_once_with(isolation='repeatable_read',readonly=True)
            for query in ['page=0','page=1&per_page=51','page=1&sort=unsafe','page=1&q='+'x'*201]:
                assert client.get('/chat/templates?'+query).status_code==422
    finally: app.dependency_overrides.pop(require_user_role,None)
