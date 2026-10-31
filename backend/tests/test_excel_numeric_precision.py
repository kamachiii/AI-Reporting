import io
from decimal import Decimal
import openpyxl
import pytest
from app.services.report_exporter import generate_excel_report, _parse_numeric


def sheet(rows,columns,metadata=None):
    return openpyxl.load_workbook(io.BytesIO(generate_excel_report('Presisi','FIX_PG',rows=rows,columns=columns,column_metadata=metadata))).active


def test_excel_displays_source_fraction_for_money_and_fractional_quantities():
    ws=sheet([[2024,Decimal('350000000.1234'),Decimal('1.25')],[2025,0,4]],['tahun','omzet','qty'])
    assert Decimal(str(ws['B6'].value))==Decimal('350000000.1234')
    assert '#,##0.####' in ws['B6'].number_format
    assert ws['C6'].number_format=='#,##0.##'
    assert ws['C7'].number_format=='#,##0'
    assert ws['A6'].number_format=='0'


@pytest.mark.parametrize('value',[Decimal('1E-400'),Decimal('1E400'),10**400,True,False])
def test_unrepresentable_numbers_and_booleans_are_not_coerced_to_float(value):
    assert _parse_numeric(value)==(False,None)


def test_boolean_cells_preserve_their_type_and_null_stays_distinct_from_zero():
    ws=sheet([[True,0],[False,None]],['batal','omzet'])
    assert ws['A6'].value is True and ws['A7'].value is False
    assert ws['A6'].data_type=='b' and ws['A7'].data_type=='b'
    assert ws['B6'].value==0 and ws['B7'].value is None
    assert 'NULL' in ws['B7'].comment.text


def test_canonical_numeric_text_is_not_mistaken_for_localized_thousands():
    assert _parse_numeric('1.234')==(True,1.234)
    assert _parse_numeric('Rp 1.234')==(True,1234.0)
    assert _parse_numeric('Rp1.234')==(True,1234.0)
    assert _parse_numeric('-RP 1.234')==(True,-1234.0)
    assert _parse_numeric('14.563.500,50')==(True,14563500.5)
    assert _parse_numeric('001')==(False,None)


def test_tiny_numeric_cells_do_not_display_as_zero():
    ws=sheet([[Decimal('1E-25')]],['nominal'])
    assert ws['A6'].value==1e-25
    assert 'E+' in ws['A6'].number_format


def test_excel_does_not_plot_unrepresentable_metric_text_as_zero():
    ws=sheet([['A',1],['B',2],['C',3],['D',Decimal('1E-400')]],['model','nominal'])
    assert ws['B9'].value=='1E-400'
    assert not ws._charts
    assert any('presisi' in str(row[0]).lower() for row in ws.values)
def test_incomplete_answer_export_retains_notice_and_disables_claim_like_chart():
    import io
    from openpyxl import load_workbook
    from app.services.report_exporter import generate_excel_report
    notice='Hasil query terakhir; jawaban belum selesai.'
    book=load_workbook(io.BytesIO(generate_excel_report('Permintaan','FIX_PG',
        rows=[[2024,3,7]],columns=['tahun','bulan','omzet'],report_notice=notice)))
    ws=book.active
    assert ws['A4'].value==notice
    assert list(ws.values)[5][:3]==(2024,'Maret',7) or list(ws.values)[5][:3]==(2024,'Maret 2024',7)
    assert not ws._charts
