import asyncpg
import pytest
from app.services.query_failure import from_postgres, public_failure, http_status
from app.services.database_adapters import TenantDatabaseError


@pytest.mark.parametrize('stage,executed', [('execution', True), ('preflight', False)])
def test_native_postgres_conversion_cause_is_safe_and_preserves_stage(stage,executed):
    raw=asyncpg.InvalidTextRepresentationError('private value password=secret')
    value=from_postgres(raw,stage=stage,sql_executed=executed,cleanup_completed=True)
    clean=public_failure(value)
    assert clean['code']=='sql_invalid'
    assert clean['cause']=='invalid_value_conversion'
    assert 'konversi' in clean['safe_reason'].casefold()
    assert clean['stage']==stage and clean['sql_executed'] is executed
    assert 'private' not in str(clean) and 'secret' not in str(clean)


def test_native_odbc_conversion_is_not_an_application_bug():
    raw=RuntimeError('22018','private conversion diagnostic (245)')
    clean=public_failure(TenantDatabaseError('sqlserver',raw,executed=True).failure_info)
    assert clean['code']=='sql_invalid' and clean['cause']=='invalid_value_conversion'
    assert clean['component']=='sqlserver' and clean['sql_executed'] is True
    assert 'private' not in str(clean)


def test_clickhouse_observed_cannot_parse_text_is_a_conversion_failure():
    raw=RuntimeError('private server diagnostic');raw.code=6
    clean=public_failure(TenantDatabaseError('clickhouse',raw,executed=True).failure_info)
    assert clean['code']=='sql_invalid' and clean['cause']=='invalid_value_conversion'
    assert 'private' not in str(clean)


def test_driver_message_and_same_number_in_other_engine_are_not_proof_of_conversion():
    raw=asyncpg.PostgresSyntaxError('conversion failed in private text')
    assert 'cause' not in public_failure(from_postgres(raw))
    error=RuntimeError('untrusted');error.code=245
    assert 'cause' not in public_failure(TenantDatabaseError('clickhouse',error).failure_info)
    clean=public_failure({'code':'access_denied','cause':'invalid_value_conversion'})
    assert 'cause' not in clean and 'konversi' not in clean['safe_reason']
    assert 'cause' not in public_failure({'code':'sql_invalid','cause':{'private':'bad shape'}})


def test_native_sql_invalid_has_query_status_not_generic_server_status():
    assert http_status({'code':'sql_invalid'},500)==422
    assert http_status({'code':'cleanup_failed'},422)==500
    assert http_status({'code':'provider_failure'},422)==503
