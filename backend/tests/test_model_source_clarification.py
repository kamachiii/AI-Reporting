"""An AI source declaration is not a user's choice between conflicting mappings."""
import pytest
from app.services.vanna_context import request_context, runtime_kb_items
from app.services.vanna_request_state import (
    RequestInterpretation, apply_confirmed_interpretation, inherit_request,
    unresolved_choice, unresolved_choice_for_run,
)

QUESTION = 'Tampilkan 5 model mobil terlaris berdasarkan jumlah unit penjualan 2024.'
FIELDS = {'untm_model':['kode','nama'], 'untm_tipe':['kode','nama','kode_model'],
    'untt_datakendaraan':['norangka','kode_tipe'],
    'untt_penjualan':['norangka','nomor_pesanan'],
    'untt_pesanankendaraan':['nomor','kode_tipe']}
SCHEMA = {'tables':{t:{'columns':[{'name':c} for c in cols]} for t,cols in FIELDS.items()}}


def context(question=QUESTION):
    return request_context(question, question)


def items():
    return runtime_kb_items(SCHEMA, {})


def test_model_source_needs_choice_when_two_unapproved_paths_exist():
    reason = unresolved_choice(context(), QUESTION, schema=SCHEMA, runtime_kb=items())
    assert reason and 'domains.penjualan.model_source' in reason
    assert 'pesanan' in reason and 'kendaraan' in reason


def test_ai_cannot_approve_its_own_stock_path_or_candidate_hint():
    ai = RequestInterpretation.model_validate({'domain_updates':{'penjualan':{
        'model_source':'vehicle', 'definition_evidence':'definition:vehicle_model'}}})
    assert unresolved_choice_for_run(context(), QUESTION, None, ai, schema=SCHEMA, runtime_kb=items())


def test_explicit_source_and_confirmed_pending_reply_do_not_repeat_question():
    for question in [QUESTION+' Gunakan tipe dari pesanan transaksi.',
                     QUESTION+' Berdasarkan master stok kendaraan.']:
        assert unresolved_choice(context(question), question, runtime_kb=items()) is None
    pending={'slot':'domains.penjualan.model_source'}
    resolved=apply_confirmed_interpretation(context(), None, 'Pakai tipe dari pesanan transaksi.', pending)
    assert resolved['domains']['penjualan']['model_source']=='order'
    assert resolved['domains']['penjualan']['periods']==['2024']
    assert unresolved_choice(resolved, QUESTION, runtime_kb=items()) is None


def test_unrelated_or_negated_reply_does_not_resolve_source():
    pending={'slot':'domains.penjualan.model_source'}
    for question in ['terserah', 'jangan gunakan master stok kendaraan', 'pesanan atau kendaraan?']:
        resolved=apply_confirmed_interpretation(context(), None, question, pending)
        assert unresolved_choice(resolved, QUESTION, runtime_kb=items())


def test_month_modifier_preserves_user_source_and_new_topic_drops_it():
    resolved=apply_confirmed_interpretation(context(), None, 'Gunakan tipe pesanan transaksi.',
        {'slot':'domains.penjualan.model_source'})
    refined=inherit_request(request_context('perbulan',QUESTION+' perbulan'),resolved,'perbulan')
    assert refined['domains']['penjualan']['model_source']=='order'
    changed=apply_confirmed_interpretation(refined,None,'Ganti sumber model, gunakan master stok kendaraan.',None)
    assert changed['domains']['penjualan']['model_source']=='vehicle'
    new=inherit_request(context('Lupakan sebelumnya. Total pembelian 2025?'),resolved,'Lupakan sebelumnya. Total pembelian 2025?')
    assert not any(d.get('model_source') for d in new['domains'].values())


def test_total_and_single_candidate_do_not_get_spurious_source_question():
    q='Total unit penjualan 2024'
    assert unresolved_choice(context(q),q,runtime_kb=items()) is None
    q='Bandingkan jumlah unit penjualan tahun 2024 dan 2025 per tahun untuk seluruh model.'
    assert unresolved_choice(context(q),q,runtime_kb=items()) is None
    single=runtime_kb_items(SCHEMA,{},forbidden=['untt_pesanankendaraan'])
    assert unresolved_choice(context(),QUESTION,runtime_kb=single) is None


def test_reviewed_kb_can_supply_explicit_mapping_but_candidate_cannot():
    kb=items()
    kb.append({'id':'glossary:official-model','tabel':['untt_pesanankendaraan','untm_model'],
        'kb_review':{'business_authority_approved':True,'model_source':'order'},
        'isi':'Definisi resmi sumber model penjualan.'})
    assert unresolved_choice(context(),QUESTION,runtime_kb=kb) is None
    kb[-1]['kb_review']['business_authority_approved']=False
    assert unresolved_choice(context(),QUESTION,runtime_kb=kb)


def test_user_source_cannot_be_replaced_by_unrequested_ai_change():
    resolved=apply_confirmed_interpretation(context(),None,'Gunakan tipe pesanan transaksi.',
        {'slot':'domains.penjualan.model_source'})
    ai=RequestInterpretation.model_validate({'domain_updates':{'penjualan':{'model_source':'vehicle'}}})
    refined=apply_confirmed_interpretation(resolved,ai,'perbulan',None)
    assert refined['domains']['penjualan']['model_source']=='order'


def test_explicit_source_on_new_topic_is_stored_without_inheriting_old_choice():
    q=QUESTION+' Gunakan tipe pesanan transaksi.'
    spec=context(q)
    ai=RequestInterpretation(action='new_topic',domain_updates={'penjualan':{'model_source':'vehicle'}})
    new=apply_confirmed_interpretation(spec,ai,q,None)
    assert new['domains']['penjualan']['model_source']=='order'
    assert new['domains']['penjualan']['model_source_origin']=='user'


@pytest.mark.parametrize('reply,expected',[('a','order'),('b','vehicle'),('1','order'),('2','vehicle')])
def test_short_reply_uses_the_actual_stored_option_order(reply,expected):
    pending={'slot':'domains.penjualan.model_source','options':['Pesanan transaksi','Master stok kendaraan']}
    new=apply_confirmed_interpretation(context(),None,reply,pending)
    assert new['domains']['penjualan']['model_source']==expected


def test_letter_reply_without_options_requires_explicit_letters_in_stored_question():
    pending={'slot':'domains.penjualan.model_source','question':'Pilih (a) pesanan transaksi, atau (b) master stok kendaraan?'}
    assert apply_confirmed_interpretation(context(),None,'b',pending)['domains']['penjualan']['model_source']=='vehicle'
    pending['question']='Pesanan atau kendaraan?'
    assert not apply_confirmed_interpretation(context(),None,'b',pending)['domains']['penjualan'].get('model_source')
