"""Unit test untuk layanan ekspor Excel berformat + native chart (report_exporter.py)."""
import io
import openpyxl
import pytest
from decimal import Decimal
from app.services.report_exporter import generate_excel_report, _parse_numeric, _is_currency_column, _sel_teks_aman


def test_excel_retains_high_precision_numbers_as_exact_text():
    values=['1234567890123456.78901234','9007199254740993']
    content=generate_excel_report('Presisi database','FIX_SS',rows=[values],columns=['nominal','big_number'])
    sheet=openpyxl.load_workbook(io.BytesIO(content)).active
    assert sheet['A6'].value==values[0] and sheet['A6'].data_type=='s'
    assert sheet['B6'].value==values[1] and sheet['B6'].data_type=='s'
    assert _parse_numeric(Decimal(values[0]))==(False,None)


@pytest.mark.parametrize('columns', [['year','model','quantity','amount'],['model','quantity','year','amount']])
def test_excel_does_not_connect_models_with_repeated_periods(columns):
    data=[dict(year=2024,model='A',quantity=5,amount=100),dict(year=2025,model='A',quantity=3,amount=80),dict(year=2024,model='OTHER',quantity=2,amount=40)]
    ws=openpyxl.load_workbook(io.BytesIO(generate_excel_report('pembelian','TST_01',rows=data,columns=columns))).active
    assert not ws._charts
    assert any('Grafik otomatis' in str(row[0]) for row in ws.values)
    actual = list(ws.values)[5:8]
    assert [r[:len(columns)] for r in actual]==[tuple(r[c] for c in columns) for r in data]
    assert all(value is None for row in actual for value in row[len(columns):])


def test_excel_does_not_combine_money_and_quantity_in_one_axis():
    meta={'quantity':{'kind':'quantity'},'amount':{'kind':'money'}}
    ws=openpyxl.load_workbook(io.BytesIO(generate_excel_report('jumlah dan nilai','TST_01',rows=[[2024,5,100],[2025,3,80]],columns=['year','quantity','amount'],column_metadata=meta))).active
    assert len(ws._charts)==2
    assert all(len(chart.series)==1 for chart in ws._charts)
    assert ws._charts[0].series[0].val.numRef.f.endswith('$B$6:$B$7')
    assert ws._charts[1].series[0].val.numRef.f.endswith('$C$6:$C$7')


def test_excel_calendar_aliases_use_verified_metadata():
    meta={'yr':{'kind':'dimension','period_unit':'year'},'mo':{'kind':'dimension','period_unit':'month'},'n':{'kind':'quantity'}}
    ws=openpyxl.load_workbook(io.BytesIO(generate_excel_report('bulanan','TST_01',rows=[[2024,1,5],[2024,2,6],[2024,3,7]],columns=['yr','mo','n'],column_metadata=meta))).active
    assert ws['B6'].value=='Januari 2024'
    assert ws['A6'].value==2024 and ws['A6'].number_format=='0'
    assert len(ws._charts)==1 and len(ws._charts[0].series)==1
    assert ws._charts[0].series[0].val.numRef.f.endswith('$C$6:$C$8')


def test_excel_lineage_labels_money_and_quantity_without_alias_guessing():
    from app.services.result_semantics import result_column_metadata
    columns=['bulan','x','y','z']
    sql="SELECT EXTRACT(MONTH FROM tglinvoice) AS bulan,COUNT(*) AS x,SUM(hpunit) AS y,SUM(hpdpp) AS z FROM untt_pembelian GROUP BY 1"
    data=generate_excel_report('pembelian 2023','TST_01',rows=[[1,104,26636947500,23997250000]],columns=columns,column_metadata=result_column_metadata(sql,columns))
    ws=openpyxl.load_workbook(io.BytesIO(data)).active
    assert ws['C5'].value=='Nilai Pembelian Tercatat'
    assert ws['D5'].value=='DPP Pembelian'
    assert ws['C6'].value==26636947500 and 'Rp' in ws['C6'].number_format
    assert ws['B6'].value==104 and 'Rp' not in ws['B6'].number_format


@pytest.mark.parametrize('value,column,year,expected', [
    (1, 'month', None, 'Januari'), (12, 'bulan', None, 'Desember'),
    ('02', 'bln', 2024, 'Februari 2024'),
    (Decimal('1.000000'), 'month', Decimal('2024.000000'), 'Januari 2024'),
    ('2016-08-01T00:00:00', 'month', None, 'Agustus 2016'),
    ('2024-01-01T00:00:00+07:00', 'periode_bulan', None, 'Januari 2024'),
    ('2023-12', 'month_period', None, 'Desember 2023'),
    ('August 2024', 'month', None, 'Agustus 2024'),
    (0, 'month', None, None), (13, 'month', None, None),
    (None, 'month', None, None), (True, 'month', None, None),
    ('2024-02-31', 'month', None, None),
    (1, 'unit_terjual', None, None), (1, 'jumlah_bulan', None, None),
    (1, 'month_id', None, None), ('2024-01-01', 'tanggal', None, None),
])
def test_month_labels_only_for_calendar_dimensions(value, column, year, expected):
    from app.services.report_exporter import _month_label
    assert _month_label(value, column, year) == expected


def test_excel_month_names_headers_and_native_chart_exclude_year_metric():
    rows = [[2023, 1, 68], [2024, 1, 100], [2024, 2, 47]]
    excel = generate_excel_report('tren bulanan', 'TST_01', None, rows, ['year','month','unit_terjual'])
    ws = openpyxl.load_workbook(io.BytesIO(excel)).active
    assert ws['A5'].value == 'Tahun'
    assert ws['B5'].value == 'Bulan'
    assert ws['B6'].value == 'Januari 2023'
    assert ws['B7'].value == 'Januari 2024'
    assert ws['B8'].value == 'Februari 2024'
    assert ws['A6'].number_format == '0'
    assert ws['C7'].value == 100
    assert len(ws._charts[0].series) == 1
    assert '$B$6:$B$8' in ws._charts[0].series[0].cat.strRef.f
    assert rows == [[2023,1,68],[2024,1,100],[2024,2,47]]


def test_parse_numeric_indonesian_and_raw():
    assert _parse_numeric(100) == (True, 100.0)
    assert _parse_numeric(25.5) == (True, 25.5)
    assert _parse_numeric("Rp 14.563.500") == (True, 14563500.0)
    assert _parse_numeric("14.563.500,50") == (True, 14563500.5)
    assert _parse_numeric("73") == (True, 73.0)
    assert _parse_numeric("FOUR BEST SYNERGY")[0] is False
    assert _parse_numeric(None)[0] is False


def test_is_currency_column():
    assert _is_currency_column("total_omzet") is True
    assert _is_currency_column("harga_jual") is True
    assert _is_currency_column("ar_leasing") is True
    assert _is_currency_column("nilai_transaksi") is True
    assert _is_currency_column("total_nominal") is True
    assert _is_currency_column("jumlah_unit") is False
    assert _is_currency_column("kuartal") is False
    assert _is_currency_column("kuantiti_part_terjual") is False
    assert _is_currency_column("total_transaksi") is False
    assert _is_currency_column("total_pkb") is False


def _get_chart_title_text(chart) -> str:
    """Helper untuk mengambil teks title dari openpyxl chart title object."""
    if hasattr(chart.title, 'tx') and chart.title.tx and chart.title.tx.rich:
        return chart.title.tx.rich.p[0].r[0].t
    return str(chart.title)


def test_generate_excel_with_time_series_chart():
    rows = [
        {"kuartal": "Q1", "unit_terjual": 129, "total_omzet": 25735500000},
        {"kuartal": "Q2", "unit_terjual": 73, "total_omzet": 14563500000},
        {"kuartal": "Q3", "unit_terjual": 83, "total_omzet": 16558500000},
        {"kuartal": "Q4", "unit_terjual": 65, "total_omzet": 12967500000},
    ]
    columns = ["kuartal", "unit_terjual", "total_omzet"]
    excel_bytes = generate_excel_report(
        question="performa penjualan per kuartal 2025",
        branch_code="TST_01",
        tab_name="Unit Kendaraan",
        rows=rows,
        columns=columns
    )
    assert isinstance(excel_bytes, bytes)
    assert len(excel_bytes) > 2000

    # Verifikasi dapat dibaca openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
    ws = wb.active
    assert ws.title == "Laporan Eksekutif"
    assert ws['A1'].value == "DMS AI PLATFORM — LAPORAN EKSEKUTIF"
    # Memeriksa baris data terisi
    assert ws['A5'].value == "Kuartal"
    assert ws['B5'].value == "Unit Terjual"
    assert ws['C5'].value == "Total Omzet"
    assert ws['A6'].value == "Q1"
    assert ws['B6'].value == 129.0
    assert ws['C6'].value == 25735500000.0

    # Memeriksa chart tersemat
    assert len(ws._charts) > 0
    chart = ws._charts[0]
    assert "Unit Kendaraan" in _get_chart_title_text(chart)


def test_generate_excel_categorical_comparison():
    rows = [
        {"customer": "PT Surya", "total_pembelian": 1500000000},
        {"customer": "CV Maju", "total_pembelian": 850000000},
        {"customer": "Bpk Budi", "total_pembelian": 450000000},
    ]
    columns = ["customer", "total_pembelian"]
    excel_bytes = generate_excel_report(
        question="top 3 customer 2025",
        branch_code="TST_01",
        tab_name=None,
        rows=rows,
        columns=columns
    )
    wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
    ws = wb.active
    assert len(ws._charts) > 0
    assert _get_chart_title_text(ws._charts[0]) == "Grafik Perbandingan"


def test_generate_excel_empty_rows():
    excel_bytes = generate_excel_report(
        question="cek data kosong",
        branch_code="TST_01",
        tab_name=None,
        rows=[],
        columns=["id", "nama"]
    )
    wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
    ws = wb.active
    assert ws['A5'].value == "Id"
    assert ws['B5'].value == "Nama"


def test_sel_teks_aman_netralisasi_formula():
    """Formula injection Excel: sel =+-@ di-escape; normal lolos; dipotong."""
    assert _sel_teks_aman("=CMD|'/C calc'!A0").startswith("'=")
    assert _sel_teks_aman("+SUM(A1:A2)").startswith("'+")
    assert _sel_teks_aman("-2+3").startswith("'-")
    assert _sel_teks_aman("@HYPERLINK(x)").startswith("'@")
    assert _sel_teks_aman("BANDUNG") == "BANDUNG"
    assert _sel_teks_aman("Rp 1000") == "Rp 1000"
    assert len(_sel_teks_aman("x" * 600)) == 500


def test_generate_excel_netralisasi_formula_di_sel():
    rows = [{"nama": "=HYPERLINK(\"http://evil\")", "kota": "BANDUNG"}]
    excel_bytes = generate_excel_report(
        question="=Q jahat", branch_code="TST_01", tab_name="Tab",
        rows=rows, columns=["nama", "kota"])
    wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
    ws = wb.active
    vals = [c.value for row in ws.iter_rows(min_row=6, max_row=6) for c in row][:2]
    assert all(isinstance(v, str) and not v[:1] in ("=", "+", "-", "@") for v in vals)


def test_endpoint_export_excel(monkeypatch):
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value=None))
    monkeypatch.setattr('app.routers.chat.get_core_pool', AsyncMock(return_value=pool))
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.security import require_user_role

    client = TestClient(app)
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 99,
        "username": "tester01",
        "role": "user",
        "allowed_branches": ["TST_01"]
    }

    payload = {
        "branch_code": "TST_01",
        "question": "penjualan kuartal 2025",
        "tab_name": "Unit Kendaraan",
        "rows": [{"kuartal": "Q1", "omzet": 50000000}],
        "columns": ["kuartal", "omzet"]
    }
    response = client.post("/chat/export-excel", json=payload)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert "attachment; filename=" in response.headers["content-disposition"]
    assert len(response.content) > 1000

    # Cabang tidak diizinkan -> 403
    payload["branch_code"] = "CABANG_LAIN"
    bad_resp = client.post("/chat/export-excel", json=payload)
    assert bad_resp.status_code == 403

    # Uji coba payload dengan rows berupa list of lists
    payload_lists = {
        "branch_code": "TST_01",
        "question": "penjualan kuartal 2025",
        "tab_name": "Unit Kendaraan",
        "rows": [[1, 129, 25735500000, 199500000], [2, 73, 14563500000, 199500000]],
        "columns": ["kuartal", "jumlah_unit_terjual", "total_omzet_penjualan", "rata_rata_harga_jual_unit"]
    }
    resp_lists = client.post("/chat/export-excel", json=payload_lists)
    assert resp_lists.status_code == 200
    assert len(resp_lists.content) > 1000

    # Batas payload: >1000 baris / >50 kolom -> 400
    big = dict(payload_lists, rows=[{"a": 1}] * 1001, columns=["a"])
    assert client.post("/chat/export-excel", json=big).status_code == 400
    wide = dict(payload_lists, rows=[{"a": 1}],
                columns=[f"c{i}" for i in range(51)])
    assert client.post("/chat/export-excel", json=wide).status_code == 400

    app.dependency_overrides.clear()


def test_parse_numeric_decimal():
    from decimal import Decimal
    assert _parse_numeric(Decimal("1500000.50")) == (True, 1500000.5)
    assert _parse_numeric(Decimal("-250.00")) == (True, -250.0)


def test_generate_excel_multi_tab():
    tabs = [
        {
            "tab_name": "Penjualan Unit",
            "columns": ["bulan", "unit", "total_omzet"],
            "rows": [
                {"bulan": "Jan", "unit": 10, "total_omzet": 2500000000},
                {"bulan": "Feb", "unit": 12, "total_omzet": 3000000000},
            ]
        },
        {
            "tab_name": "Jasa Servis",
            "columns": ["kategori", "pkb", "total_biaya"],
            "rows": [
                {"kategori": "Periodic", "pkb": 50, "total_biaya": 75000000},
                {"kategori": "General", "pkb": 30, "total_biaya": 45000000},
            ]
        },
        {
            "tab_name": "Suku Cadang",
            "columns": ["kode", "nama_part", "qty", "total_harga"],
            "rows": [
                {"kode": "OIL01", "nama_part": "Oli Mesin", "qty": 100, "total_harga": 15000000},
            ]
        }
    ]
    excel_bytes = generate_excel_report(
        question="kinerja 3S kuartal 1",
        branch_code="TST_01",
        tabs=tabs
    )
    assert isinstance(excel_bytes, bytes)
    assert len(excel_bytes) > 3000
    wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
    sheet_names = wb.sheetnames
    assert len(sheet_names) == 3
    assert "Penjualan Unit" in sheet_names
    assert "Jasa Servis" in sheet_names
    assert "Suku Cadang" in sheet_names


def test_endpoint_export_excel_multi_tab(monkeypatch):
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value=None))
    monkeypatch.setattr('app.routers.chat.get_core_pool', AsyncMock(return_value=pool))
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.security import require_user_role

    client = TestClient(app)
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 99,
        "username": "tester01",
        "role": "user",
        "allowed_branches": ["TST_01"]
    }

    payload = {
        "branch_code": "TST_01",
        "question": "kinerja 3S",
        "tabs": [
            {
                "tab_name": "Penjualan",
                "columns": ["bulan", "omzet"],
                "rows": [{"bulan": "Jan", "omzet": 100000000}]
            },
            {
                "tab_name": "Servis",
                "columns": ["bulan", "omzet"],
                "rows": [{"bulan": "Jan", "omzet": 50000000}]
            }
        ]
    }
    resp = client.post("/chat/export-excel", json=payload)
    assert resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(resp.content))
    assert len(wb.sheetnames) == 2
    assert "Penjualan" in wb.sheetnames
    assert "Servis" in wb.sheetnames

    app.dependency_overrides.clear()


def _owned_export_client(monkeypatch, answer):
    import json
    from unittest.mock import AsyncMock
    from fastapi.testclient import TestClient
    import app.routers.chat as chat_router
    from app.main import app
    from app.core.security import require_user_role

    class Core:
        async def fetchrow(self, sql, *args):
            assert args == (answer['query_id'], 99, 'TST_01')
            return {'generated_sql': answer.get('sql'), 'ai_json_filter': {},
                    'prompt_text': answer['question']}

        async def fetch(self, sql, *args):
            assert 'JOIN conversations' in sql and args[:2] == (99, 'TST_01')
            return [{'id': 7, 'conversation_id': 1, 'content': json.dumps(answer)}]

    monkeypatch.setattr(chat_router, 'get_core_pool', AsyncMock(return_value=Core()))
    executor = AsyncMock(side_effect=AssertionError('Export must not execute tenant SQL'))
    monkeypatch.setattr(chat_router, '_eksekusi_sql_ekspor', executor)
    app.dependency_overrides[require_user_role] = lambda: {
        'user_id': 99, 'username': 'tester01', 'role': 'user', 'allowed_branches': ['TST_01']}
    return TestClient(app), executor


def test_endpoint_export_excel_with_sql(monkeypatch):
    from app.main import app
    answer = {'query_id': 41, 'question': 'daftar mobil',
              'sql': 'SELECT id, nama FROM untm_tipe LIMIT 500',
              'columns': ['id', 'nama'], 'rows': [[1, 'Mobil A']]}
    client, executor = _owned_export_client(monkeypatch, answer)
    try:
        resp = client.post('/chat/export-excel', json={
            'branch_code': 'TST_01', 'query_id': 41, 'sql': answer['sql'],
            'columns': ['id', 'nama'], 'rows': [[999, 'BROWSER']]})
        assert resp.status_code == 200, resp.text
        ws = openpyxl.load_workbook(io.BytesIO(resp.content)).active
        assert ws['A6'].value == 1 and ws['B6'].value == 'Mobil A'
        executor.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


def test_endpoint_export_excel_multi_tab_snapshot_never_failsoft_to_client(monkeypatch):
    from app.main import app
    tabs = [
        {'id': 'sales', 'title': 'Unit Kendaraan', 'sql': 'SELECT bulan, omzet FROM untt_penjualan',
         'columns': ['bulan', 'omzet'], 'rows': [['Jan', 500000000]]},
        {'id': 'service', 'title': 'Jasa Servis Bengkel', 'sql': 'SELECT nomor FROM srvt_wo',
         'columns': ['nomor'], 'rows': []},
        {'id': 'parts', 'title': 'Suku Cadang & Sparepart', 'sql': 'SELECT part, stok FROM srvt_stockparts',
         'columns': ['part', 'stok'], 'rows': [['Filter Oli', 45]]},
    ]
    answer = {'query_id': 42, 'question': 'Laporan Kinerja 3S Dealer 2025',
              'sql': tabs[0]['sql'], 'is_multi_tab': True, 'tabs': tabs}
    client, executor = _owned_export_client(monkeypatch, answer)
    try:
        resp = client.post('/chat/export-excel', json={'branch_code': 'TST_01', 'query_id': 42,
            'tabs': [{'id': t['id'], 'rows': [['WO-FALLBACK-001', 250000]],
                      'columns': ['nomor', 'biaya']} for t in tabs]})
        assert resp.status_code == 200, resp.text
        wb = openpyxl.load_workbook(io.BytesIO(resp.content))
        assert wb.sheetnames == [t['title'] for t in tabs]
        assert wb.worksheets[0]['B6'].value == 500000000
        assert wb.worksheets[1]['A6'].value is None
        assert wb.worksheets[2]['A6'].value == 'Filter Oli'
        executor.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


def test_validasi_readonly_ast_vanna_rejects_cte_mutations():
    """Keamanan AST: CTE yang memuat mutasi data (DELETE, UPDATE, INSERT) wajib ditolak keras."""
    from app.services.vanna_engine import validasi_readonly_ast_vanna
    from app.services.sql_guard import SqlGuardError
    import pytest

    malicious_ctes = [
        "WITH deleted AS (DELETE FROM users RETURNING *) SELECT * FROM deleted",
        "WITH updated AS (UPDATE users SET role = 'admin' RETURNING *) SELECT * FROM updated",
        "WITH inserted AS (INSERT INTO users (id) VALUES (1) RETURNING *) SELECT * FROM inserted",
        "WITH dropped AS (DROP TABLE users) SELECT 1",
    ]

    for q in malicious_ctes:
        with pytest.raises(SqlGuardError):
            validasi_readonly_ast_vanna(q)

    # Valid read-only CTE harus lolos
    valid_cte = "WITH summary AS (SELECT branch_code, SUM(hjakhir) AS total FROM untt_penjualan GROUP BY branch_code) SELECT * FROM summary"
    validasi_readonly_ast_vanna(valid_cte)


def test_endpoint_export_excel_with_query_id_resolution(monkeypatch):
    """Exact owned ID resolves persisted data; hidden SQL is not a new query."""
    from app.main import app
    answer = {'query_id': 42, 'question': 'mobil 42',
              'sql': 'SELECT id, tipe FROM untm_tipe WHERE id = 42',
              'columns': ['id', 'tipe'], 'rows': [[42, 'Avanza G']]}
    client, executor = _owned_export_client(monkeypatch, answer)
    try:
        resp = client.post('/chat/export-excel', json={'branch_code': 'TST_01', 'query_id': 42,
            'sql': '-- [Protected Enterprise SQL Query: Eksekusi Terverifikasi]'})
        assert resp.status_code == 200, resp.text
        assert openpyxl.load_workbook(io.BytesIO(resp.content)).active['A6'].value == 42
        executor.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()
