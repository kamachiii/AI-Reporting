import pytest
from app.services.vanna_context import request_context
from app.services.vanna_request_state import RequestInterpretation,unresolved_choice,unresolved_choice_for_run,apply_pending_choice,apply_interpretation,inherit_request

QUESTION=('Bandingkan nilai jasa header dengan jumlah subtotal rincian jasa untuk seluruh faktur servis non-batal tahun 2024, '
          'termasuk faktur tanpa rincian. Tampilkan nomor faktur, tanggal, kedua nilai dan selisihnya, hanya yang berbeda.')

def context(text=QUESTION):return request_context(text,text)
def choice(**values):return RequestInterpretation.model_validate({'domain_updates':{'servis':{'comparison_values':values}}})

def test_missing_source_comparison_requires_specific_value_choice():
    reason=unresolved_choice(context(),QUESTION)
    assert reason and 'comparison_values' in reason and 'rincian' in reason and 'NULL' in reason

def test_ai_cannot_resolve_its_own_initial_ambiguity():
    interpretation=choice(missing_detail='zero',null_header='preserve',null_comparison='distinct')
    assert unresolved_choice_for_run(context(),QUESTION,None,interpretation)

def test_explicit_complete_user_choice_is_not_asked_again():
    question=QUESTION+' Untuk laporan ini, rincian jasa tidak ada dianggap nol, header NULL tetap NULL, dan NULL dianggap berbeda dari nilai bukan-NULL.'
    assert unresolved_choice(context(question),question) is None

def test_missing_detail_choice_does_not_invent_null_comparison():
    question=QUESTION+' Rincian yang tidak ada dianggap 0, header NULL tetap NULL.'
    reason=unresolved_choice(context(question),question)
    assert reason and 'null_comparison' in reason and 'missing_detail' not in reason

def test_partial_pending_reply_only_fills_chosen_slot():
    pending={'slot':'domains.servis.comparison_values'}
    updated=apply_pending_choice(context(),pending,choice(missing_detail='zero'),question='Yang tanpa rincian dianggap nol.')
    assert updated['domains']['servis']['comparison_values']=={'missing_detail':'zero'}
    assert unresolved_choice(updated,QUESTION)

def test_pending_reply_can_resolve_all_choices_without_losing_period():
    pending={'slot':'domains.servis.comparison_values'}
    interpretation=choice(missing_detail='unavailable',null_header='preserve',null_comparison='distinct')
    updated=apply_pending_choice(context(),pending,interpretation,question='Rincian tidak ada dianggap NULL, header NULL tetap NULL, NULL berbeda dari bukan-NULL.')
    assert unresolved_choice(updated,QUESTION) is None
    assert updated['domains']['servis']['periods']==['2024']

def test_unrelated_pending_slot_does_not_approve_value_choices():
    assert unresolved_choice_for_run(context(),QUESTION,{'slot':'ranking.cohort'},choice(missing_detail='zero',null_header='zero',null_comparison='distinct'))

def test_negated_zero_instruction_is_not_user_approval():
    question=QUESTION+' Jangan anggap rincian yang tidak ada sebagai nol.'
    assert unresolved_choice(context(question),question)

def test_plain_total_or_cross_domain_comparison_does_not_need_reconciliation_choices():
    for question in ['Berapa total pendapatan jasa tahun 2024?', 'Bandingkan total penjualan dan servis tahun 2024.', 'Tampilkan faktur tanpa rincian tahun 2024.']:
        assert unresolved_choice(context(question),question) is None

def test_modifier_keeps_resolved_values_and_new_topic_drops_them():
    previous=apply_interpretation(context(),choice(missing_detail='zero',null_header='preserve',null_comparison='distinct'))
    refined=inherit_request(request_context('perbulan',QUESTION+' perbulan'),previous,'perbulan')
    assert refined['domains']['servis']['comparison_values']==previous['domains']['servis']['comparison_values']
    new=inherit_request(context('Lupakan sebelumnya. Berapa total pembelian 2024?'),previous,'Lupakan sebelumnya. Berapa total pembelian 2024?')
    assert not any(d.get('comparison_values') for d in new['domains'].values())

def test_clarification_cannot_save_an_unasked_choice_as_confirmed():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.services.conversation_intent import build_conversation_tool,ConversationResponseArgs
    spec=context();store=SimpleNamespace(prompt_state={},patch_state=AsyncMock())
    tool=build_conversation_tool([],[],[],question=QUESTION,request_spec=spec,conversation_store=store,effective_schema={'tables':{}})
    args=ConversationResponseArgs(kind='clarification',clarification_question='Bagaimana rincian yang tidak ada dan nilai NULL diperlakukan?',missing_information='perlakuan nilai tidak tersedia',
        clarification_slot='domains.servis.comparison_values',request_interpretation=choice(missing_detail='zero'))
    result=asyncio.run(tool.execute(None,args))
    assert result.success
    assert not spec['domains']['servis'].get('comparison_values')
    assert unresolved_choice(spec,QUESTION)

def test_partial_reply_does_not_approve_extra_ai_choices():
    pending={'slot':'domains.servis.comparison_values','question':'Rincian tidak ada, header NULL, dan perbandingan NULL bagaimana?'}
    proposed=choice(missing_detail='zero',null_header='preserve',null_comparison='distinct')
    updated=apply_pending_choice(context(),pending,proposed,question='Yang tanpa rincian dianggap nol.')
    assert updated['domains']['servis']['comparison_values']=={'missing_detail':'zero'}

def test_dimension_modifier_cannot_change_established_value_policy():
    from app.services.vanna_request_state import apply_confirmed_interpretation
    previous=apply_interpretation(context(),choice(missing_detail='zero',null_header='preserve',null_comparison='distinct'))
    proposed=choice(missing_detail='unavailable',null_header='zero')
    updated=apply_confirmed_interpretation(previous,proposed,'perbulan',None)
    assert updated['domains']['servis']['comparison_values']==previous['domains']['servis']['comparison_values']

def test_exact_reply_evidence_allows_paraphrase_only_for_its_named_choice():
    pending={'slot':'domains.servis.comparison_values'}
    proposed=choice(null_header='preserve',evidence={'null_header':'header NULL biarin kosong'})
    updated=apply_pending_choice(context(),pending,proposed,question='Kalau header NULL biarin kosong ya.')
    assert updated['domains']['servis']['comparison_values']=={'null_header':'preserve'}
    wrong=choice(null_header='preserve',evidence={'null_header':'rincian dianggap nol'})
    assert not apply_pending_choice(context(),pending,wrong,question='rincian dianggap nol')['domains']['servis'].get('comparison_values')

def test_one_asked_slot_can_accept_short_zero_reply_without_filling_others():
    pending={'slot':'domains.servis.comparison_values','question':'Rincian tidak ada dianggap nol atau tidak tersedia?'}
    updated=apply_pending_choice(context(),pending,choice(missing_detail='zero',null_header='zero'),question='nol')
    assert updated['domains']['servis']['comparison_values']=={'missing_detail':'zero'}

def test_nonnull_sources_do_not_require_impossible_null_header_choice():
    schema={'tables':{'srvt_faktur':{'columns':[{'name':'total_jasa','nullable':False}]},
        'srvt_fakturdetail':{'columns':[{'name':'subtotal','nullable':False}]}}}
    sources={'header':{'source':'srvt_faktur.total_jasa','aggregation':'scalar'},
             'detail':{'source':'srvt_fakturdetail.subtotal','aggregation':'sum'}}
    interpretation=RequestInterpretation(domain_updates={'servis':{'metric_sources':sources}})
    spec=apply_interpretation(context(),interpretation)
    reason=unresolved_choice(spec,QUESTION,schema=schema)
    assert reason and 'missing_detail' in reason and 'null_header,' not in reason and 'null_comparison.' not in reason
    spec['domains']['servis']['comparison_values']={'missing_detail':'zero'}
    assert unresolved_choice(spec,QUESTION,schema=schema) is None
    spec['domains']['servis']['comparison_values']={'missing_detail':'unavailable'}
    assert 'null_comparison' in unresolved_choice(spec,QUESTION,schema=schema)

def test_unknown_nullability_never_becomes_a_nonnull_fact():
    assert unresolved_choice(context(),QUESTION,schema={'tables':{}})

def test_latest_policy_correction_replaces_old_choice():
    from app.services.vanna_request_state import explicit_comparison_values
    text='Rincian tidak ada dianggap nol, header NULL dianggap 0. Koreksi: rincian tidak ada dianggap NULL, header NULL tetap NULL.'
    assert explicit_comparison_values(text)=={'missing_detail':'unavailable','null_header':'preserve'}

def test_policy_modifier_keeps_request_text_as_well_as_typed_sources():
    q='Rincian jasa tidak ada dianggap nol.'
    prior=context()
    updated=inherit_request(request_context(q,q),prior,q)
    assert QUESTION in updated['resolved_question'] and q in updated['resolved_question']
    assert updated['domains']['servis']['periods']==['2024']

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
