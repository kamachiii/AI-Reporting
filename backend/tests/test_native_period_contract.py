from app.services.vanna_context import request_context, project_request_context, merge_projected_source_choices
from app.services.vanna_request_state import RequestInterpretation, apply_interpretation, inherit_request
from app.services.public_result_scope import public_result_scope


def context(text='Penjualan Januari 2024'):
    return request_context(text,text)


def test_native_month_label_is_an_exact_month_not_a_year_string():
    result=apply_interpretation(context(),RequestInterpretation(periods=['2024-01']))
    domain=result['domains']['penjualan']
    assert domain['periods']==['2024']
    assert domain['date_range']=={'start':'2024-01-01','end_exclusive':'2024-02-01'}
    assert domain['period_kind']=='date_range'


def test_coarse_year_metadata_retains_more_precise_existing_bounds_and_kind():
    result=apply_interpretation(context(),RequestInterpretation(periods=['2024']))
    assert result['domains']['penjualan']['period_kind']=='date_range'
    assert result['domains']['penjualan']['date_range']['end_exclusive']=='2024-02-01'


def test_disjoint_months_are_not_expanded_to_the_gap_between_them():
    result=apply_interpretation(context(),RequestInterpretation(periods=['2024-01','2024-03']))
    domain=result['domains']['penjualan']
    assert domain['periods']==['2024'] and domain['period_kind']=='comparison_ranges'
    assert 'date_range' not in domain
    assert domain['date_ranges']==[{'start':'2024-01-01','end_exclusive':'2024-02-01'},
                                  {'start':'2024-03-01','end_exclusive':'2024-04-01'}]


def test_mixed_year_and_month_keep_different_granularity():
    result=apply_interpretation(context(),RequestInterpretation(periods=['2023','2024-02']))
    domain=result['domains']['penjualan']
    assert domain['periods']==['2023','2024']
    assert domain['date_ranges']==[{'start':'2023-01-01','end_exclusive':'2024-01-01'},
                                  {'start':'2024-02-01','end_exclusive':'2024-03-01'}]


def test_leap_day_is_a_day_range_with_exclusive_end():
    result=apply_interpretation(context(),RequestInterpretation(periods=['2024-02-29']))
    assert result['domains']['penjualan']['date_range']=={'start':'2024-02-29','end_exclusive':'2024-03-01'}
    assert result['domains']['penjualan']['periods']==['2024']


def test_explicit_all_periods_clears_previous_month_constraints():
    result=apply_interpretation(context(),RequestInterpretation(periods=[]))
    domain=result['domains']['penjualan']
    assert domain['all_periods'] is True and not domain.get('date_range') and not domain.get('date_ranges')


def test_omitted_period_does_not_change_bounds():
    previous=context()
    result=apply_interpretation(previous,RequestInterpretation(dimensions=['month','model']))
    assert result['domains']==previous['domains']


def test_target_domain_period_update_does_not_change_other_domain():
    result=apply_interpretation(context('Penjualan dan pembelian Februari 2024'),RequestInterpretation(domain='pembelian',periods=['2024-01']))
    assert result['domains']['penjualan']['date_range']['start']=='2024-02-01'
    assert result['domains']['pembelian']['date_range']['start']=='2024-01-01'
    assert result['domains']['pembelian']['periods']==['2024']


def test_disjoint_ranges_survive_followup_and_tab_projection():
    previous=apply_interpretation(context('Penjualan dan pembelian 2024'),RequestInterpretation(periods=['2024-01','2024-03']))
    followup='Rincikan penjualan dan pembelian perbulan'
    current=inherit_request(request_context(followup,followup),previous,followup)
    child=project_request_context(current,'sub_pembelian','pembelian perbulan')
    assert child['domains']['pembelian']['date_ranges']==previous['domains']['pembelian']['date_ranges']
    assert 'penjualan' not in child['domains']
    assert child['periods']==['2024']


def test_public_scope_keeps_calendar_bounds_without_physical_sources():
    spec=apply_interpretation(context(),RequestInterpretation(periods=['2024-01','2024-03']))
    scope=public_result_scope(spec,'')
    assert scope['periods']==['2024']
    assert scope['date_ranges']==spec['domains']['penjualan']['date_ranges']
    assert 'untt_' not in str(scope) and 'date_source' not in scope


def test_confirmed_child_month_updates_only_its_parent_domain_even_without_source_change():
    parent=context('Penjualan dan pembelian 2024')
    child=project_request_context(parent,'sub_pembelian','Pembelian Januari')
    child=apply_interpretation(child,RequestInterpretation(periods=['2024-01']))
    merge_projected_source_choices(parent,child,'sub_pembelian')
    assert parent['domains']['pembelian']['date_range']['start']=='2024-01-01'
    assert not parent['domains']['penjualan'].get('date_range')
    assert parent['domains']['penjualan']['periods']==['2024']


def test_template_followup_correction_keeps_new_bounds_and_unchanged_domain():
    from app.services.template_scope import apply_scope
    previous=apply_scope(context('Penjualan dan pembelian'),{
        'start':'2024-01-01','end_exclusive':'2024-02-01','grain':'month'})
    question='Koreksi pembelian Februari 2025, penjualan tetap'
    result=inherit_request(context(question),previous,question)
    assert result['domains']['pembelian']['date_range']=={
        'start':'2025-02-01','end_exclusive':'2025-03-01'}
    assert result['domains']['penjualan']['date_range']['start']=='2024-01-01'
    assert 'date_range' not in result and 'template_scope' not in result


def test_native_period_change_releases_old_form_and_survives_later_grain_change():
    from app.services.template_scope import apply_scope
    previous=apply_scope(context(),{
        'start':'2024-01-01','end_exclusive':'2024-02-01','grain':'month'})
    result=apply_interpretation(previous,RequestInterpretation(periods=['2024-03']))
    assert result['domains']['penjualan']['date_range']['start']=='2024-03-01'
    result=apply_interpretation(result,RequestInterpretation(dimensions=['day']))
    assert result['domains']['penjualan']['date_range']['start']=='2024-03-01'
    assert result['dimensions']==['day']


def test_grain_followup_keeps_different_domain_bounds_instead_of_reapplying_old_form():
    from app.services.template_scope import apply_scope
    previous=apply_scope(context('Penjualan dan pembelian'),{
        'start':'2024-01-01','end_exclusive':'2024-02-01','grain':'month'})
    changed=apply_interpretation(previous,RequestInterpretation(domain='pembelian',periods=['2024-03']))
    result=inherit_request(request_context('perhari','Penjualan dan pembelian perhari'),changed,'perhari')
    assert result['domains']['penjualan']['date_range']['start']=='2024-01-01'
    assert result['domains']['pembelian']['date_range']['start']=='2024-03-01'


def test_native_exact_range_removes_old_global_month_window():
    previous=context('Penjualan April sampai Juni 2024')
    result=apply_interpretation(previous,RequestInterpretation(periods=['2024-01','2024-03']))
    assert not result.get('month_window')
    assert public_result_scope(result,'')['date_ranges']==result['domains']['penjualan']['date_ranges']
    assert public_result_scope(result,'')['month_window'] is None


def test_explicit_custom_range_validation_and_current_form_precedence():
    import pytest
    from pydantic import ValidationError
    from app.services.chat_deadline import request_state
    from app.services.template_scope import apply_scope
    for bounds in ({'start':'2024-02-30','end_exclusive':'2024-03-01'},
                   {'start':'2024-03-01','end_exclusive':'2024-02-01'}):
        with pytest.raises(ValidationError):RequestInterpretation(date_ranges=[bounds])
    scope={'start':'2024-02-01','end_exclusive':'2024-03-01','grain':'month'}
    prior=apply_scope(context(),scope)
    token=request_state.set({'template_scope':scope})
    try:
        result=apply_interpretation(prior,RequestInterpretation(periods=['2024-03']))
        assert result['domains']['penjualan']['date_range']['start']=='2024-02-01'
    finally:request_state.reset(token)
