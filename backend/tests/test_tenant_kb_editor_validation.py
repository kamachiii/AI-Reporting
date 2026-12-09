import asyncio
import pytest
from fastapi import HTTPException
from app.routers.admin.knowledge_base import validate_knowledge_base, put_knowledge_base


def item(metadata):
    return {'id':'example','kind':'text','content':'Aturan fixture','metadata':metadata}


def test_dry_run_rejects_foreign_branch_like_save():
    result=asyncio.run(validate_knowledge_base('FIX_CH',{'knowledge_items':[item({'kb_scope':'tenant','branch_code':'OTHER'})]},user={}))
    assert not result['ok']
    assert any('cabang' in error for error in result['errors'])


@pytest.mark.parametrize('invalid',[None, 'not-an-object', 0])
def test_save_invalid_metadata_returns_validation_error_not_server_crash(invalid):
    # Unwrap the audit decorator: exercise validation before any core DB write.
    handler=getattr(put_knowledge_base,'__wrapped__',put_knowledge_base)
    with pytest.raises(HTTPException) as error:
        asyncio.run(handler('FIX_CH',{'knowledge_items':[item(invalid)]},user={}))
    assert error.value.status_code==422


def test_correct_branch_clickhouse_example_is_valid():
    payload={'knowledge_items':[dict(item({'kb_scope':'tenant','branch_code':'FIX_CH','db_engine':'clickhouse'}),kind='example',question='Total?',sql_example='SELECT count() FROM fixture')]}
    assert asyncio.run(validate_knowledge_base('FIX_CH',payload,user={}))=={'ok':True,'errors':[],'peringatan':[]}


@pytest.mark.parametrize('invalid',[None,17,'text'])
def test_malformed_item_itself_is_rejected_without_attribute_error(invalid):
    handler=getattr(put_knowledge_base,'__wrapped__',put_knowledge_base)
    with pytest.raises(HTTPException) as error:
        asyncio.run(handler('FIX_CH',{'knowledge_items':[invalid]},user={}))
    assert error.value.status_code==422
