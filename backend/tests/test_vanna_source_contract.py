"""Declared metric/date choices outlive text reconstruction, without SQL rewriting."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.services.vanna_context import request_context,project_request_context
from app.services.vanna_request_state import RequestInterpretation,apply_interpretation,inherit_request
from app.services.conversation_intent import ConversationResponseArgs,build_conversation_tool

QUESTION='Bandingkan nilai jasa header dengan jumlah subtotal rincian jasa untuk seluruh faktur servis non-batal tahun 2024, termasuk faktur tanpa rincian.'
SOURCES={'header':{'source':'srvt_faktur.total_jasa','aggregation':'scalar'},
         'detail':{'source':'srvt_fakturdetail.subtotal','aggregation':'sum'},
         'selisih':{'sources':['srvt_faktur.total_jasa','srvt_fakturdetail.subtotal'],'aggregation':'difference'}}
SCHEMA={'tables':{'srvt_faktur':{'columns':[{'name':'total_jasa'},{'name':'tanggal'}]},
                  'srvt_fakturdetail':{'columns':[{'name':'subtotal'}]}}}

def declaration(**extra):
    return RequestInterpretation(domain_updates={'servis':{'metric_sources':deepcopy(SOURCES),
        'date_source':'srvt_faktur.tanggal',**extra}})

def test_declared_header_and_detail_replace_the_unrequested_grandtotal_default():
    original=request_context(QUESTION,QUESTION)
    updated=apply_interpretation(original,declaration())
    service=updated['domains']['servis']
    assert service['metric_sources']==SOURCES and not service.get('amount_source')
    assert service['source_origin']=='vanna_native_tool_declaration'
    assert original['domains']['servis']['amount_source']=='srvt_faktur.grandtotal'

@pytest.mark.parametrize('followup',['perbulan','yang 2024 saja','rincikan per mekanik'])
def test_modifier_does_not_reconstruct_declared_sources_back_to_defaults(followup):
    original=apply_interpretation(request_context(QUESTION,QUESTION),declaration())
    reconstructed=request_context(followup,QUESTION+'; '+followup)
    updated=inherit_request(reconstructed,original,followup)
    assert updated['domains']['servis']['metric_sources']==SOURCES
    assert updated['domains']['servis']['date_source']=='srvt_faktur.tanggal'

def test_explicit_new_source_replaces_previous_choice_without_changing_year():
    original=apply_interpretation(request_context(QUESTION,QUESTION),declaration())
    updated=apply_interpretation(original,RequestInterpretation(domain_updates={'servis':{
        'metric_sources':{'amount':{'source':'srvt_faktur.grandtotal','aggregation':'sum'}}}}))
    assert updated['domains']['servis']['amount_source']=='srvt_faktur.grandtotal'
    assert updated['domains']['servis']['periods']==['2024']
    assert 'header' not in updated['domains']['servis']['metric_sources']

def test_date_only_correction_does_not_erase_metric_definition():
    original=apply_interpretation(request_context(QUESTION,QUESTION),declaration())
    updated=apply_interpretation(original,RequestInterpretation(domain_updates={'servis':{'date_source':'srvt_wo.tanggal'}}))
    assert updated['domains']['servis']['metric_sources']==SOURCES
    assert updated['domains']['servis']['date_source']=='srvt_wo.tanggal'

def test_projected_domain_keeps_declared_sources_without_mutating_parent():
    parent=request_context(QUESTION+' dan penjualan 2024',QUESTION+' dan penjualan 2024')
    parent=apply_interpretation(parent,declaration())
    child=project_request_context(parent,'sub_servis',QUESTION)
    assert child['domains']['servis']['metric_sources']==SOURCES
    assert set(child['domains'])=={'servis'} and 'penjualan' in parent['domains']
    child['domains']['servis']['metric_sources']['header']['source']='changed'
    assert parent['domains']['servis']['metric_sources']==SOURCES

def test_new_topic_does_not_import_metric_or_value_choices_from_another_domain():
    original=apply_interpretation(request_context(QUESTION,QUESTION),declaration(value_policies={'missing_detail':'zero'}))
    next_question='berapa total nilai pembelian 2025'
    updated=inherit_request(request_context(next_question,next_question),original,next_question)
    assert set(updated['domains'])=={'pembelian'}
    assert 'value_policies' not in updated['domains']['pembelian']
    assert updated['domains']['pembelian']['amount_source']=='untt_pembelian.hpunit'

def test_metadata_sources_are_checked_against_effective_schema_without_query_meaning_checks():
    from app.services.vanna_request_state import interpretation_source_error
    assert interpretation_source_error(declaration(),SCHEMA,[]) is None
    for source in ['srvt_faktur.secret','private.hidden','srvt_faktur.total_jasa;DELETE FROM x']:
        assert interpretation_source_error(declaration(metric_sources={'amount':{'source':source}}),SCHEMA,[])
    assert interpretation_source_error(declaration(),SCHEMA,['srvt_fakturdetail'])

@pytest.mark.anyio
async def test_clarification_can_persist_the_actual_metrics_without_assuming_missing_values():
    spec=request_context(QUESTION,QUESTION);store=SimpleNamespace(patch_state=AsyncMock())
    tool=build_conversation_tool([],[],[],request_spec=spec,conversation_store=store,
                                 effective_schema=SCHEMA,kb_forbidden=[])
    args=ConversationResponseArgs(kind='clarification',clarification_question='Jika rincian tidak ada, jumlahnya nol atau tidak tersedia?',
        missing_information='perlakuan rincian tidak ada',clarification_slot='domains.servis.value_policies.missing_detail',
        request_interpretation=declaration())
    result=await tool.execute(None,args)
    assert result.success
    assert store.patch_state.call_args.args[0]['active_request']['domains']['servis']['metric_sources']==SOURCES
    assert not spec['domains']['servis'].get('value_policies')

def test_legacy_tool_interpretation_does_not_add_or_erase_domain_source_fields():
    spec=request_context('penjualan 2024','penjualan 2024')
    updated=apply_interpretation(spec,RequestInterpretation(dimensions=['model']))
    assert updated['domains']==spec['domains']

def test_declaring_metrics_does_not_promote_an_omitted_fact_source_to_a_user_choice():
    updated=apply_interpretation(request_context(QUESTION,QUESTION),declaration())
    provenance=updated['domains']['servis']['source_provenance']
    assert provenance['fact_source']=='kb_default_candidate'
    assert provenance['metric_sources']=='vanna_native_tool_declaration'

def test_common_date_change_updates_shared_metric_dates_and_keeps_separate_dates():
    spec=request_context(QUESTION,QUESTION)
    spec=apply_interpretation(spec,declaration(metric_sources={
        'header':{'source':'srvt_faktur.total_jasa','date_source':'srvt_faktur.tanggal'},
        'visit':{'source':'srvt_wo.nomor','date_source':'srvt_wo.tanggal'}}))
    updated=apply_interpretation(spec,RequestInterpretation(domain_updates={'servis':{'date_source':'srvt_faktur.tglposting'}}))
    assert updated['domains']['servis']['metric_sources']['header']['date_source']=='srvt_faktur.tglposting'
    assert updated['domains']['servis']['metric_sources']['visit']['date_source']=='srvt_wo.tanggal'

def test_merging_fanout_source_choices_cannot_change_another_domain_or_its_periods():
    from app.services.vanna_context import merge_projected_source_choices
    parent=request_context(QUESTION+' dan penjualan 2025',QUESTION+' dan penjualan 2025')
    before=deepcopy(parent['domains']['penjualan'])
    child=apply_interpretation(project_request_context(parent,'sub_servis',QUESTION),declaration())
    child['domains']['penjualan']={'amount_source':'bad','source_origin':'vanna_native_tool_declaration'}
    merge_projected_source_choices(parent,child,'sub_servis')
    assert parent['domains']['penjualan']==before
    assert parent['domains']['servis']['periods']==['2024']
    assert parent['domains']['servis']['metric_sources']==SOURCES

def test_explanation_references_the_result_without_reparsing_chosen_metric_sources():
    from app.services.vanna_context import explanation_request_context
    active=apply_interpretation(request_context(QUESTION,QUESTION),declaration(value_policies={'missing_detail':'zero'}))
    before=deepcopy(active)
    spec=explanation_request_context('kok bisa kosong?',{'question':QUESTION,'query_id':12},active)
    assert spec['domains']==active['domains'] and spec['periods']==['2024']
    assert spec['reference']['query_id']==12 and spec['reference']['operation']=='explain_previous_result'
    assert active==before and spec['original_question']=='kok bisa kosong?'

def test_old_result_explanation_still_works_without_new_source_metadata():
    from app.services.vanna_context import explanation_request_context
    spec=explanation_request_context('dari mana data ini?',{'question':'penjualan 2024','query_id':8})
    assert spec['periods']==['2024'] and spec['reference']['query_id']==8

@pytest.mark.anyio
async def test_native_domain_stream_receives_source_context_even_without_conversation_tools(monkeypatch):
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    import vanna.core.agent.agent as agent_module
    module=_muat_agent_vanna_sdk()
    monkeypatch.setattr(module,'PAKAI_KB',False)
    monkeypatch.setattr(agent_module,'Agent',lambda **kwargs:SimpleNamespace(**kwargs))
    monkeypatch.setattr(module,'buat_layanan_llm_vanna',lambda **kwargs:SimpleNamespace())
    spec=apply_interpretation(request_context(QUESTION,QUESTION),declaration())
    bridge=SimpleNamespace(request_spec=spec,schema_config=SCHEMA,kb_forbidden=[])
    store=SimpleNamespace(prompt_state={'active_request':spec})
    agent=module.bangun_agent({},[],[],[],bridge,{},tenant_pool=object(),
        ai_config={'api_key':'unit-test-only','model':'unit-test'},allow_conversation=False,
        conversation_store=store)
    assert agent.llm_context_enhancer is not None
    prompt=await agent.llm_context_enhancer.enhance_system_prompt('system',QUESTION,SimpleNamespace())
    assert 'domain_updates' in prompt and 'srvt_fakturdetail.subtotal' in prompt
    assert 'respond_to_conversation' not in prompt
