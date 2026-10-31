from datetime import date
import pytest
from pydantic import ValidationError
from fastapi import HTTPException
from app.services.template_scope import PeriodChoice, TemplateSettings, resolve_period, resolve_items


def test_two_months_recompute_after_five_months_without_changing_template():
    choice=PeriodChoice(kind='relative',amount=2,unit='month')
    assert resolve_period(choice,date(2024,2,29))==(date(2024,1,1),date(2024,3,1))
    assert resolve_period(choice,date(2024,7,29))==(date(2024,6,1),date(2024,7,30))
    assert choice.start is None and choice.end is None


def test_two_complete_months_skip_current_partial_month():
    choice=PeriodChoice(kind='relative',amount=2,unit='month',complete=True)
    assert resolve_period(choice,date(2024,3,15))==(date(2024,1,1),date(2024,3,1))
    assert resolve_period(choice,date(2024,8,15))==(date(2024,6,1),date(2024,8,1))


@pytest.mark.parametrize('unit,amount,complete,start,end',[
    ('day',1,False,date(2024,2,29),date(2024,3,1)),
    ('day',10,False,date(2024,2,20),date(2024,3,1)),
    ('week',2,False,date(2024,2,16),date(2024,3,1)),
    ('month',2,False,date(2023,12,1),date(2024,1,16)),
    ('year',2,False,date(2023,1,1),date(2024,3,1)),
    ('year',2,True,date(2022,1,1),date(2024,1,1)),
])
def test_relative_days_weeks_and_calendar_boundaries(unit,amount,complete,start,end):
    today=date(2024,1,15) if unit=='month' else date(2024,2,29)
    assert resolve_period(PeriodChoice(kind='relative',unit=unit,amount=amount,complete=complete),today)==(start,end)


def test_fixed_date_range_remains_fixed_and_relative_snapshot_is_frozen_per_run():
    fixed=PeriodChoice(kind='custom',start=date(2024,1,1),end=date(2024,2,29))
    assert resolve_period(fixed,date(2024,7,29))==(date(2024,1,1),date(2024,3,1))
    settings=TemplateSettings(period=PeriodChoice(kind='relative',amount=2,unit='month'),grain='month')
    first=resolve_items(['Penjualan per model'],settings,date(2024,2,29))
    later=resolve_items(['Penjualan per model'],settings,date(2024,7,29))
    assert first['items'][0]['template_scope']['start']=='2024-01-01'
    assert later['items'][0]['template_scope']['start']=='2024-06-01'
    assert first['preview_fingerprint']!=later['preview_fingerprint']
    assert first['items'][0]['template_scope']['grain']=='month'


@pytest.mark.parametrize('options',[{'amount':0},{'amount':2.5},{'unit':'invalid'},{'unit':'day','complete':True}])
def test_relative_invalid_values_are_not_silently_coerced(options):
    with pytest.raises(ValidationError): PeriodChoice(kind='relative',**options)


def test_relative_form_and_text_must_agree_without_losing_comparisons():
    settings=TemplateSettings(period=PeriodChoice(kind='relative',amount=2,unit='month'))
    assert resolve_items(['Penjualan 2 bulan terakhir'],settings,date(2024,7,15))['items'][0]['template_scope']['start']=='2024-06-01'
    for question in ('Penjualan 3 bulan terakhir','Bandingkan penjualan 2023 vs 2024'):
        with pytest.raises(HTTPException) as error:
            resolve_items([question],settings,date(2024,7,15))
        assert error.value.status_code==422


def test_form_can_resolve_complete_month_ambiguity_but_not_override_explicit_complete_text():
    full=TemplateSettings(period=PeriodChoice(kind='relative',amount=2,unit='month',complete=True))
    assert resolve_items(['Penjualan 2 bulan terakhir'],full,date(2024,7,15))['items'][0]['template_scope']['start']=='2024-05-01'
    current=TemplateSettings(period=PeriodChoice(kind='relative',amount=2,unit='month'))
    with pytest.raises(HTTPException):
        resolve_items(['Penjualan 2 bulan lengkap terakhir'],current,date(2024,7,15))
