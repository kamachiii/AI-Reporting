import asyncio
import json
from unittest.mock import AsyncMock
import asyncpg
import pytest
from app.services.sql_guard import verify_sql
from app.services.query_verifier import verify_query, EXPLAIN_MAX_COST, EXPLAIN_MAX_ROWS

SC={'tables':{'untm_model':{'columns':[{'name':'nama'}],'foreign_keys':[]}}}

def test_explicit_public_schema_is_the_same_approved_physical_source():
    assert verify_sql('SELECT m.nama FROM public.untm_model AS m',SC)['ok']
    assert not verify_sql('SELECT m.nama FROM private.untm_model AS m',SC)['ok']
    assert not verify_sql('SELECT m.nama FROM otherdb.public.untm_model AS m',SC)['ok']

def test_bounded_offset_keeps_selection_and_access_checks():
    result=verify_sql('SELECT nama FROM untm_model LIMIT 2 OFFSET 1',SC)
    assert result['ok'] and 'OFFSET 1' in result['detail']['final_sql']
    assert not verify_sql('SELECT passwd FROM pg_catalog.pg_shadow LIMIT 2 OFFSET 1',SC)['ok']

def test_audited_btrim_query_is_accepted_without_opening_arbitrary_functions():
    assert verify_sql("SELECT BTRIM(nama) AS model FROM untm_model",SC)['ok']
    assert not verify_sql("SELECT pg_read_file('/etc/passwd') FROM untm_model",SC)['ok']
    assert not verify_sql("SELECT public.btrim(nama) FROM untm_model",SC)['ok']

def test_forbidden_object_keeps_access_category_and_object_evidence():
    verdict=verify_sql('SELECT nama FROM untm_model',SC,kb_forbidden=['untm_model'])
    assert not verdict['ok']
    assert verdict['failure']['code']=='access_denied'
    assert verdict['failure']['sql_executed'] is False

def test_unknown_function_is_parser_capability_not_access_violation():
    verdict=verify_sql('SELECT unfamiliar_format(nama) FROM untm_model',SC)
    assert verdict['failure']['code']=='sql_parser_unsupported'

def test_unknown_column_does_not_claim_proven_forbidden_access():
    verdict=verify_sql('SELECT absent_column FROM untm_model',SC)
    assert verdict['failure']['code']=='schema_reference_unresolved'

def test_bounded_calendar_cross_join_is_not_a_security_violation():
    sql='SELECT m.month,y.year FROM (VALUES (1),(2)) AS m(month) CROSS JOIN (VALUES (2024),(2025)) AS y(year)'
    assert verify_sql(sql,{'tables':{}})['ok']
    assert not verify_sql('SELECT x FROM private.records CROSS JOIN untm_model',SC)['ok']

def test_logical_join_does_not_require_a_declared_foreign_key():
    schema={'tables':{'a':{'columns':[{'name':'id'}],'foreign_keys':[{'column':'id','references_table':'b','references_column':'id'}]},'b':{'columns':[{'name':'id'}],'foreign_keys':[]},'c':{'columns':[{'name':'id'}],'foreign_keys':[]}}}
    assert verify_sql('SELECT a.id FROM a JOIN c ON a.id=c.id',schema)['ok']

@pytest.mark.parametrize('cost,rows,code',[(EXPLAIN_MAX_COST+1,1,'query_cost_exceeded'),(1,EXPLAIN_MAX_ROWS+1,'query_rows_estimate_exceeded')])
def test_planner_limits_have_typed_category_before_execution(cost,rows,code):
    conn=AsyncMock();conn.fetch.return_value=[(json.dumps([{'Plan':{'Total Cost':cost,'Plan Rows':rows}}]),)]
    verdict=asyncio.run(verify_query('SELECT nama FROM untm_model',SC,AsyncMock(return_value=conn)))
    assert verdict['failure']['code']==code
    assert verdict['failure']['sql_executed'] is False
    assert conn.fetch.await_count==1 and conn.fetch.await_args.args[0].startswith('EXPLAIN (FORMAT JSON)')

@pytest.mark.parametrize('exc,code',[(asyncpg.UndefinedColumnError('column does not exist'),'sql_invalid'),(asyncpg.InsufficientPrivilegeError('permission denied'),'access_denied'),(ConnectionError('connection lost'),'preflight_unavailable')])
def test_explain_exception_identity_not_generic_message_decides_category(exc,code):
    conn=AsyncMock();conn.fetch.side_effect=exc
    verdict=asyncio.run(verify_query('SELECT nama FROM untm_model',SC,AsyncMock(return_value=conn)))
    assert verdict['failure']['code']==code
    assert verdict['failure']['sql_executed'] is False

def test_connection_acquisition_failure_is_preflight_unavailable():
    verdict=asyncio.run(verify_query('SELECT nama FROM untm_model',SC,AsyncMock(side_effect=ConnectionError('not available'))))
    assert verdict['failure']['code']=='preflight_unavailable'

@pytest.mark.parametrize('cost',[float('nan'),float('inf'),-1])
def test_unusable_explain_estimate_never_passes(cost):
    conn=AsyncMock();conn.fetch.return_value=[([{'Plan':{'Total Cost':cost,'Plan Rows':1}}],)]
    verdict=asyncio.run(verify_query('SELECT nama FROM untm_model',SC,AsyncMock(return_value=conn)))
    assert not verdict['ok'] and verdict['failure']['code']=='preflight_unavailable'
