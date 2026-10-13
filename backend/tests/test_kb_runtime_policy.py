import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.services.vanna_engine import _sc_berperan
from app.services.knowledge_base import muat_kb_gabungan


def tenant(raw):
    return {'branch_code':'TST_01','schema_config_json':{'tables':{}},'knowledge_base':raw}


def test_bad_global_document_cannot_clear_tenant_denylist():
    core=SimpleNamespace(fetch=AsyncMock(return_value=[{'id':1,'kind':'text','content':None,'metadata':{}}]))
    result=asyncio.run(_sc_berperan(core,tenant({'tabel_dilarang':['sensitive_table']}),{'role':'user'}))
    assert result[1]==['sensitive_table']
    assert result[4]['_kb_health']['quarantined_ids']==[1]


@pytest.mark.parametrize('raw',['not json',[],{'tabel_dilarang':'sensitive_table'},{'tabel_dilarang':[None]}])
def test_invalid_access_policy_stops_instead_of_becoming_empty(raw):
    core=SimpleNamespace(fetch=AsyncMock(return_value=[]))
    with pytest.raises(RuntimeError,match='kebijakan akses'):
        asyncio.run(_sc_berperan(core,tenant(raw),{'role':'user'}))


def test_global_fetch_failure_retains_current_tenant_policy_and_reports_health():
    core=SimpleNamespace(fetch=AsyncMock(side_effect=RuntimeError('database unavailable')))
    kb=asyncio.run(muat_kb_gabungan(core,{'tabel_dilarang':['sensitive_table']},set(),branch_code='TST_01'))
    assert kb['tabel_dilarang']==['sensitive_table']
    assert kb['_kb_health']['status']=='degraded'


def test_bad_document_is_quarantined_while_healthy_document_is_kept():
    docs=[{'id':1,'kind':'text','content':'definisi valid','metadata':{}},
          {'id':2,'kind':'text','content':'bad review','metadata':{'kb_review':[]}}]
    kb=asyncio.run(muat_kb_gabungan(SimpleNamespace(fetch=AsyncMock(return_value=docs)),{},set()))
    assert any(g['arti']=='definisi valid' for g in kb['glossary'])
    assert not any(g['arti']=='bad review' for g in kb['glossary'])
    assert kb['_kb_health']['quarantined_ids']==[2]
