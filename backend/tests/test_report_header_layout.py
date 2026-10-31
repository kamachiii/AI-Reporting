"""Long provenance and questions must remain readable without changing data."""
import io

import openpyxl

from app.services.report_exporter import generate_excel_report


def sheet(question, **kwargs):
    return openpyxl.load_workbook(io.BytesIO(generate_excel_report(
        question, 'FIX_CH', rows=[[2024, 3, 1, 7]],
        columns=['tahun', 'bulan', 'jumlah_unit', 'omzet'], **kwargs))).active


def test_long_question_keeps_its_period_and_final_filter_in_header():
    question = ('Bandingkan penjualan per model, ' * 45) + 'hanya Januari dan Maret 2024; kecualikan retur.'
    ws = sheet(question, result_origin='Hasil tersimpan · Log #91')
    assert ws['A2'].value == 'Kueri: ' + question
    assert ws['A2'].alignment.wrap_text is True
    assert ws.row_dimensions[2].height > 30
    assert any(str(r).startswith('A2:') for r in ws.merged_cells.ranges)
    assert [ws.cell(6, i).value for i in range(1, 5)] == [2024, 'Maret 2024', 1, 7]


def test_long_partial_notice_keeps_all_missing_parts_and_wraps():
    notice = 'Hasil parsial. ' + ', '.join(f'Bagian domain {i} belum tersedia' for i in range(20))
    ws = sheet('Laporan', report_notice=notice)
    assert ws['A4'].value == notice
    assert ws.row_dimensions[4].height > 42
    assert ws['A4'].alignment.wrap_text is True
    assert not ws._charts


def test_single_column_headers_have_readable_width_without_invented_columns():
    content = generate_excel_report('Jumlah transaksi ' * 30, 'FIX_CH',
        rows=[[0]], columns=['jumlah'], report_notice='Hasil parsial, pemeriksaan tambahan belum tersedia.')
    ws = openpyxl.load_workbook(io.BytesIO(content)).active
    assert any(r.min_row == 2 and r.max_col >= 4 for r in ws.merged_cells.ranges)
    assert ws['A5'].value == 'Jumlah' and ws['A6'].value == 0
    assert ws['B5'].value is None and ws['B6'].value is None


def test_header_clock_explicitly_uses_wib(monkeypatch):
    import app.services.report_exporter as exporter
    from datetime import datetime, timedelta, timezone
    clock = []

    class FixedClock:
        @staticmethod
        def now(tz=None):
            clock.append(tz)
            return datetime(2026, 10, 21, 20, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(exporter, 'datetime', FixedClock)
    # Empty data bypasses the unrelated date-cell isinstance check.
    result = exporter.generate_excel_report('Laporan', 'FIX_CH', rows=[], columns=['jumlah'])
    ws = openpyxl.load_workbook(io.BytesIO(result)).active
    assert clock and clock[0] is not None
    assert clock[0].utcoffset(None) == timedelta(hours=7)
    assert '22 October 2026, 03:30 WIB' in ws['A3'].value
