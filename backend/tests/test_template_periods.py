from datetime import date
import pytest
from fastapi import HTTPException
from app.services.template_scope import PeriodChoice,TemplateSettings,resolve_period,resolve_items,apply_scope
from app.services.vanna_context import request_context,project_request_context


@pytest.mark.parametrize('kind,start',[('today','2026-10-13'),('month','2026-10-01'),('3_months','2026-08-01'),('6_months','2026-05-01'),('12_months','2025-11-01')])
def test_presets_include_current_month(kind,start):
    a,b = resolve_period(PeriodChoice(kind=kind),date(2026,10,13))
    assert a.isoformat() == start and b == date(2026,10,14)


def test_custom_leap_day_inclusive_and_defaults_have_no_filter():
    assert resolve_period(PeriodChoice(kind='custom',start='2024-02-29',end='2024-02-29')) == (date(2024,2,29),date(2024,3,1))
    assert resolve_items(['Penjualan per model\nurut tertinggi'],TemplateSettings())['items'][0]['template_scope']['start'] is None


def test_shared_period_with_question_exception():
    result = resolve_items(['Penjualan','Servis seluruh periode'],TemplateSettings(period={'kind':'3_months'},question_options=[{}, {'period':{'kind':'question'}}]),date(2026,1,3))
    assert result['items'][0]['template_scope']['start'] == '2025-11-01'
    assert result['items'][1]['template_scope']['start'] is None


def test_comparison_conflict_not_silently_replaced():
    with pytest.raises(HTTPException) as caught:
        resolve_items(['Bandingkan penjualan 2024 vs 2025'],TemplateSettings(period={'kind':'month'}))
    assert caught.value.detail['conflicts'][0]['can_replace'] is False


def test_form_changes_time_grain_only_and_projects_date_bounds():
    item = resolve_items(['Penjualan per model'],TemplateSettings(period={'kind':'custom','start':'2024-01-01','end':'2024-02-29'},grain='month'))['items'][0]
    spec=apply_scope(request_context(item['question'],item['question']),item['template_scope'])
    assert 'model' in spec['dimensions'] and 'month' in spec['dimensions']
    assert spec['date_range']['end_exclusive'] == '2024-03-01'
    assert project_request_context(spec,'sub_mobil','Penjualan')['date_range'] == spec['date_range']


def test_equivalent_relative_period_and_iso_range_do_not_need_override():
    today=date(2026,10,13)
    assert resolve_items(['Penjualan hari ini'],TemplateSettings(period={'kind':'today'}),today)['items']
    assert resolve_items(['Penjualan 2024-01-01 sampai 2025-01-01'],TemplateSettings(period={'kind':'custom','start':'2024-01-01','end':'2025-01-01'}),today)['items']


def test_new_month_dimension_uses_canonical_contract_and_keeps_date_on_followup():
    from app.services.vanna_request_state import inherit_request
    scope=resolve_items(['Penjualan'],TemplateSettings(period={'kind':'custom','start':'2024-01-01','end':'2024-02-29'},grain='day'))['items'][0]['template_scope']
    prior=apply_scope(request_context('Penjualan','Penjualan'),scope)
    follow=inherit_request(request_context('perbulan','Penjualan perbulan'),prior,'perbulan')
    assert follow['date_range']==prior['date_range']
    assert follow['template_scope']['grain']=='month' and 'month' in follow['dimensions']
    assert 'date_range' not in inherit_request(request_context('lupakan, pembelian 2025','lupakan, pembelian 2025'),prior,'lupakan, pembelian 2025')


def test_new_topic_keeps_only_current_invocation_form_scope():
    from app.services.chat_deadline import request_state
    from app.services.vanna_request_state import apply_interpretation, RequestInterpretation
    scope=resolve_items(['Penjualan'],TemplateSettings(period={'kind':'today'}))['items'][0]['template_scope']
    prior=apply_scope(request_context('Penjualan','Penjualan'),scope)
    interpretation=RequestInterpretation(action='new_topic')
    assert 'date_range' not in apply_interpretation(prior,interpretation)
    token=request_state.set({'template_scope':scope})
    try:
        assert apply_interpretation(prior,interpretation)['date_range']==prior['date_range']
    finally:request_state.reset(token)


def test_partial_range_conflicts_with_explicit_full_year_until_confirmed():
    settings=TemplateSettings(period={'kind':'custom','start':'2024-01-01','end':'2024-02-29'})
    with pytest.raises(HTTPException):resolve_items(['Penjualan tahun 2024'],settings)
    settings=TemplateSettings.model_validate({**settings.model_dump(),'question_options':[{'replace_explicit':True}]})
    assert resolve_items(['Penjualan tahun 2024'],settings)['items'][0]['template_scope']['end_exclusive']=='2024-03-01'
    assert resolve_items(['Penjualan tahun 2024'],TemplateSettings(period={'kind':'custom','start':'2024-01-01','end':'2024-12-31'}))['items']


def test_template_month_labels_do_not_cut_supported_iso_date_ranges():
    import json
    from pathlib import Path
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    fixture=json.loads((Path(__file__).parent/'fixtures/template_purchase_summary.json').read_text(encoding='utf-8'))
    diagnostics={}
    result=_ringkasan_vanna_sdk_aman('Jumlah transaksi pembelian',fixture['summary'],fixture['rows'],2,columns=fixture['columns'],sql=fixture['sql'],diagnostics=diagnostics)
    assert result==fixture['summary']
    assert diagnostics['decision']=='accepted'
    wrong=fixture['summary'].replace('198','99999')
    assert _ringkasan_vanna_sdk_aman('Jumlah transaksi pembelian',wrong,fixture['rows'],2,columns=fixture['columns'],sql=fixture['sql'])!=wrong


def test_short_dates_require_unique_source_year_and_every_day_is_evidenced():
    from app.services.summary_evidence import remove_supported_dates
    sql="SELECT tanggal FROM untt_penjualan WHERE tanggal >= '2024-01-01' AND tanggal < '2024-03-01'"
    rows=[['2024-01-13'],['2024-01-15'],['2024-02-27'],['2024-02-28'],['2024-02-29']]
    text='13, 15 Jan masing-masing 6 unit; 27\u201329 Feb.'
    checked,matches=remove_supported_dates(text,sql,['tanggal'],rows)
    assert len(matches)==2 and '13' not in checked and '27' not in checked
    assert remove_supported_dates('13 & 15 Jan 2024',sql,['tanggal'],rows)[0]==' [tanggal dari bukti] '
    for wrong in ('13, 16 Jan','27\u201330 Feb','13 Jan 2025','13 & 15 Jan 2025'):
        assert remove_supported_dates(wrong,sql,['tanggal'],rows)[0]==wrong
    assert remove_supported_dates('13 Jan',sql,['tanggal'],rows+[['2025-01-13']])[0]=='13 Jan'


def test_negative_zero_explanation_is_not_a_claim_of_zero_revenue():
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    good='Hasil tanpa baris bukan nilai Rp 0. Total yang tampil Rp 100.'
    kwargs={'columns':['amount'],'sql':'SELECT SUM(hjakhir) AS amount FROM untt_penjualan'}
    assert _ringkasan_vanna_sdk_aman('penjualan',good,[[100]],1,**kwargs)==good
    wrong='Total omzet Rp 0.'
    assert _ringkasan_vanna_sdk_aman('penjualan',wrong,[[100]],1,**kwargs)!=wrong


def test_actual_daily_followup_summary_keeps_evidenced_dates_and_rejects_wrong_total():
    import json
    from pathlib import Path
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    f=json.loads((Path(__file__).parent/'fixtures/template_daily_summary.json').read_text(encoding='utf-8'))
    kwargs={'columns':f['columns'],'sql':f['sql']}
    assert _ringkasan_vanna_sdk_aman('perhari',f['summary'],f['rows'],len(f['rows']),**kwargs)==f['summary']
    wrong=f['summary'].replace('147 unit','99999 unit')
    assert _ringkasan_vanna_sdk_aman('perhari',wrong,f['rows'],len(f['rows']),**kwargs)!=wrong


def test_rejected_summary_describes_physical_month_groups_not_dealer_keyword():
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    answer=_ringkasan_vanna_sdk_aman('pembelian unit dealer','Jumlah 99999', [['2024-01',59]],1,
        columns=['bulan','jumlah'],sql="SELECT to_char(tglinvoice,'YYYY-MM') AS bulan,COUNT(*) AS jumlah FROM untt_pembelian GROUP BY 1")
    assert 'Rincian per bulan' in answer and 'dealer' not in answer


def test_formatting_keeps_existing_truncation_grain_and_non_time_dimensions():
    from app.services.result_semantics import result_column_metadata
    sql="SELECT to_char(date_trunc('month',tanggal),'YYYY-MM-DD') AS period, nama AS model FROM untt_penjualan"
    metadata=result_column_metadata(sql,['period','model'])
    assert metadata['period']['period_unit']=='month'
    assert metadata['model']['kind']=='dimension' and 'period_unit' not in metadata['model']


def test_native_dimension_refinement_can_release_inherited_grain_without_losing_dates():
    from app.services.vanna_request_state import apply_interpretation,RequestInterpretation
    scope=resolve_items(['Penjualan per model'],TemplateSettings(period={'kind':'custom','start':'2024-01-01','end':'2024-02-29'},grain='month'))['items'][0]['template_scope']
    prior=apply_scope(request_context('Penjualan per model','Penjualan per model'),scope)
    result=apply_interpretation(prior,RequestInterpretation(dimensions=['model']))
    assert result['dimensions']==['model'] and result['template_scope']['grain']=='question'
    assert result['date_range']==prior['date_range']
    daily=apply_interpretation(prior,RequestInterpretation(dimensions=['model','day']))
    assert daily['template_scope']['grain']=='day' and daily['dimensions']==['model','day']


def test_current_confirmed_form_grain_remains_authoritative_on_first_invocation():
    from app.services.chat_deadline import request_state
    from app.services.vanna_request_state import apply_interpretation,RequestInterpretation
    scope=resolve_items(['Penjualan per model'],TemplateSettings(grain='month'))['items'][0]['template_scope']
    token=request_state.set({'template_scope':scope})
    try:
        prior=apply_scope(request_context('Penjualan per model','Penjualan per model'),scope)
        assert apply_interpretation(prior,RequestInterpretation(dimensions=['model']))['dimensions']==['model','month']
    finally:request_state.reset(token)


def test_matching_date_endpoints_never_replace_two_date_comparison():
    for end in ('2025-01-01','2024-02-01'):
        settings=TemplateSettings(period={'kind':'custom','start':'2024-01-01','end':end},question_options=[{'replace_explicit':True}])
        with pytest.raises(HTTPException) as caught:
            resolve_items([f'Bandingkan penjualan 2024-01-01 vs {end}'],settings)
        assert caught.value.detail['conflicts'][0]['can_replace'] is False


def test_optional_controls_cannot_collapse_date_or_month_comparisons():
    for question,grain in [('Bandingkan penjualan 01/01/2024 vs 01/02/2024','month'),('Bandingkan penjualan Januari vs Februari 2024','year')]:
        with pytest.raises(HTTPException) as caught:
            resolve_items([question],TemplateSettings(grain=grain,question_options=[{'replace_explicit':True}]))
        assert caught.value.detail['conflicts'][0]['can_replace'] is False
        assert resolve_items([question],TemplateSettings())['items']
