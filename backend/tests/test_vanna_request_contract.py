"""Regressions from tester01 audits 6630-6636, before the phase fixes."""
import pytest
from app.services.vanna_context import request_context
from app.services import vanna_engine
from app.services.result_shape_guard import validate_vanna_result_shape


def purchase_sql(date='tglinvoice', money='hpunit'):
    return (f"SELECT EXTRACT(MONTH FROM p.{date})::int AS bulan,COUNT(*) AS jumlah,"
            f"SUM(p.{money}) AS nilai FROM untt_pembelian p WHERE NOT COALESCE(p.batal,false) "
            f"AND p.{date}>='2023-01-01' AND p.{date}<'2024-01-01' GROUP BY 1")


def test_default_purchase_period_must_use_invoice_date():
    reason=validate_vanna_result_shape(purchase_sql('tanggal'),'pembelian 2023 per bulan')
    assert reason and 'tglinvoice' in reason
    assert validate_vanna_result_shape(purchase_sql(),'pembelian 2023 per bulan') is None


def test_purchase_explicit_transaction_date_is_not_forced_to_invoice():
    assert validate_vanna_result_shape(purchase_sql('tanggal'),'pembelian 2023 per bulan berdasarkan tanggal pembelian') is None
    assert validate_vanna_result_shape(purchase_sql(),'pembelian 2023 per bulan berdasarkan tanggal pembelian')


def test_mixed_purchase_dates_report_basis_mismatch_not_missing_year():
    sql=purchase_sql().replace('p.tglinvoice','COALESCE(p.tglinvoice,p.tanggal)')
    reason=validate_vanna_result_shape(sql,'pembelian 2023 per bulan')
    assert reason and 'campuran' in reason and 'tglinvoice' in reason


def test_purchase_total_must_not_replace_total_with_pre_tax_component():
    assert validate_vanna_result_shape(purchase_sql(money='hpdpp'),'total nilai pembelian 2023 per bulan')
    assert validate_vanna_result_shape(purchase_sql(money='hpdpp'),'nilai DPP pembelian 2023 per bulan') is None


def test_missing_domain_followup_preserves_year_and_grain():
    history=[{'role':'assistant','query_context':'perbandingan penjualan dan pembelian 2023 per bulan'}]
    resolved=vanna_engine._intent_vanna_dengan_riwayat('loh untuk pembeliannya mana?',history)
    assert '2023' in resolved and 'bulan' in resolved
    assert 'penjualan' not in resolved.lower()


def test_request_context_v2_records_purchase_sources_and_dates():
    result=request_context('pembelian 2023 per bulan','pembelian 2023 per bulan')
    assert result['version']==2
    assert result['domains']['pembelian']['date_source']=='untt_pembelian.tglinvoice'
    assert result['domains']['pembelian']['amount_source']=='untt_pembelian.hpunit'
    assert result['domains']['pembelian']['periods']==['2023']


def test_fanout_purchase_title_and_hint_match_shared_period():
    tabs=vanna_engine._fanout_multi_domain_vanna('perbandingan penjualan dan pembelian 2023 per bulan')
    tab=next(t for t in tabs if t['id']=='sub_pembelian')
    assert '2023' in tab['title'] and 'Bulan' in tab['title']
    assert 'tglinvoice' in tab['prompt']


def test_cte_alias_preserves_physical_purchase_date_and_amount():
    sql="WITH facts AS (SELECT tglinvoice AS dt,hpunit AS amount,batal FROM untt_pembelian) SELECT EXTRACT(MONTH FROM dt) AS bulan,COUNT(*) AS jumlah,SUM(amount) AS nilai FROM facts WHERE NOT batal AND dt>='2023-01-01' AND dt<'2024-01-01' GROUP BY 1"
    assert validate_vanna_result_shape(sql,'pembelian 2023 per bulan') is None
    assert validate_vanna_result_shape(sql.replace('tglinvoice AS dt','tanggal AS dt'),'pembelian 2023 per bulan')


def test_purchase_two_facts_must_not_share_one_year_filter():
    sql="SELECT (SELECT SUM(hpunit) FROM untt_pembelian WHERE tglinvoice>='2023-01-01' AND tglinvoice<'2024-01-01') AS nilai, (SELECT COUNT(*) FROM untt_pembelian) AS jumlah"
    assert validate_vanna_result_shape(sql,'total nilai dan jumlah pembelian 2023')


def test_purchase_unused_cte_is_not_evidence_of_source():
    sql="WITH ignored AS (SELECT hpunit FROM untt_pembelian) SELECT COUNT(*),SUM(hjakhir) FROM untt_penjualan WHERE tanggal>='2023-01-01' AND tanggal<'2024-01-01'"
    assert validate_vanna_result_shape(sql,'total nilai pembelian 2023')


def test_purchase_dpp_and_ppn_must_both_be_returned():
    assert validate_vanna_result_shape(purchase_sql(money='hpdpp'),'DPP dan PPN pembelian 2023 per bulan')
    sql=purchase_sql(money='hpdpp').replace('AS nilai','AS dpp,SUM(p.hpppn) AS ppn')
    assert validate_vanna_result_shape(sql,'DPP dan PPN pembelian 2023 per bulan') is None


def test_customer_purchase_is_not_dealer_procurement():
    assert validate_vanna_result_shape(purchase_sql(),'jumlah pembelian pelanggan 2023 per bulan')
    sql=purchase_sql('tanggal').replace('untt_pembelian','untt_penjualan').replace('p.hpunit','p.hjakhir')
    assert validate_vanna_result_shape(sql,'jumlah pembelian pelanggan 2023 per bulan') is None


def test_date_correction_survives_later_month_modifier():
    first=[{'role':'assistant','query_context':'pembelian 2023'}]
    corrected=vanna_engine._intent_vanna_dengan_riwayat('berdasarkan tanggal pembelian',first)
    resolved=vanna_engine._intent_vanna_dengan_riwayat('perbulan',[{'role':'assistant','query_context':corrected}])
    assert '2023' in resolved and 'tanggal pembelian' in resolved
    assert request_context('perbulan',resolved)['domains']['pembelian']['date_source'].endswith('.tanggal')


def test_independent_domain_periods_do_not_merge_in_contract():
    domains=request_context('penjualan 2023 dan pembelian 2024','penjualan 2023 dan pembelian 2024')['domains']
    assert domains['penjualan']['periods']==['2023']
    assert domains['pembelian']['periods']==['2024']


def test_monthly_purchase_summary_never_calls_purchase_value_revenue():
    module=vanna_engine._muat_agent_vanna_sdk()
    from app.services.agen.jawaban_agen import jawaban_rincian_bulanan
    executions=[{'sql':purchase_sql(),'kolom':['bulan','jumlah','total_hpunit'],
                 'baris':[{'bulan':1,'jumlah':104,'total_hpunit':26636947500},
                          {'bulan':2,'jumlah':95,'total_hpunit':24437682300}], 'n_baris':2}]
    summary=jawaban_rincian_bulanan(executions,[{'ok':True,'sql':purchase_sql()}],True,'pembelian 2023 per bulan')
    assert summary and 'nilai pembelian' in summary and 'pendapatan' not in summary


def test_presentation_picks_total_by_lineage_not_alias():
    from app.services.result_semantics import result_column_metadata
    from app.services.fanout_engine import susun_ringkasan_eksekutif_multi
    sql=purchase_sql().replace('AS nilai','AS total_termasuk_pajak,SUM(p.hpdpp) AS total_dpp,SUM(p.hpppn) AS total_ppn')
    columns=['bulan','jumlah','total_termasuk_pajak','total_dpp','total_ppn']
    meta=result_column_metadata(sql,columns)
    assert meta['total_termasuk_pajak']['money_priority']>meta['total_dpp']['money_priority']
    answer=susun_ringkasan_eksekutif_multi([{'title':'Pembelian Unit','columns':columns,
        'rows':[[1,104,26636947500,23997250000,2639697500],[2,95,24437682300,22000000000,2437682300]],
        'row_count':2,'column_metadata':meta}], 'pembelian 2023 per bulan')
    assert '51,07' in answer,answer


def test_comparison_followup_retains_fact_and_metric_not_just_years():
    history=[{'role':'user','text':'total jumlah unit dan omzet penjualan 2023'}]
    resolved=vanna_engine._intent_vanna_dengan_riwayat('bandingkan 2024',history)
    assert 'penjualan' in resolved and 'omzet' in resolved
    assert set(request_context('bandingkan 2024',resolved)['comparison_periods'])=={'2023','2024'}


@pytest.mark.parametrize('predicate',[
    "'2023-01-01' <= p.tglinvoice AND '2024-01-01' > p.tglinvoice",
    "p.tglinvoice::date BETWEEN DATE '2023-01-01' AND DATE '2023-12-31'",
    "EXTRACT(YEAR FROM p.tglinvoice)::int = 2023",
])
def test_equivalent_invoice_period_is_accepted(predicate):
    sql=purchase_sql().replace("p.tglinvoice>='2023-01-01' AND p.tglinvoice<'2024-01-01'",predicate)
    assert validate_vanna_result_shape(sql,'pembelian 2023 per bulan') is None


def test_year_shift_expression_does_not_prove_requested_invoice_year():
    sql=purchase_sql().replace("p.tglinvoice>=", "(p.tglinvoice + INTERVAL '1 year')>=").replace("p.tglinvoice<", "(p.tglinvoice + INTERVAL '1 year')<")
    assert validate_vanna_result_shape(sql,'pembelian 2023 per bulan')


def test_non_period_date_filter_is_not_mixed_purchase_basis():
    sql=purchase_sql().replace('GROUP BY 1','AND p.tglbatal IS NULL GROUP BY 1')
    assert validate_vanna_result_shape(sql,'pembelian 2023 per bulan tanpa tanggal batal') is None


def test_including_tax_requires_full_purchase_amount():
    assert validate_vanna_result_shape(purchase_sql(money='hpdpp'),'total nilai pembelian termasuk pajak 2023 per bulan')


def test_net_ledger_cannot_be_replaced_with_valid_positive_purchases():
    assert validate_vanna_result_shape(purchase_sql(),'nilai pembelian neto termasuk retur 2023 per bulan')


def test_customer_purchase_ranking_is_one_request_not_multiple_domains():
    q='tampilkan 5 pelanggan dengan pembelian unit terbanyak tahun 2024, tampilkan nomor dan nama pelanggan, jumlah unit serta nilai pembeliannya, urut jumlah menurun lalu nomor pelanggan'
    assert vanna_engine._fanout_multi_domain_vanna(q) is None


def test_explicit_total_comparison_of_packages_does_not_force_months():
    from app.services.result_shape_guard import requested_annual_monthly_contract
    assert requested_annual_monthly_contract('bandingkan total kunjungan servis paket 20K, 120K dan 220K tahun 2024') is None


def test_all_period_service_does_not_remove_sales_year_when_splitter_loses_tail():
    q='bandingkan total kunjungan servis 15K seluruh periode vs jumlah unit dan omzet penjualan 2024'
    tabs=vanna_engine._fanout_multi_domain_vanna(q)
    sales=next(t for t in tabs if t['id']=='sub_mobil')
    service=next(t for t in tabs if t['id']=='sub_servis')
    assert '2024' in sales['_shape_question'] and 'seluruh periode' not in sales['_shape_question']
    assert 'seluruh periode' in service['_shape_question'] and '2024' not in service['_shape_question']


def test_ranking_metric_selected_in_clarification_survives_grain_change():
    resolved=vanna_engine._intent_vanna_dengan_riwayat('perbulan',[{'role':'assistant','query_context':'mekanik terbaik tahun 2024 siapa?\nJawaban klarifikasi pengguna: berdasarkan pendapatan jasa'}])
    assert 'pendapatan jasa' in resolved and '2024' in resolved


def test_single_domain_comparison_context_records_both_periods():
    resolved=vanna_engine._intent_vanna_dengan_riwayat('bandingkan 2024',[{'role':'user','text':'total unit dan omzet penjualan 2023'}])
    assert set(request_context('bandingkan 2024',resolved)['domains']['penjualan']['periods'])=={'2023','2024'}


def test_cross_domain_different_years_keeps_two_fact_scopes():
    tabs=vanna_engine._fanout_multi_domain_vanna('bandingkan total jumlah unit dan nilai penjualan 2023 vs pembelian 2024')
    assert tabs and {t['id'] for t in tabs}=={'sub_mobil','sub_pembelian'}
    for tab in tabs:
        assert ('2023' if tab['id']=='sub_mobil' else '2024') in tab['_shape_question']


def test_package_case_cte_union_filters_are_traced_not_rejected():
    flags=','.join(f"CASE WHEN EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ~* '(^|[[:space:](]){k}([.]000|000|k)([^0-9]|$)') THEN '{k}K' END AS i{k}" for k in [20,120,220])
    cte=f"WITH wo AS (SELECT w.nomor,{flags} FROM srvt_wo w WHERE NOT w.batal AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01') "
    branches=[f"SELECT '{k}K' AS paket,COUNT(DISTINCT nomor) AS kunjungan FROM wo WHERE i{k} IS NOT NULL" for k in [20,120,220]]
    question='bandingkan total kunjungan servis paket 20K, 120K dan 220K tahun 2024'
    assert validate_vanna_result_shape(cte+' UNION ALL '.join(branches),question) is None
    assert validate_vanna_result_shape(cte+' UNION ALL '.join([branches[0],branches[1],branches[2].split(' WHERE ')[0]]),question)


def test_transaction_status_must_filter_the_physical_fact_not_a_label():
    from app.services.result_shape_guard import transaction_status_error
    schema={'tables':{'untt_penjualan':{'columns':[{'name':c} for c in ['batal','retur','tanggal','hjakhir']]}}}
    sql="SELECT COUNT(*),SUM(p.hjakhir) FROM untt_penjualan p WHERE p.tanggal>='2024-01-01' AND NOT p.batal"
    assert transaction_status_error(sql,'total penjualan 2024',schema)
    assert transaction_status_error(sql+' AND NOT COALESCE(p.retur,false)','total penjualan 2024',schema) is None
    assert transaction_status_error(sql+" AND (NOT p.retur OR TRUE)",'total penjualan 2024',schema)
    cte="WITH f AS(SELECT tanggal,hjakhir,batal AS x,retur AS y FROM untt_penjualan) SELECT SUM(hjakhir) FROM f WHERE NOT x AND NOT COALESCE(y,false)"
    assert transaction_status_error(cte,'total penjualan 2024',schema) is None
    assert transaction_status_error(sql,'penjualan termasuk retur 2024',schema) is None


def test_explanation_package_paraphrase_is_not_a_fabricated_statistic():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    ctx={'tabs':[{'id':'sub_servis','scope':'kunjungan servis 15K tahun 2024 per bulan',
                 'title':'Jasa Servis Bengkel (2024)','rows':[],'row_count':0}]}
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation='Servis 15.000 KM pada 2024 tidak memiliki data yang cocok. Hasil kosong bukan nilai transaksi nol.')
    assert explanation_error(ctx,args) is None
    assert explanation_error(ctx,args.model_copy(update={'explanation':args.explanation.replace('15.000','20.000')}))
    assert explanation_error(ctx,args.model_copy(update={'explanation':'Ada 15000 kunjungan servis 15K pada 2024.'}))
def test_comparison_summary_uses_chronological_direction_even_when_new_year_is_first():
    from app.services.vanna_perbandingan import _ringkasan_komparasi_tahunan
    summary = _ringkasan_komparasi_tahunan(
        'bandingkan 2024; penjualan 2023 vs 2024',
        ['tahun', 'jumlah_unit', 'omzet'],
        [[2024, 952, 189924000000], [2023, 1032, 205884000000]],
    )
    assert 'turun 7,8%' in summary
    assert 'naik' not in summary

def test_package_comparison_cannot_omit_the_requested_empty_package():
    from app.services.result_shape_guard import service_package_result_error
    question='bandingkan total kunjungan servis paket 20K, 120K dan 220K tahun 2024'
    sql="SELECT CASE WHEN nama_tasklist LIKE '%20K%' THEN '20K' ELSE '120K' END AS paket,COUNT(*) AS kunjungan FROM srvt_wodetail GROUP BY 1"
    assert service_package_result_error(sql,question,['paket','kunjungan'],[['20K',981],['120K',109]])
    assert service_package_result_error(sql,question,['paket','kunjungan'],[['20K',981],['120K',109],['220K',0]]) is None
    assert service_package_result_error(sql,'rincian servis 20K tahun 2024',['paket','kunjungan'],[]) is None
    wide="WITH flags AS(SELECT CASE WHEN nama_tasklist LIKE '%20K%' THEN '20K' END AS p FROM srvt_wodetail) SELECT COUNT(CASE WHEN p IS NOT NULL THEN 1 END) AS total_20k FROM flags"
    assert service_package_result_error(wide,question,['total_20k'],[[981]])

def test_filtered_package_aggregate_cte_can_be_left_joined_to_literal_packages():
    sql="""WITH wo AS(SELECT DISTINCT nomor FROM srvt_wo WHERE NOT batal AND tanggal>='2024-01-01' AND tanggal<'2025-01-01'),
    hit AS(SELECT CASE WHEN d.nama_tasklist LIKE '%20K%' THEN '20K' WHEN d.nama_tasklist LIKE '%120K%' THEN '120K' WHEN d.nama_tasklist LIKE '%220K%' THEN '220K' END AS paket,COUNT(DISTINCT d.nomor_wo) AS jumlah
    FROM srvt_wodetail d JOIN wo ON wo.nomor=d.nomor_wo WHERE d.nama_tasklist LIKE '%20K%' OR d.nama_tasklist LIKE '%120K%' OR d.nama_tasklist LIKE '%220K%' GROUP BY 1)
    SELECT p.paket,COALESCE(h.jumlah,0) AS jumlah FROM (VALUES('20K'),('120K'),('220K')) p(paket) LEFT JOIN hit h ON h.paket=p.paket"""
    question='bandingkan total kunjungan servis paket 20K, 120K dan 220K tahun 2024'
    assert validate_vanna_result_shape(sql,question) is None

@pytest.mark.parametrize('numeric',[False,True])
def test_package_cte_positive_flag_equivalent_to_non_null_filter(numeric):
    flags=','.join(f"CASE WHEN EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ~* '(^|[[:space:](]){k}([.]000|000|k)([^0-9]|$)') THEN {1 if numeric else repr(str(k)+'K')} {'ELSE 0' if numeric else ''} END AS i{k}" for k in [20,120,220])
    cte=f"WITH wo AS(SELECT w.nomor,{flags} FROM srvt_wo w WHERE NOT w.batal AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01') "
    branches=[f"SELECT '{k}K' AS paket,COUNT(DISTINCT nomor) AS kunjungan FROM wo WHERE i{k}={1 if numeric else repr(str(k)+'K')}" for k in [20,120,220]]
    q='bandingkan total kunjungan servis paket 20K, 120K dan 220K tahun 2024'
    assert validate_vanna_result_shape(cte+' UNION ALL '.join(branches),q) is None
    assert validate_vanna_result_shape(cte.replace('ELSE 0','ELSE 1')+' UNION ALL '.join(branches),q) if numeric else True

def test_constant_regex_lookup_is_equivalent_to_inline_classification():
    patterns=' UNION ALL '.join(f"SELECT '{k}K' AS paket,'(^|[[:space:](]){k}([.]000|000|k)([^0-9]|$)' AS regex" for k in [20,120,220])
    sql=f"WITH pola AS({patterns}) SELECT p.paket,COUNT(DISTINCT w.nomor) AS jumlah FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor JOIN pola p ON d.nama_tasklist ~* p.regex WHERE NOT w.batal AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01' GROUP BY p.paket"
    q='bandingkan total kunjungan servis paket 20K, 120K dan 220K tahun 2024'
    assert validate_vanna_result_shape(sql,q) is None
    assert validate_vanna_result_shape(sql.replace("220([.]000|000|k)","240([.]000|000|k)"),q)

def test_fanout_context_retains_physical_domain_when_split_scope_only_says_units():
    context=request_context('perbulan','jumlah unit; per bulan; tahun 2024',tab_id='sub_mobil')
    assert context['domains']['penjualan']['fact_source']=='untt_penjualan'
    assert context['domains']['penjualan']['periods']==['2024']
    assert context['original_question']=='perbulan'

def test_package_correction_names_positive_and_excluded_packages():
    from app.services.result_shape_guard import append_result_shape_instruction
    q='berapa total kunjungan servis bukan 20K, tetapi 15K pada 2024?'
    prompt=append_result_shape_instruction('question',q)
    assert '15K' in prompt and '20K' in prompt and 'NOT EXISTS' in prompt
    sql="SELECT COUNT(*) FROM srvt_wo w WHERE w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01' AND EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ~* '(^|[[:space:](])15([.]000|000|k)([^0-9]|$)')"
    reason=validate_vanna_result_shape(sql,q)
    assert reason and '20K' in reason and 'pengecualian' in reason


def test_monthly_ranking_keeps_the_requested_entity_dimension():
    from app.services.result_shape_guard import requested_group_dimensions
    q = 'mekanik terbaik 2024 berdasarkan pendapatan jasa; rincian per bulan'
    assert set(requested_group_dimensions(q)) == {'month', 'mekanik'}
    sql = "SELECT EXTRACT(MONTH FROM tanggal) AS month,SUM(total_jasa) AS pendapatan_jasa FROM srvt_faktur WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01' GROUP BY 1"
    assert validate_vanna_result_shape(sql, q)
    assert set(requested_group_dimensions('top 5 model terlaris 2024 per bulan')) == {'month', 'model'}


@pytest.mark.parametrize('wrapped', [False, True])
def test_invoice_jasa_cannot_be_multiplied_by_invoice_detail(wrapped):
    prefix = 'WITH f AS(SELECT nomor,tanggal,total_jasa FROM srvt_faktur) ' if wrapped else ''
    table = 'f' if wrapped else 'srvt_faktur'
    sql = prefix + f"SELECT m.kode,m.nama,SUM(f.total_jasa) AS pendapatan_jasa FROM {table} f JOIN srvt_fakturdetail d ON d.nomor_faktur=f.nomor JOIN srvm_mechanic m ON m.kode=d.kode_mechanic WHERE f.tanggal>='2024-01-01' AND f.tanggal<'2025-01-01' GROUP BY 1,2"
    assert 'berulang' in validate_vanna_result_shape(sql, 'mekanik terbaik 2024 berdasarkan pendapatan jasa')
    assert 'berulang' in validate_vanna_result_shape(sql.replace('SUM(f.total_jasa)','SUM(total_jasa)'), 'mekanik terbaik 2024 berdasarkan pendapatan jasa')


def test_mechanic_jasa_uses_the_confirmed_jasa_detail_type():
    base = "SELECT m.kode,m.nama,SUM(d.subtotal) AS pendapatan_jasa FROM srvt_faktur f JOIN srvt_fakturdetail d ON d.nomor_faktur=f.nomor JOIN srvm_mechanic m ON m.kode=d.kode_mechanic WHERE f.tanggal>='2024-01-01' AND f.tanggal<'2025-01-01'"
    q = 'mekanik terbaik 2024 berdasarkan pendapatan jasa'
    assert validate_vanna_result_shape(base+' GROUP BY 1,2',q)
    assert validate_vanna_result_shape(base+' AND d.jenis=3 GROUP BY 1,2',q) is None
    assert validate_vanna_result_shape(base+' AND (d.jenis=3 OR TRUE) GROUP BY 1,2',q)
    conditional = base.replace('SUM(d.subtotal)', 'SUM(CASE WHEN d.jenis=3 THEN d.subtotal ELSE 0 END)')
    assert validate_vanna_result_shape(conditional+' GROUP BY 1,2',q) is None
    assert validate_vanna_result_shape(conditional.replace('ELSE 0','ELSE d.subtotal')+' GROUP BY 1,2',q)


def test_wide_package_comparison_requires_each_package_measure():
    from app.services.result_shape_guard import service_package_result_error
    q = 'bandingkan total kunjungan servis 20K, 120K dan 220K tahun 2024'
    measures = [f"COUNT(DISTINCT CASE WHEN d.nama_tasklist ~* '(^|[[:space:](]){k}([.]000|000|k)([^0-9]|$)' THEN d.nomor_wo END) AS p{k}" for k in [20,120,220]]
    sql = 'SELECT '+','.join(measures)+' FROM srvt_wodetail d'
    assert service_package_result_error(sql,q,['p20','p120','p220'],[[981,109,0]]) is None
    assert service_package_result_error(sql,q,['p20'],[[981]])


def test_regex_character_ranges_are_not_kilometer_packages():
    from app.services.result_shape_guard import _task_predicate_intervals
    import sqlglot
    tree = sqlglot.parse_one("SELECT * FROM srvt_wodetail d WHERE d.nama_tasklist ~* '(^|[[:space:](])20([.]000|000|k)([^0-9]|$)'",read='postgres')
    assert _task_predicate_intervals(tree) == {20000}


def test_unrequested_global_limit_cannot_silently_cut_monthly_entities():
    from app.services.result_shape_guard import unrequested_result_limit_error
    q = 'mekanik terbaik 2024 berdasarkan pendapatan jasa per bulan'
    sql = 'SELECT month,mechanic,amount FROM grouped ORDER BY month,amount DESC LIMIT 100'
    assert unrequested_result_limit_error(sql,q,[[]]*100)
    assert unrequested_result_limit_error(sql,q,[[]]*12) is None
    assert unrequested_result_limit_error(sql.replace('100','500'),q,[[]]*500) is None
    assert unrequested_result_limit_error(sql,'tampilkan 100 baris faktur per bulan',[[]]*100) is None


def test_model_breakdown_uses_master_names_unless_codes_are_requested():
    q = 'tampilkan 5 model mobil terlaris tahun 2024 berdasarkan jumlah unit'
    base = "SELECT t.kode_model AS model,COUNT(*) AS jumlah_unit FROM untt_penjualan p JOIN untt_datakendaraan d ON d.norangka=p.norangka JOIN untm_tipe t ON t.kode=d.kode_tipe WHERE NOT p.batal AND NOT p.retur AND p.tanggal>='2024-01-01' AND p.tanggal<'2025-01-01' GROUP BY t.kode_model ORDER BY jumlah_unit DESC LIMIT 5"
    assert validate_vanna_result_shape(base,q)
    named=base.replace('t.kode_model AS model','m.nama AS model,m.kode AS kode_model').replace(" WHERE "," JOIN untm_model m ON m.kode=t.kode_model WHERE ").replace('GROUP BY t.kode_model','GROUP BY m.nama,m.kode')
    assert validate_vanna_result_shape(named,q) is None
    assert validate_vanna_result_shape(base,q.replace('model mobil','kode model mobil')) is None
    direct="SELECT nama_model,COUNT(*) AS jumlah_unit FROM untt_penjualan WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01' GROUP BY nama_model"
    assert validate_vanna_result_shape(direct,q) is None


def test_mechanic_identity_uses_physical_code_not_output_alias():
    q='pendapatan jasa per mekanik 2024'
    sql="SELECT m.kode AS id_mekanik,m.nama AS teknisi,SUM(fd.subtotal) AS jasa FROM srvt_faktur f JOIN srvt_fakturdetail fd ON fd.nomor_faktur=f.nomor JOIN srvm_mechanic m ON m.kode=fd.kode_mechanic WHERE fd.jenis=3 AND f.tanggal>='2024-01-01' AND f.tanggal<'2025-01-01' GROUP BY m.kode,m.nama"
    assert validate_vanna_result_shape(sql,q) is None
    assert validate_vanna_result_shape(sql.replace('GROUP BY m.kode,m.nama','GROUP BY m.nama'),q)


def test_outer_join_filters_scope_only_the_non_preserved_fact():
    from app.services.result_shape_guard import transaction_status_error
    import sqlglot
    from app.services.result_shape_guard import _period_scope_error
    schema={'tables':{t:{'columns':[{'name':'batal'}]} for t in ['srvt_wo','srvt_faktur']}}
    sql="SELECT COUNT(DISTINCT w.nomor),COUNT(f.nomor),SUM(f.grandtotal) FROM srvt_wo w LEFT JOIN srvt_faktur f ON f.nomor_wo=w.nomor AND NOT (f.batal IS TRUE) AND f.tanggal>='2024-01-01' AND f.tanggal<'2025-01-01' WHERE NOT (w.batal IS TRUE) AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01'"
    assert transaction_status_error(sql,'kunjungan dan faktur servis 2024',schema) is None
    assert _period_scope_error(sqlglot.parse_one(sql),'servis 2024') is None
    misplaced=sql.replace(' WHERE '," AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01' AND NOT (w.batal IS TRUE) WHERE ").replace(" WHERE NOT (w.batal IS TRUE) AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01'",' WHERE TRUE')
    assert transaction_status_error(misplaced,'servis 2024',schema)
    assert _period_scope_error(sqlglot.parse_one(misplaced),'servis 2024')
    assert transaction_status_error(sql.replace('NOT (f.batal IS TRUE)','(f.batal=false OR f.batal IS NULL)'),'servis 2024',schema) is None


def test_transaction_flags_must_apply_to_each_union_branch():
    from app.services.result_shape_guard import transaction_status_error
    schema={'tables':{'srvt_faktur':{'columns':[{'name':'batal'}]}}}
    good='SELECT SUM(grandtotal) FROM srvt_faktur WHERE NOT batal'
    assert transaction_status_error(good+' UNION ALL '+good,'faktur servis',schema) is None
    assert transaction_status_error(good+' UNION ALL SELECT SUM(grandtotal) FROM srvt_faktur','faktur servis',schema)


def test_vanna_requires_a_native_tool_without_forcing_sql_over_clarification():
    from types import SimpleNamespace
    module=vanna_engine._muat_agent_vanna_sdk()
    service=module.buat_layanan_llm_vanna(model='configured-model',api_key='not-real')
    tools=[SimpleNamespace(name=name,description=name,parameters={'type':'object','properties':{}})
           for name in ['run_sql','respond_to_conversation','explain_previous_result']]
    request=SimpleNamespace(tools=tools,messages=[],system_prompt=None,max_tokens=None,temperature=0.2)
    payload=service._build_payload(request)
    assert payload['tool_choice']=='required'
    assert {t['function']['name'] for t in payload['tools']}=={t.name for t in tools}
    assert payload['model']=='configured-model'
    assert payload['temperature']==0.2
    request.tools=[]
    assert 'tool_choice' not in service._build_payload(request)


def test_native_provider_can_finish_after_verified_data_without_repeating_sql():
    from types import SimpleNamespace
    module=vanna_engine._muat_agent_vanna_sdk()
    service=module.buat_layanan_llm_vanna(model='configured-model',api_key='not-real')
    tools=[SimpleNamespace(name='run_sql',description='sql',parameters={'type':'object','properties':{}})]
    request=SimpleNamespace(tools=tools,messages=[],system_prompt=None,max_tokens=None,
                            temperature=0.1,metadata={'verified_result_available':True})
    assert service._build_payload(request)['tool_choice']=='auto'
    request.metadata={'verified_result_available':False}
    assert service._build_payload(request)['tool_choice']=='required'


def test_final_answer_requires_latest_successful_execution_not_schema_or_rejected_sql():
    module=vanna_engine._muat_agent_vanna_sdk()
    sql='SELECT COUNT(*) FROM srvt_faktur'
    record={'ok':True,'sql':sql,'meta':False,'executed_sql':sql}
    result={'sql':sql,'meta':False}
    assert module.hasil_final_tersedia([record],[result])
    assert not module.hasil_final_tersedia([record],[])
    assert not module.hasil_final_tersedia([dict(record,ok=False)],[result])
    assert not module.hasil_final_tersedia([dict(record,meta=True)],[result])
    assert not module.hasil_final_tersedia([dict(record,sql='SELECT * FROM other')],[result])
    assert module.hasil_final_tersedia([dict(record,sql_final_verifier=sql+' LIMIT 500',executed_sql=sql+' LIMIT 500')],[dict(result,sql=sql+' LIMIT 500')])


def test_previous_execution_cannot_finish_a_failed_retry_of_the_same_sql():
    module=vanna_engine._muat_agent_vanna_sdk()
    sql='SELECT COUNT(*) FROM srvt_faktur'
    previous={'ok':True,'sql':sql,'meta':False,'executed_sql':sql}
    retry={'ok':True,'sql':sql,'meta':False}
    assert not module.hasil_final_tersedia([previous,retry],[{'sql':sql,'meta':False}])


@pytest.mark.parametrize('change',['none','earlier_rejection','later_rejection','later_execution','no_current_tool','tool_call','truncated','raw_tool','schema_only'])
def test_final_narrative_is_bound_to_latest_current_data_execution(change):
    from types import SimpleNamespace
    module=vanna_engine._muat_agent_vanna_sdk()
    sql='SELECT model,COUNT(*) FROM sales GROUP BY model'
    record={'ok':True,'sql':sql,'executed_sql':sql,'meta':False}
    records=[record];executions=[{'sql':sql,'meta':False}];timing={}
    response=SimpleNamespace(content='Model A tercatat 10 unit.',tool_calls=None,finish_reason='stop')
    if change=='earlier_rejection':records.insert(0,{'ok':False,'sql':'SELECT unknown','meta':False})
    if change=='tool_call':response.tool_calls=[object()]
    if change=='truncated':response.finish_reason='length'
    if change=='raw_tool':response.content='Results saved to file: query_results_secret.csv'
    if change=='schema_only':record['meta']=True
    module.catat_ringkasan_hasil_final(timing,response,records,executions,change!='no_current_tool')
    if change=='later_rejection':records.append({'ok':False,'sql':sql,'meta':False})
    if change=='later_execution':
        records.append(dict(record));executions.append(dict(executions[-1]))
    from app.services.agen.hasil_agen import ringkasan_hasil_final
    assert ringkasan_hasil_final(timing,records,executions)==(
        response.content if change in {'none','earlier_rejection'} else None)
    assert '_final_result_summary' not in timing


def test_literal_calendar_is_not_a_substitute_for_transaction_facts():
    fake="SELECT EXTRACT(MONTH FROM tanggal::date) AS bulan,SUM(unit) AS jumlah_unit FROM (VALUES ('2024-01-01',100)) t(tanggal,unit) WHERE tanggal::date>='2024-01-01' AND tanggal::date<'2025-01-01' GROUP BY 1"
    assert validate_vanna_result_shape(fake,'jumlah unit penjualan 2024 per bulan')
    assert validate_vanna_result_shape('WITH unused AS(SELECT * FROM untt_penjualan) '+fake,'jumlah unit penjualan 2024 per bulan')
    real="SELECT EXTRACT(MONTH FROM tanggal) AS bulan,COUNT(*) AS jumlah_unit FROM untt_penjualan WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01' GROUP BY 1"
    assert validate_vanna_result_shape(real,'jumlah unit penjualan 2024 per bulan') is None


def test_comparison_column_labels_keep_their_sql_year_and_quantity_type():
    from app.services.result_semantics import result_column_metadata
    sql="SELECT SUM(CASE WHEN EXTRACT(YEAR FROM tanggal)=2023 THEN hjakhir ELSE 0 END) AS nilai_a,SUM(CASE WHEN EXTRACT(YEAR FROM tanggal)=2024 THEN hjakhir ELSE 0 END) AS nilai_b,SUM(CASE WHEN EXTRACT(YEAR FROM tanggal)=2023 THEN 1 ELSE 0 END) AS unit_a FROM untt_penjualan"
    metadata=result_column_metadata(sql,['nilai_a','nilai_b','unit_a'])
    assert metadata['nilai_a']['label']=='Omzet Penjualan 2023'
    assert metadata['nilai_b']['label']=='Omzet Penjualan 2024'
    assert metadata['unit_a']['kind']=='quantity' and '2023' in metadata['unit_a']['label']


def test_detail_component_labels_use_each_measure_not_another_predicate():
    from app.services.result_semantics import result_column_metadata
    sql='SELECT SUM(CASE WHEN d.jenis=3 THEN d.subtotal ELSE 0 END) AS nilai_jasa,SUM(CASE WHEN d.jenis=1 THEN d.subtotal ELSE 0 END) AS nilai_part FROM srvt_fakturdetail d'
    metadata=result_column_metadata(sql,['nilai_jasa','nilai_part'])
    assert metadata['nilai_jasa']['label']=='Pendapatan Jasa'
    assert metadata['nilai_part']['label']=='Nilai Part Faktur'


def test_selected_income_ranking_cannot_substitute_a_count():
    q='mekanik terbaik 2024 berdasarkan pendapatan jasa'
    sql="SELECT m.kode,m.nama,COUNT(*) AS pendapatan_jasa FROM srvt_faktur f JOIN srvt_fakturdetail fd ON fd.nomor_faktur=f.nomor JOIN srvm_mechanic m ON m.kode=fd.kode_mechanic WHERE fd.jenis=3 AND f.tanggal>='2024-01-01' AND f.tanggal<'2025-01-01' GROUP BY m.kode,m.nama"
    assert validate_vanna_result_shape(sql,q)
    assert validate_vanna_result_shape(sql.replace('COUNT(*)','SUM(fd.subtotal)'),q) is None
