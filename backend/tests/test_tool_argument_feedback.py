from pydantic import ValidationError
from app.services.vanna_request_state import ContextualRunSqlArgs
from app.services.vanna_engine import _muat_agent_vanna_sdk
import json
import pytest


def test_json_encoded_interpretation_retains_exact_metadata_and_sql():
    metadata={'action':'refine','domain':'penjualan','periods':['2024'],'dimensions':['bulan']}
    raw={'sql':'SELECT n FROM sales','request_interpretation':json.dumps(metadata)}
    parsed=ContextualRunSqlArgs.model_validate(raw)
    assert parsed.sql==raw['sql']
    assert parsed.request_interpretation.model_dump(exclude_unset=True)==metadata


@pytest.mark.parametrize('value',['not JSON','[]','null','{"periods":"2024"}','{"sql_retry":true}'])
def test_encoded_metadata_still_rejects_invalid_types_and_unknown_fields(value):
    with pytest.raises(ValidationError):ContextualRunSqlArgs.model_validate({'sql':'SELECT 1','request_interpretation':value})

def error_for(args):
    try:ContextualRunSqlArgs.model_validate(args)
    except ValidationError as error:return 'Invalid arguments: '+str(error)
    raise AssertionError('fixture must fail validation')

def test_unknown_metadata_fields_get_precise_repair_without_sql_rewrite():
    raw={'sql':'SELECT 1','request_interpretation':{'sql_retry':True,'retry_reason':'private-test-value'}}
    message=_muat_agent_vanna_sdk().koreksi_argumen_tool_vanna('run_sql',error_for(raw),None)
    assert 'request_interpretation.sql_retry' in message and 'request_interpretation.retry_reason' in message
    assert 'Hapus' in message and 'private-test-value' not in message
    assert raw['sql']=='SELECT 1' and raw['request_interpretation']['sql_retry'] is True

def test_wrong_type_feedback_identifies_path_without_exposing_input():
    message=_muat_agent_vanna_sdk().koreksi_argumen_tool_vanna('run_sql',error_for({'sql':'SELECT 1','request_interpretation':{'periods':'private-test-value'}}),None)
    assert 'request_interpretation.periods' in message and 'list_type' in message
    assert 'private-test-value' not in message

def test_empty_args_keep_required_sql_guidance():
    assert 'sql' in _muat_agent_vanna_sdk().koreksi_argumen_tool_vanna('run_sql','Invalid arguments: missing',None)

def test_nonvalidation_failure_is_unchanged():
    assert _muat_agent_vanna_sdk().koreksi_argumen_tool_vanna('run_sql','database unavailable',None)=='database unavailable'
