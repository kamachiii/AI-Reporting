"""Cross-shape regressions from tester01 3474, not prompt-specific patches."""
from app.services import vanna_engine, vanna_perbandingan
from app.services.vanna_context import request_context
from app.services.previous_result_context import latest_result_context, previous_result_context, explanation_error, ExplainPreviousResultArgs
from app.services.result_semantics import result_column_metadata
from app.services.result_shape_guard import validate_vanna_result_shape
import pytest


def test_latest_ranking_cohort_correction_wins():
    from app.services.vanna_context import ranking_context
    assert ranking_context('top 10 model setiap tahun; sekarang gabungan kedua tahun')['cohort']=='shared'
    assert ranking_context('top 10 model gabungan; sekarang masing-masing tahun')['cohort']=='per_period'


@pytest.mark.parametrize('cohort',['shared','per_period'])
def test_ranking_cohort_is_verified_not_just_titled(cohort):
    from app.services.result_shape_guard import structured_scope_error
    q='top 10 model pembelian 2024 vs 2025 berdasarkan jumlah transaksi '+('gabungan' if cohort=='shared' else 'setiap tahun')
    base="WITH b AS (SELECT EXTRACT(YEAR FROM tglinvoice) AS year,nomor FROM untt_pembelian),a AS (SELECT year,COUNT(*) AS n FROM b GROUP BY year) "
    partition='PARTITION BY year ' if cohort=='per_period' else ''
    sql=base+f'SELECT year,n,ROW_NUMBER() OVER({partition}ORDER BY n DESC) AS rn FROM a'
    sql='WITH r AS ('+sql+') SELECT * FROM r WHERE rn<=10'
    assert structured_scope_error(sql,request_context(q,q)) is None
    wrong=sql.replace('PARTITION BY year ','') if cohort=='per_period' else sql.replace('OVER(ORDER','OVER(PARTITION BY year ORDER')
    assert structured_scope_error(wrong,request_context(q,q))


def test_window_total_is_not_additive_per_returned_record():
    info=result_column_metadata('SELECT nomor,SUM(hpunit) OVER() AS total FROM untt_pembelian',['nomor','total'])
    assert info['total']['kind']=='money' and info['total']['additive'] is False


def test_exclusive_next_year_bound_does_not_count_as_that_year():
    sql="SELECT EXTRACT(YEAR FROM tglinvoice) AS year,COUNT(*) AS n FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2025-01-01' GROUP BY 1"
    # Query satu tahun kini sah sebagai bagian jawaban beberapa blok (PROGRES 3fv). Perlindungannya
    # pindah ke kelengkapan: batas atas eksklusif 2025-01-01 TIDAK membuat 2025 terhitung tercakup.
    from app.services.result_shape_guard import comparison_coverage_error
    assert 'tahun 2025' in comparison_coverage_error('bandingkan jumlah pembelian 2024 vs 2025',[sql])
    assert validate_vanna_result_shape(sql.replace("<'2025-01-01'","<'2026-01-01'"),'bandingkan jumlah pembelian 2024 vs 2025') is None


def test_narrative_does_not_compare_different_ranked_cohorts_or_sum_distinct_groups():
    cols=['year','model','jumlah'];rows=[[2024,'A',10],[2025,'B',5]]
    meta={'year':{'kind':'dimension','period_unit':'year'},'model':{'kind':'dimension'},'jumlah':{'kind':'quantity','additive':True}}
    q='top 5 model pembelian 2024 vs 2025 berdasarkan jumlah transaksi setiap tahun'
    narrative=vanna_engine._ringkasan_vanna_sdk_aman(q,'',rows,2,columns=cols,column_metadata=meta,request_spec=request_context(q,q))
    assert '%' not in narrative and 'berbeda' in narrative
    rows=[[2024,'A',10],[2024,'B',10],[2025,'A',5],[2025,'B',5]]
    meta['jumlah']['additive']=False
    narrative=vanna_engine._ringkasan_vanna_sdk_aman('bandingkan pembelian 2024 vs 2025','',rows,4,columns=cols,column_metadata=meta)
    assert '%' not in narrative and 'tidak dijumlahkan' in narrative


def test_ranking_direction_follows_latest_explicit_request():
    from app.services.result_shape_guard import structured_scope_error
    q='top 5 model pembelian 2024 berdasarkan jumlah transaksi terendah'
    sql='SELECT nomor,COUNT(*) AS n FROM untt_pembelian GROUP BY nomor ORDER BY n ASC LIMIT 5'
    spec=request_context(q,q)
    assert structured_scope_error(sql,spec) is None
    assert structured_scope_error(sql.replace('n ASC','n DESC'),spec)
    assert request_context(q,q+'; sekarang tertinggi')['ranking']['direction']=='desc'


def test_calendar_projection_follows_multiple_ctes_before_ranking_join():
    sql="WITH b AS (SELECT EXTRACT(YEAR FROM tglinvoice) AS thn,nomor FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2026-01-01'),a AS (SELECT thn,COUNT(*) AS n FROM b GROUP BY thn) SELECT a.thn AS tahun,a.n FROM a"
    assert validate_vanna_result_shape(sql,'bandingkan jumlah pembelian 2024 vs 2025') is None


def test_money_ranking_can_sum_verified_period_totals_through_own_alias():
    from app.services.result_shape_guard import structured_scope_error
    q='top 5 model pembelian 2024 vs 2025 berdasarkan nilai pembelian gabungan tertinggi'
    sql='WITH a AS (SELECT nomor AS model,SUM(hpunit) AS amount,COUNT(*) AS quantity FROM untt_pembelian GROUP BY nomor) SELECT model,SUM(amount) AS score FROM a GROUP BY model ORDER BY score DESC LIMIT 5'
    assert structured_scope_error(sql,request_context(q,q)) is None
    assert structured_scope_error(sql.replace('SUM(amount)','SUM(quantity)'),request_context(q,q))


@pytest.mark.parametrize('condition',['model IN (SELECT nama FROM untm_model LIMIT 10)','EXISTS(SELECT 1 FROM untm_model m WHERE m.nama=b.model)'])
def test_other_membership_subquery_is_not_scalar_dimension(condition):
    from app.services.result_shape_guard import validate_requested_result_shape
    sql=f"WITH b AS (SELECT m.nama AS model,1 AS quantity FROM untm_model m) SELECT CASE WHEN {condition} THEN model ELSE 'OTHER' END AS model,SUM(quantity) AS quantity FROM b GROUP BY 1"
    assert validate_requested_result_shape(sql,'jumlah unit per model') is None


def test_case_predicate_does_not_supply_a_missing_dimension():
    from app.services.result_shape_guard import validate_requested_result_shape
    sql="SELECT CASE WHEN m.nama IN (SELECT nama FROM untm_model) THEN 'semua' ELSE 'OTHER' END AS model,COUNT(*) AS quantity FROM untm_model m GROUP BY 1"
    assert validate_requested_result_shape(sql,'jumlah unit per model')


@pytest.mark.parametrize('wide',[True,False])
def test_comparison_lineage_accepts_cte_filter_metrics_and_labeled_union(wide):
    base="WITH b AS (SELECT EXTRACT(YEAR FROM tglinvoice) AS year,nomor FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2026-01-01'),a AS (SELECT COUNT(*) FILTER(WHERE year=2024) AS q2024,COUNT(*) FILTER(WHERE year=2025) AS q2025 FROM b) "
    query="SELECT q2024,q2025 FROM a" if wide else "SELECT year,quantity FROM (SELECT 2024 AS year,q2024 AS quantity FROM a UNION ALL SELECT 2025 AS year,q2025 AS quantity FROM a) x"
    q='bandingkan jumlah pembelian 2024 vs 2025'
    assert validate_vanna_result_shape(base+query,q) is None
    wrong=base.replace('COUNT(*) FILTER(WHERE year=2025)','COUNT(*) FILTER(WHERE year=2024)')
    assert validate_vanna_result_shape(wrong+query,q)


def test_ranking_can_add_two_count_measures_but_not_money_to_count():
    from app.services.result_shape_guard import structured_scope_error
    q='bandingkan jumlah pembelian 2024 vs 2025 per model top 10 berdasarkan jumlah transaksi gabungan'
    spec=request_context(q,q)
    base="WITH b AS (SELECT nomor,hpunit,EXTRACT(YEAR FROM tglinvoice) AS year FROM untt_pembelian),a AS (SELECT COUNT(*) FILTER(WHERE year=2024) AS q2024,COUNT(*) FILTER(WHERE year=2025) AS q2025,SUM(hpunit) AS money FROM b) "
    sql=base+'SELECT * FROM a ORDER BY q2024+q2025 DESC LIMIT 10'
    assert structured_scope_error(sql,spec) is None
    assert structured_scope_error(sql.replace('q2024+q2025 DESC','q2024+money DESC'),spec)


def test_distinct_conditional_counts_preserve_years_but_else_zero_counts_others():
    q='bandingkan jumlah pembelian 2024 vs 2025'
    sql="WITH b AS (SELECT nomor,EXTRACT(YEAR FROM tglinvoice) AS year FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2026-01-01'),a AS (SELECT COUNT(DISTINCT CASE WHEN year=2024 THEN nomor END) AS q2024,COUNT(DISTINCT CASE WHEN year=2025 THEN nomor END) AS q2025 FROM b) SELECT q2024,q2025 FROM a"
    assert validate_vanna_result_shape(sql,q) is None
    assert validate_vanna_result_shape(sql.replace('THEN nomor END','THEN nomor ELSE 0 END'),q)


def test_ranking_order_metric_need_not_be_projected_by_selection_cte():
    from app.services.result_shape_guard import structured_scope_error
    q='top 10 model pembelian 2024 vs 2025 berdasarkan jumlah transaksi gabungan'
    base='WITH a AS (SELECT m.nama AS model,COUNT(*) AS quantity,SUM(p.hpunit) AS money FROM untt_pembelian p JOIN untm_model m ON m.kode=p.kode_model GROUP BY m.nama) '
    assert structured_scope_error(base+'SELECT model FROM a ORDER BY quantity DESC LIMIT 10',request_context(q,q)) is None
    assert structured_scope_error(base+'SELECT model FROM a ORDER BY money DESC LIMIT 10',request_context(q,q))


@pytest.mark.parametrize('label',['15K','15 K','15.000 KM','15000 kilometer'])
def test_package_label_is_not_a_measured_transaction_count(label):
    ctx=previous_result_context({'source':'vanna','query_context':'servis berkala 15.000 km 2024','sql':"SELECT COUNT(*) AS kunjungan FROM srvt_wo WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'",'columns':['kunjungan'],'rows':[[0]],'row_count':1})
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=f'Paket servis {label} tidak memiliki kunjungan yang dihitung pada 2024.')) is None
    for text in ['Ada 15K transaksi.','Nilainya Rp 15K.','Paket servis 120K tidak memiliki kunjungan.']:
        assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=text))


@pytest.mark.parametrize('end',['31/12/2024','31-12-2024','2024-12-31','31 Desember, 2024','31 Des 2024'])
def test_verified_period_date_formats_are_labels_not_statistics(end):
    ctx=previous_result_context({'source':'vanna','query_context':'servis 2024','sql':"SELECT COUNT(*) AS kunjungan FROM srvt_wo WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'",'columns':['kunjungan'],'rows':[[0]],'row_count':1})
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=f'Periode berakhir {end}.')) is None
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Periode berakhir 31/12/2023.'))
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Jumlahnya 31 transaksi.'))


def test_package_reference_repair_identifies_its_own_tab_without_switching_data():
    ctx=previous_result_context({'source':'vanna','tabs':[{'id':'service','query_context':'servis 15.000 km 2024','sql':'SELECT COUNT(*) AS n FROM srvt_wo','columns':['n'],'rows':[[0]]},{'id':'sales','query_context':'penjualan 2024','sql':'SELECT COUNT(*) AS n FROM untt_penjualan','columns':['n'],'rows':[[12]]}]})
    error=explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['sales'],explanation='Paket servis 15K tidak memiliki kunjungan.'))
    assert "tab dengan label tersebut ['service']" in error
    assert ctx['tabs'][1]['rows']==[[12]]


def test_empty_result_distinction_is_not_a_claim_of_zero_value_transactions():
    ctx=previous_result_context({'source':'vanna','sql':'SELECT COUNT(*) AS n FROM untt_pembelian','columns':['n'],'rows':[[0]]})
    for text in ['Hasil kosong (tidak ada baris) berbeda dari nilai transaksi nol.','Hasil kosong berbeda dengan transaksi bernilai 0.']:
        assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=text)) is None
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Hasil kosong berbeda dari nilai transaksi nol, tetapi di sini semua transaksi bernilai nol.'))


def test_ranking_refinement_retains_years_count_and_other():
    history=[{'role':'assistant','query_context':'jumlah pembelian unit 2024 vs 2025'}]
    q='dipecah per tipe mobil 10 terlaku'
    resolved=vanna_engine._intent_vanna_dengan_riwayat(q,history)
    spec=request_context(q,resolved)
    assert spec['periods']==['2024','2025']
    assert spec['requested_count']==10
    next_q='sisanya masukkan Other dan jumlahkan semuanya'
    next_resolved=vanna_engine._intent_vanna_dengan_riwayat(next_q,[{'role':'assistant','query_context':resolved}])
    assert '2024' in next_resolved and '2025' in next_resolved and 'Other' in next_resolved


def test_correcting_purchase_date_keeps_unchanged_sales_domain():
    h=[{'role':'assistant','query_context':'penjualan 2023 dan pembelian 2024 per bulan'}]
    q='Untuk pembeliannya gunakan berdasarkan tanggal pembelian, bukan tanggal invoice. Penjualannya tetap.'
    spec=request_context(q,vanna_engine._intent_vanna_dengan_riwayat(q,h))
    assert spec['domains']['penjualan']['periods']==['2023']
    assert spec['domains']['pembelian']['periods']==['2024']
    assert spec['domains']['pembelian']['date_source'].endswith('.tanggal')


def test_explanation_failure_keeps_reference_but_data_failure_blocks_old_success():
    evidence={'query_id':9985,'tabs':[]}
    old={'role':'assistant','result_context':evidence}
    error={'role':'assistant','conversation_kind':'technical_failure','request_context':{'reference':{'operation':'explain_previous_result','query_id':9985}}}
    assert latest_result_context([old,error])==evidence
    assert latest_result_context([old,dict(error,request_context={'reference':{'operation':'data_query'}})]) is None


def test_exact_model_label_is_not_an_invented_metric():
    ctx=previous_result_context({'source':'vanna','sql':'SELECT nama FROM untm_model','columns':['nama'],'rows':[['HR-V 1.5 E CVT']],'row_count':1})
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Model HR-V 1.5 E CVT tersedia.')) is None
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Model HR-V 1.5 E CVT terjual 777 unit.'))


def test_average_metadata_does_not_claim_additive_money():
    sql='SELECT EXTRACT(YEAR FROM tanggal) AS tahun,AVG(hpunit) AS nilai FROM untt_pembelian GROUP BY 1'
    assert result_column_metadata(sql,['tahun','nilai'])['nilai']['aggregation']=='avg'


def test_purchase_comparison_is_not_called_sales():
    summary=vanna_perbandingan._ringkasan_komparasi_tahunan('jumlah dan nilai pembelian unit 2024 vs 2025',['thn','jumlah','nilai_pembelian'],[[2024,947,225713358000],[2025,338,72960660080]])
    assert 'pembelian' in summary and 'omzet' not in summary and 'penjualan' not in summary


@pytest.mark.parametrize('source',['tglinvoice','tanggal'])
@pytest.mark.parametrize('cte',[False,True])
def test_month_window_accepts_physical_date_alias_and_rejects_full_year(source,cte):
    q='jumlah pembelian 2024 per bulan April sampai Juni'+(' berdasarkan tanggal pembelian' if source=='tanggal' else '')
    sql=f"SELECT EXTRACT(MONTH FROM {source}) AS bulan,COUNT(*) AS jumlah FROM untt_pembelian WHERE {source}>='2024-04-01' AND {source}<'2024-07-01' GROUP BY 1"
    if cte:sql=f'WITH facts AS ({sql}) SELECT bulan,jumlah FROM facts'
    spec=request_context(q,q)
    assert validate_vanna_result_shape(sql,q,request_spec=spec) is None
    bad=sql.replace('2024-04-01','2024-01-01').replace('2024-07-01','2025-01-01')
    assert validate_vanna_result_shape(bad,q,request_spec=spec)


def test_other_projection_stays_text_even_if_its_predicate_uses_rank_count():
    sql="WITH b AS (SELECT nama,COUNT(*) AS jumlah FROM untm_model GROUP BY nama),r AS (SELECT *,ROW_NUMBER() OVER(ORDER BY jumlah DESC) AS rn FROM b) SELECT CASE WHEN rn<=10 THEN nama ELSE 'OTHER' END AS model,SUM(jumlah) AS jumlah FROM r GROUP BY 1"
    assert result_column_metadata(sql,['model','jumlah']).get('model',{}).get('kind')!='quantity'


def test_top_refinement_contract_detects_missing_ranking():
    q='jumlah pembelian 2024 per model top 10'
    spec=request_context(q,q)
    sql="SELECT nama AS model,COUNT(*) AS jumlah FROM untm_model GROUP BY nama LIMIT 500"
    assert validate_vanna_result_shape(sql,q,request_spec=spec)


@pytest.mark.parametrize('modifier',['perbulan','per kuartal','per tahun'])
def test_grain_change_keeps_ranking_filters_and_month_window(modifier):
    previous='jumlah pembelian 2024 vs 2025 per model top 10 gabungan kedua tahun; April sampai Juni; tanpa retur'
    resolved=vanna_engine._intent_vanna_dengan_riwayat(modifier,[{'role':'assistant','query_context':previous}])
    spec=request_context(modifier,resolved)
    assert spec['requested_count']==10 and spec['month_window']==[4,6]
    assert 'model' in spec['dimensions'] and 'tanpa retur' in resolved


def test_explicit_new_topic_does_not_inherit_old_period():
    q='ganti topik: per pelanggan'
    assert vanna_engine._intent_vanna_dengan_riwayat(q,[{'role':'assistant','query_context':'pembelian 2024'}])==q


def test_metric_word_in_refinement_is_not_a_new_domain():
    q='Dipecah per model mobil 10 terlaku berdasarkan jumlah pembelian gabungan kedua tahun. Tampilkan tahun, nama model, jumlah transaksi dan nilai pembelian. Pakai sepuluh model yang sama untuk kedua tahun.'
    resolved=vanna_engine._intent_vanna_dengan_riwayat(q,[{'role':'assistant','query_context':'jumlah dan nilai pembelian 2024 vs 2025'}])
    assert request_context(q,resolved)['periods']==['2024','2025']
    assert vanna_engine._fanout_multi_domain_vanna(resolved) is None


@pytest.mark.parametrize('question',['10 terlaku','top 10','10 tipe teratas','rincikan per model 10 terlaris','ambil 10 teratas'])
def test_short_ranking_paraphrases_keep_periods(question):
    old='pembelian 2024 vs 2025 per model'
    spec=request_context(question,vanna_engine._intent_vanna_dengan_riwayat(question,[{'role':'assistant','query_context':old}]))
    assert spec['periods']==['2024','2025'] and spec['requested_count']==10


def test_ambiguous_top_n_comparison_requires_cohort_choice_before_ai_interpretation():
    from app.services.vanna_request_state import unresolved_choice
    q='bandingkan jumlah unit penjualan 2024 vs 2025 per model kendaraan, ambil 10 teratas dan sisanya OTHER'
    spec=request_context(q,q)
    assert spec['requested_count']==10
    assert spec['ranking']['cohort'] is None
    assert unresolved_choice(spec,q) is not None


def test_ranking_metric_correction_changes_only_basis():
    old='jumlah pembelian 2024 vs 2025 per model top 10 berdasarkan jumlah transaksi gabungan'
    q='ubah ranking berdasarkan nilai pembelian tertinggi, yang lain tetap'
    spec=request_context(q,vanna_engine._intent_vanna_dengan_riwayat(q,[{'role':'assistant','query_context':old}]))
    assert spec['ranking']['basis']=='money' and spec['periods']==['2024','2025']


def test_semester_case_is_not_a_calendar_month_alias():
    meta=result_column_metadata('SELECT CASE WHEN EXTRACT(MONTH FROM tglinvoice)<=6 THEN 1 ELSE 2 END AS semester,COUNT(*) AS jumlah FROM untt_pembelian GROUP BY 1',['semester','jumlah'])
    assert meta.get('semester',{}).get('period_unit')!='month'


def test_ranking_order_traces_cte_metric_instead_of_label():
    from app.services.result_shape_guard import structured_scope_error
    q='pembelian 2024 per model top 10 berdasarkan nilai pembelian'
    spec=request_context(q,q)
    base='WITH b AS (SELECT kode_supplier AS model,COUNT(*) AS qty,SUM(hpunit) AS amount FROM untt_pembelian GROUP BY 1) SELECT model,qty,amount FROM b ORDER BY {metric} DESC LIMIT 10'
    assert structured_scope_error(base.format(metric='amount'),spec) is None
    assert structured_scope_error(base.format(metric='qty'),spec)


def test_visit_and_invoice_metrics_do_not_share_an_invented_source_date():
    q='jumlah kunjungan servis dan omzet faktur 2024'
    d=request_context(q,q)['domains']['servis']
    assert d['metric_sources']['quantity']['date_source']=='srvt_wo.tanggal'
    assert d['metric_sources']['amount']['date_source']=='srvt_faktur.tanggal'


def test_cte_count_alias_does_not_turn_into_model_dimension():
    meta=result_column_metadata('WITH b AS(SELECT COUNT(*) AS qty FROM untt_pembelian) SELECT qty AS model FROM b',['model'])
    assert meta['model']['kind']=='quantity'


def test_first_failed_request_creates_owned_context_and_exposes_only_optional_id(monkeypatch):
    import asyncio,json
    from unittest.mock import AsyncMock
    from app.routers.chat import _failure_response
    monkeypatch.setattr(vanna_engine,'ambil_atau_buat_conversation',AsyncMock(return_value=101))
    save=AsyncMock();monkeypatch.setattr(vanna_engine,'simpan_pesan',save)
    error=RuntimeError('provider unavailable')
    q='pembelian 2024';spec=request_context(q,q)
    asyncio.run(vanna_engine._simpan_konteks_gagal_vanna(object(),None,q,spec,error,user={'user_id':7},branch_code='TST_01'))
    assert error.conversation_id==101
    persisted=json.loads(save.await_args_list[-1].args[3]);assert persisted['request_context']['periods']==['2024']
    response=_failure_response(error,503,'Layanan tidak tersedia')
    data=json.loads(response.body)
    assert data['conversation_id']==101 and data['failure']['code']=='application_failure'
    assert 'admin_detail' not in data['failure']


def test_diagnosis_proof_accepts_verifier_normalization_but_not_unverified_sql():
    from app.services.previous_result_context import can_explain_verified_diagnosis
    execution={'sql':'SELECT COUNT(*) FROM untt_pembelian LIMIT 500','kolom':['count']}
    verdict={'ok':True,'sql':'select count(*) from untt_pembelian','sql_final_verifier':execution['sql']}
    assert can_explain_verified_diagnosis([verdict],[execution])
    assert not can_explain_verified_diagnosis([dict(verdict,sql_final_verifier='SELECT 777')],[execution])


def test_negated_empty_claim_is_not_a_claim_of_empty_transactions():
    ctx=previous_result_context({'source':'vanna','sql':'SELECT COUNT(*) AS jumlah FROM untt_pembelian','columns':['jumlah'],'rows':[[12]],'row_count':1})
    for text in ['Perubahan rincian bukan karena tidak ada transaksi.','Tidak ada transaksi yang hilang karena pengelompokan.']:
        assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=text)) is None
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Tidak ada transaksi.'))


def test_diagnostic_totals_do_not_have_to_repeat_display_groups():
    q='jumlah dan nilai pembelian 2024 vs 2025 per model top 10 berdasarkan jumlah transaksi gabungan; sisanya OTHER'
    spec=request_context(q,q);sql="SELECT EXTRACT(YEAR FROM tglinvoice) AS year,COUNT(*) AS jumlah,SUM(hpunit) AS nilai FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2026-01-01' GROUP BY 1"
    assert validate_vanna_result_shape(sql,q,request_spec=spec)
    assert validate_vanna_result_shape(sql,q,request_spec=dict(spec,purpose='diagnostic')) is None
    assert validate_vanna_result_shape(sql.replace(" AND tglinvoice<'2026-01-01'",''),q,request_spec=dict(spec,purpose='diagnostic'))


def test_diagnostic_preserves_fact_amount_filter_through_aliases():
    from app.services.previous_result_context import diagnostic_scope_error
    old="SELECT COUNT(*) FROM untt_pembelian p WHERE p.tglinvoice>='2024-01-01' AND p.tglinvoice<'2025-01-01' AND p.hpunit>=300000000"
    tab={'sql':old,'scope':'pembelian 2024','title':'Pembelian'}
    equivalent=old.replace(' p ',' q ').replace('p.','q.')
    assert diagnostic_scope_error(equivalent,tab) is None
    assert diagnostic_scope_error(equivalent.replace(' AND q.hpunit>=300000000',''),tab)


def test_explanation_can_reference_prior_labels_and_new_diagnostic_counts_together():
    import asyncio
    from types import SimpleNamespace
    from app.services.previous_result_context import build_previous_result_tools
    sql="SELECT COUNT(*) AS jumlah FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2025-01-01'"
    ctx=previous_result_context({'source':'vanna','query_context':'pembelian 2024','query_id':9,'sql':sql,'columns':['model','jumlah'],'rows':[['HR-V 1.5 E CVT',10]],'row_count':1})
    records=[];execution={'sql':sql,'kolom':['jumlah'],'baris':[{'jumlah':12}],'n_baris':1}
    tool,_=build_previous_result_tools(ctx,'jelaskan hasilnya',records,[{'sql':sql,'ok':True}],[execution],SimpleNamespace())
    result=asyncio.run(tool.execute(None,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Model HR-V 1.5 E CVT memiliki jumlah 10 pada rincian; diagnosis mengembalikan 12.')))
    assert result.success
    stored=previous_result_context({'source':'vanna','result_context':records[0]['result_context']})
    assert stored['tabs'][0]['additional_evidence'][0]['rows']==[[12]]


def test_explanation_can_use_verified_diagnosis_but_not_rejected_sql():
    import asyncio
    from types import SimpleNamespace
    from app.services.previous_result_context import build_previous_result_tools
    sql="SELECT COUNT(*) AS jumlah FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2025-01-01'"
    ctx=previous_result_context({'source':'vanna','query_context':'pembelian 2024','query_id':9,'sql':sql,'columns':['jumlah'],'rows':[[10]],'row_count':1})
    execution={'sql':sql,'kolom':['jumlah'],'baris':[{'jumlah':12}],'n_baris':1}
    for ok in (True,False):
        records=[]
        tool,_=build_previous_result_tools(ctx,'kenapa jumlahnya begitu?',records,[{'sql':sql,'ok':ok,'gate':'allowed' if ok else 'whitelist'}],[execution],SimpleNamespace())
        result=asyncio.run(tool.execute(None,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Diagnosis menghasilkan jumlah 12 pada cakupan pembelian.')))
        assert result.success is ok
        if ok:assert records[0]['evidence_origin']=='verified_diagnosis'
def test_filter_clause_after_calendar_group_does_not_become_dimensions():
    from app.services.result_shape_guard import requested_group_dimensions
    assert requested_group_dimensions('Total tiap tahun, berdasarkan tanggal invoice, tanpa batal dan retur.') == ['year']
    assert requested_group_dimensions('Rinci per model dan warna, tanpa batal dan retur.') == ['model','warna']


def test_complete_additive_groups_supply_per_year_explanation_evidence():
    sql="SELECT EXTRACT(YEAR FROM tglinvoice) AS year, model,COUNT(*) AS jumlah,SUM(hpunit) AS nilai FROM untt_pembelian GROUP BY 1,2"
    answer={'source':'vanna','sql':sql,'columns':['year','model','jumlah','nilai'],
            'rows':[[2024,'A',7,100],[2024,'OTHER',5,200],[2025,'A',2,40],[2025,'OTHER',3,60]],'row_count':4}
    ctx=previous_result_context(answer)
    text='Pembelian 2024 berjumlah 12 dengan nilai Rp 300; 2025 berjumlah 5 dengan nilai Rp 100.'
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=text)) is None
    assert ctx['tabs'][0]['derived_totals']
    for unsafe in [dict(answer,truncated=True),dict(answer,sql=sql.replace('COUNT(*)','COUNT(DISTINCT nomor)').replace('SUM(hpunit)','AVG(hpunit)'))]:
        assert explanation_error(previous_result_context(unsafe),ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=text))

def test_year_lineage_is_not_invalidated_by_unrelated_ranking_order_reference():
    sql="WITH b AS (SELECT EXTRACT(YEAR FROM tglinvoice) AS thn,nomor,hpunit FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2026-01-01'),a AS (SELECT thn,COUNT(*) AS n,SUM(hpunit) AS amount FROM b GROUP BY thn),t AS (SELECT thn FROM a ORDER BY amount DESC LIMIT 5) SELECT a.thn AS tahun,a.n FROM a JOIN t ON a.thn=t.thn ORDER BY t.amount"
    # Shape proof is separate from SQL validity: t.amount still fails EXPLAIN.
    assert validate_vanna_result_shape(sql,'bandingkan jumlah pembelian 2024 vs 2025') is None
    assert validate_vanna_result_shape(sql.replace('a.thn AS tahun','999 AS tahun'),'bandingkan jumlah pembelian 2024 vs 2025')

def test_explanation_may_count_returned_groups_without_inventing_missing_groups():
    sql="SELECT EXTRACT(YEAR FROM tglinvoice) AS year, model,COUNT(*) AS jumlah FROM untt_pembelian GROUP BY 1,2"
    ctx=previous_result_context({'source':'vanna','sql':sql,'columns':['year','model','jumlah'],
        'rows':[[2024,'A',12],[2024,'OTHER',5],[2025,'A',7]],'row_count':3})
    tab=ctx['tabs'][0]
    assert tab['dimension_cardinalities']['model']==2
    assert [d['group_count'] for d in tab['derived_totals']]==[2,1]
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Hasil menampilkan 2 kelompok model.')) is None
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Hasil menampilkan 4 kelompok model.'))

def test_empty_null_and_transaction_zero_definition_is_not_a_zero_value_claim():
    ctx=previous_result_context({'source':'vanna','sql':'SELECT COUNT(*) AS n FROM untt_pembelian','columns':['n'],'rows':[[0]],'row_count':1})
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Perlu dibedakan: tidak ada baris hasil, nilai NULL, dan nilai transaksi nol adalah tiga hal berbeda.')) is None
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Nilai transaksi nol adalah hasil transaksi ini.'))


def test_diagnostic_empty_claim_is_bound_to_returned_identity_and_year():
    original=previous_result_context({'source':'vanna','query_context':'pembelian 2024 vs 2025','sql':'SELECT model,COUNT(*) AS jumlah FROM untt_pembelian GROUP BY model','columns':['model','jumlah'],'rows':[['BR-V E CVT',27]],'row_count':1})
    sql="WITH b AS (SELECT model,EXTRACT(YEAR FROM tglinvoice) AS year,nomor FROM untt_pembelian WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2026-01-01') SELECT model,COUNT(*) FILTER(WHERE year=2024) AS n2024,COUNT(*) FILTER(WHERE year=2025) AS n2025 FROM b GROUP BY model"
    diagnosis=previous_result_context({'source':'vanna','sql':sql,'columns':['model','n2024','n2025'],'rows':[['BR-V E CVT',27,0]],'row_count':1})
    original['tabs'][0]['additional_evidence']=diagnosis['tabs']
    text='Tidak ada transaksi yang terhitung untuk model BR-V E CVT pada 2025 dalam filter ini.'
    assert explanation_error(original,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=text)) is None
    assert explanation_error(original,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=text.replace('2025','2024')))
    assert explanation_error(original,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation='Tidak ada transaksi.'))
