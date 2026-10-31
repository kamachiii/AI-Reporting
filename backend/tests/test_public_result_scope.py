from app.routers.chat import _mask_sql_if_needed, SQL_DISEMBUNYIKAN


def test_public_scope_keeps_active_tab_period_without_physical_sources():
    response = {'sql': "SELECT SUM(hpunit) AS nilai FROM untt_pembelian WHERE tglinvoice >= '2023-01-01' AND tglinvoice < '2024-01-01'",
                'columns':['nilai'],'rows':[[10]],'row_count':1,
                'request_context':{'periods':['2023','2024'], 'month_window':[4,6],
                    'domains':{'pembelian':{'periods':['2023'], 'all_periods':False,
                        'date_source':'untt_pembelian.tglinvoice','amount_source':'untt_pembelian.hpunit'}}}}
    public = _mask_sql_if_needed(response, {'role':'user'})
    scope = public['result_metadata']['scope']
    assert scope['domain'] == 'pembelian'
    assert scope['periods'] == ['2023']
    assert scope['month_window'] == [4,6]
    assert public['sql'] == SQL_DISEMBUNYIKAN
    assert 'request_context' not in public
    assert 'untt_pembelian' not in str(scope)


def test_legacy_scope_uses_sql_calendar_bounds_not_exclusive_end_year():
    response={'sql': "SELECT COUNT(*) AS unit FROM untt_penjualan WHERE tanggal >= '2024-01-01' AND tanggal < '2026-01-01'",
              'columns':['unit'],'rows':[[1302]],'row_count':1}
    scope = _mask_sql_if_needed(response,{'role':'user'})['result_metadata']['scope']
    assert scope['periods'] == ['2024','2025']


def test_explicit_all_periods_and_no_period_keep_unbounded_scope():
    response={'sql':'SELECT COUNT(*) AS unit FROM srvt_wo','columns':['unit'],'rows':[[10]],'row_count':1,
              'request_context':{'domains':{'servis':{'all_periods':True,'periods':[]}}}}
    scope = _mask_sql_if_needed(response,{'role':'user'})['result_metadata']['scope']
    assert scope['periods'] == [] and scope['all_periods'] is True


def test_optional_legacy_context_shape_does_not_break_history():
    response={'sql':'SELECT COUNT(*) AS unit FROM srvt_wo','columns':['unit'],'rows':[[10]],'row_count':1,
              'request_context':{'domains':['servis'],'periods':2024}}
    scope = _mask_sql_if_needed(response,{'role':'user'})['result_metadata']['scope']
    assert scope['domain'] == 'servis' and scope['periods'] == []


def test_explanation_public_scope_uses_owned_source_and_keeps_sql_private():
    response={'source':'conversational','question':'berarti 2025 sudah berhenti?',
        'result_context':{'tabs':[{'scope':'daftar model kendaraan dan periode keduanya',
            'sql':"SELECT COUNT(*) FROM untt_penjualan WHERE tanggal >= '2024-01-01' AND tanggal < '2026-01-01'"}]}}
    public=_mask_sql_if_needed(response,{'role':'user'})
    scope=public['result_metadata']['scope']
    assert scope['periods']==['2024','2025'] and scope['domain']=='penjualan'
    assert 'result_context' not in public and 'untt_penjualan' not in str(public)


def test_average_primary_follows_request_not_first_money_column():
    from app.services.vanna_context import request_context
    q='rata-rata nilai penjualan per model masing-masing tahun 2024 dan 2025'
    response={'sql':'SELECT model,EXTRACT(YEAR FROM tanggal)::int AS tahun,SUM(hjakhir) AS total,AVG(hjakhir) AS mean FROM untt_penjualan GROUP BY 1,2',
        'columns':['model','tahun','total','mean'],'rows':[['A',2024,1000,100],['B',2025,2000,200]],'row_count':2,
        'request_context':request_context(q,q),'query_context':q}
    public=_mask_sql_if_needed(response,{'role':'user'})
    assert public['result_metadata']['primary_metric']=='mean'
    assert public['column_metadata']['mean']['label'].startswith('Rata-rata')
    assert public['column_metadata']['mean']['additive'] is False

def test_followup_monthly_result_keeps_requested_comparison_periods_public():
    from app.services.vanna_context import request_context
    resolved='Bandingkan penjualan 2024 vs 2025; perbulan'
    response={'sql':'SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun,EXTRACT(MONTH FROM tanggal)::int AS bulan,SUM(hjakhir) AS nilai FROM untt_penjualan GROUP BY 1,2',
        'columns':['tahun','bulan','nilai'],'rows':[[2024,1,100],[2025,1,50]],'row_count':2,
        'request_context':request_context('perbulan',resolved),'question':'perbulan'}
    public=_mask_sql_if_needed(response,{'role':'user'})
    assert public['result_metadata']['comparison_periods']==['2024','2025']
    assert 'request_context' not in public


def test_legacy_native_month_normalizes_all_public_metadata_without_mutating_history():
    spec={'periods':['2024-01'],'domains':{'penjualan':{'periods':['2024-01'],'period_kind':'single_year'}}}
    response={'sql':'SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan',
              'columns':['jumlah_unit'],'rows':[[0]],'request_context':spec}
    public=_mask_sql_if_needed(response,{'role':'user'})
    assert public['result_metadata']['periods']==['2024']
    assert public['result_metadata']['scope']['date_range']=={'start':'2024-01-01','end_exclusive':'2024-02-01'}
    assert spec['periods']==['2024-01']


def test_explanation_reuses_saved_disjoint_calendar_scope_without_physical_sources():
    bounds=[{'start':'2024-01-01','end_exclusive':'2024-02-01'},
            {'start':'2024-03-01','end_exclusive':'2024-04-01'}]
    response={'source':'conversational','result_context':{'tabs':[{
        'scope':'Penjualan tahun 2024','sql':'SELECT COUNT(*) FROM untt_penjualan',
        'scope_metadata':{'domain':'penjualan','periods':['2024'],'date_ranges':bounds,
                          'date_source':'untt_penjualan.tanggal','untrusted':'PRIVATE_MARKER'}}]}}
    public=_mask_sql_if_needed(response,{'role':'user'})
    scope=public['result_metadata']['scope']
    assert scope['date_ranges']==bounds
    assert 'PRIVATE_MARKER' not in str(public) and 'date_source' not in str(public)
