"""Parent narrative uses the same requested measure as the table and KPI."""
from copy import deepcopy
from app.services.fanout_engine import susun_ringkasan_eksekutif_multi
from app.services.result_semantics import money_rank

QUESTION='Bandingkan total pendapatan jasa bengkel dan total nilai penjualan unit tahun 2024. Tampilkan total masing-masing domain saja.'
TABS=[{'id':'sub_servis','title':'Jasa Servis Bengkel (2024)','columns':['jumlah_faktur','pendapatan_jasa','omzet_faktur'],
       'rows':[[14802,3176849995,15280393122]],'row_count':1,
       'column_metadata':{'jumlah_faktur':{'kind':'quantity','aggregation':'count_distinct','additive':False},
          'pendapatan_jasa':{'kind':'money','label':'Pendapatan Jasa','money_priority':30,'primary':True,'aggregation':'sum','additive':True},
          'omzet_faktur':{'kind':'money','label':'Omzet Faktur','money_priority':100,'aggregation':'sum','additive':True}}},
      {'id':'sub_mobil','title':'Penjualan Mobil (2024)','columns':['unit_terjual','total_omzet'],
       'rows':[[952,189924000000]],'row_count':1,
       'column_metadata':{'unit_terjual':{'kind':'quantity','aggregation':'count','additive':True},
          'total_omzet':{'kind':'money','label':'Omzet Penjualan','money_priority':100,'primary':True,'aggregation':'sum','additive':True}}}]

def test_primary_money_priority_is_not_replaced_by_a_more_generic_amount():
    metadata=TABS[0]['column_metadata']
    assert money_rank('pendapatan_jasa',metadata,lambda _:0)>money_rank('omzet_faktur',metadata,lambda _:0)

def test_money_comparison_does_not_turn_into_a_volume_ratio_or_invoice_total():
    text=susun_ringkasan_eksekutif_multi(deepcopy(TABS),QUESTION)
    assert 'Rp 3,18 Miliar' in text and 'Rp 189,92 Miliar' in text
    assert '15,28' not in text and '15,55x' not in text and 'PKB' not in text

def test_primary_amount_and_comparison_are_invariant_to_column_order():
    before=susun_ringkasan_eksekutif_multi(deepcopy(TABS),QUESTION)
    after=deepcopy(TABS)
    for tab in after:
        tab['columns']=list(reversed(tab['columns']))
        tab['rows']=[list(reversed(row)) for row in tab['rows']]
    assert susun_ringkasan_eksekutif_multi(after,QUESTION)==before

def test_generic_operational_report_keeps_quantity_and_amount_context():
    text=susun_ringkasan_eksekutif_multi(deepcopy(TABS),'hasil analitik 2024')
    assert '14.802 faktur' in text and '952 unit terjual' in text and 'Rp 3,18 Miliar' in text

def test_explicit_requested_monetary_ratio_uses_the_requested_components():
    text=susun_ringkasan_eksekutif_multi(deepcopy(TABS),QUESTION+' Berapa rasio pendapatan jasa terhadap nilai penjualan?')
    assert '1,7%' in text and '15,55x' not in text

def test_selected_zero_amount_is_not_replaced_by_positive_auxiliary_amount():
    tabs=deepcopy(TABS);tabs[0]['rows'][0][1]=0
    # Put the positive auxiliary amount before the selected zero as well.
    tabs[0]['columns']=list(reversed(tabs[0]['columns']))
    tabs[0]['rows']=[list(reversed(row)) for row in tabs[0]['rows']]
    text=susun_ringkasan_eksekutif_multi(tabs,QUESTION)
    assert 'pendapatan jasa Rp 0' in text and '15,28' not in text

def test_temporal_annotation_is_not_summarized_as_a_business_count():
    tab={'id':'sub_servis','title':'Servis','columns':['jumlah_faktur'],'rows':[[2024]],'row_count':1,
        'column_metadata':{'jumlah_faktur':{'kind':'annotation','aggregation':'max','temporal_statistic':'max','statistic_unit':'year'}}}
    text=susun_ringkasan_eksekutif_multi([tab],'hasil analitik')
    assert '2.024 faktur' not in text and '1 baris data' in text

def test_source_based_primary_selection_is_shared_and_independent_of_column_order():
    from app.services.result_semantics import result_column_metadata
    from app.services.vanna_context import request_context
    spec=request_context(QUESTION,QUESTION)
    expressions=['SUM(grandtotal) AS omzet','SUM(total_jasa) AS jasa','COUNT(nomor) AS faktur']
    for selected in [expressions,list(reversed(expressions))]:
        columns=[s.split(' AS ')[1] for s in selected]
        sql='SELECT '+','.join(selected)+' FROM srvt_faktur WHERE NOT batal'
        metadata=result_column_metadata(sql,columns,request_spec=spec)
        assert [name for name,info in metadata.items() if info.get('primary')]==['jasa']

def test_average_and_sum_preferences_keep_the_same_physical_source():
    from app.services.result_semantics import result_column_metadata
    from app.services.vanna_context import request_context
    sql='SELECT SUM(hjakhir) AS total,AVG(hjakhir) AS rerata FROM untt_penjualan'
    for question,wanted in [('total nilai penjualan 2024','total'),('rata-rata nilai penjualan 2024','rerata')]:
        spec=request_context(question,question)
        metadata=result_column_metadata(sql,['total','rerata'],request_spec=spec)
        assert [name for name,info in metadata.items() if info.get('primary')]==[wanted]
