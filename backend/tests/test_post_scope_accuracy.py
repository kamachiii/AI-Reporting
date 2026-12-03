"""Post-scope regressions for evidence and misleading presentation."""
from app.services.result_semantics import result_column_metadata
from app.services.vanna_context import runtime_kb_items


def test_stored_purchase_value_does_not_certify_an_unverified_tax_formula():
    sql='SELECT SUM(p.hpunit) AS nilai FROM untt_pembelian p'
    info=result_column_metadata(sql,['nilai'])['nilai']
    assert info['kind']=='money'
    assert info['label']=='Nilai Pembelian Tercatat'


def test_runtime_schema_exposes_actual_composite_key_for_join_reasoning():
    schema={'tables':{'untt_datakendaraan':{'columns':[{'name':'norangka'},{'name':'nomor'}],
                                        'primary_key':['nomor','norangka']}}}
    item=next(i for i in runtime_kb_items(schema,{}) if i['id']=='schema:untt_datakendaraan')
    assert 'PRIMARY KEY (nomor, norangka)' in item['isi']
    assert 'norangka tidak otomatis unik' in item['isi']


def test_missing_primary_key_is_unknown_and_not_guessed_from_column_names():
    schema={'tables':{'untt_datakendaraan':{'columns':[{'name':'norangka'}]}}}
    item=next(i for i in runtime_kb_items(schema,{}) if i['id']=='schema:untt_datakendaraan')
    assert 'PRIMARY KEY (norangka)' not in item['isi']
    assert 'Keunikan kunci belum tersedia' in item['isi']


def test_runtime_primary_key_does_not_use_stale_kb_snapshot():
    schema={'tables':{'untt_datakendaraan':{'columns':[{'name':'nomor'},{'name':'norangka'}],
                                        'primary_key':['nomor']}}}
    kb={'glossary':[{'istilah':'snapshot','arti':'Table untt_datakendaraan columns: norangka PRIMARY KEY (norangka)'}]}
    item=next(i for i in runtime_kb_items(schema,kb) if i['id']=='schema:untt_datakendaraan')
    assert 'PRIMARY KEY (nomor)' in item['isi']
    assert 'PRIMARY KEY (norangka)' not in item['isi']


def test_primary_key_metadata_does_not_expose_excluded_columns():
    schema={'tables':{'vehicle':{'columns':[{'name':'vin'}],
                               'primary_key':['vin','private_token']}}}
    item=next(i for i in runtime_kb_items(schema,{}) if i['id']=='schema:vehicle')
    assert 'private_token' not in item['isi']
    assert 'PRIMARY KEY (vin)' not in item['isi']
    assert 'Keunikan kunci belum tersedia' in item['isi']


def explanation_context():
    return {'tabs':[
        {'id':'sub_servis','title':'Servis 15K (2024)','scope':'kunjungan servis 15K 2024 per bulan',
         'rows':[],'row_count':0,'columns':['bulan','jumlah'],'fact_status':'no_result_rows'},
        {'id':'sub_mobil','title':'Penjualan (2024)','scope':'penjualan 2024 per bulan',
         'rows':[[m,2] for m in range(1,13)],'row_count':12,'columns':['bulan','jumlah'],
         'fact_status':'values_present_or_unknown'}]}


def test_explanation_list_markers_are_not_claimed_transaction_counts():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation=(
        '1. Kunjungan servis 15K tahun 2024 tidak mengembalikan baris.\n'
        '2. Hasil kosong tidak berarti transaksi bernilai Rp0.'))
    assert explanation_error(explanation_context(),args) is None


def test_explanation_rejection_identifies_unreferenced_value_and_evidence_tab():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation='Servis kosong; penjualan menampilkan 12 bulan.')
    error=explanation_error(explanation_context(),args)
    assert error and '12' in error and 'sub_mobil' in error
    assert explanation_error(explanation_context(),args.model_copy(update={'tab_ids':['sub_servis','sub_mobil']})) is None


def test_explanation_list_marker_does_not_hide_a_fabricated_amount():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation='1. Pendapatan servis Rp999999.')
    assert explanation_error(explanation_context(),args)


def test_explanation_thousands_separator_is_not_a_list_marker():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation='1.000 rupiah pendapatan servis.')
    assert explanation_error(explanation_context(),args)


def test_explanation_year_at_line_start_is_not_a_list_marker():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation='2025. Tidak ada baris yang cocok.')
    assert explanation_error(explanation_context(),args)


def test_sdk_endpoint_whitespace_keeps_configured_provider_and_address():
    from app.services.vanna_engine import _konfigurasi_ai_vanna_sdk
    original={'provider':'Configured provider','model':'configured-model','base_url':'  https://example.test/v1 \r\n'}
    actual=_konfigurasi_ai_vanna_sdk(original)
    assert actual==dict(original,base_url='https://example.test/v1')
    assert original['base_url'].startswith('  ')


def test_sdk_endpoint_missing_protocol_is_config_error_not_sql_rejection():
    import pytest
    from app.services.vanna_engine import _konfigurasi_ai_vanna_sdk,AIConfigError
    with pytest.raises(AIConfigError,match='URL'):
        _konfigurasi_ai_vanna_sdk({'base_url':'example.test/v1'})


def test_sdk_blank_explicit_endpoint_does_not_fall_back_to_another_provider():
    import pytest
    from app.services.vanna_engine import _konfigurasi_ai_vanna_sdk,AIConfigError
    with pytest.raises(AIConfigError):_konfigurasi_ai_vanna_sdk({'base_url':' \n '})


def test_sdk_missing_endpoint_uses_platform_default_not_poc_provider():
    from app.services.vanna_engine import _konfigurasi_ai_vanna_sdk
    for config in [{'api_type':'openai'},{'api_type':'openai','base_url':None},
                   {'api_type':'openai','base_url':''}]:
        assert _konfigurasi_ai_vanna_sdk(config)['base_url']=='https://api.openai.com/v1'


def test_sdk_trailing_slashes_match_platform_endpoint_normalization():
    from app.services.vanna_engine import _konfigurasi_ai_vanna_sdk
    assert _konfigurasi_ai_vanna_sdk({'base_url':'https://example.test/v1/// '})['base_url']=='https://example.test/v1'


def test_explanation_kilometer_thousands_do_not_split_negation_sentence():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    text='Ini bukan berarti semua servis 15.000 km mempunyai nilai transaksi nol.'
    assert explanation_error(explanation_context(),ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation=text)) is None


def test_explanation_explicit_negation_paraphrases_are_accepted():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    for text in ['Hasil kosong tidak otomatis berarti nilai transaksi nol.',
                 'Hasil kosong tidak sama dengan transaksi bernilai nol.',
                 'Hasil kosong belum membuktikan nilai transaksi nol.']:
        assert explanation_error(explanation_context(),ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation=text)) is None


def test_negation_in_another_sentence_does_not_excuse_false_zero_claim():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    text='Hasil bukan data penjualan. Ini transaksi bernilai nol.'
    assert explanation_error(explanation_context(),ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation=text))


def monthly_sales_context():
    context=explanation_context()
    context['tabs'][1].update(sql=("SELECT EXTRACT(MONTH FROM tanggal) AS month,COUNT(*) AS units,SUM(hjakhir) AS amount "
        "FROM untt_penjualan WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01' GROUP BY 1 LIMIT 500"),
        columns=['month','units','amount'],rows=[[m,2,10000000] for m in range(1,13)],sample_complete=True)
    return context


def test_explanation_complete_monthly_totals_and_canonical_currency_are_evidence():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_mobil'],explanation='Penjualan 24 unit dengan nilai Rp 120 Juta selama 12 bulan.')
    assert explanation_error(monthly_sales_context(),args) is None


def test_explanation_does_not_sum_average_or_incomplete_monthly_samples():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    context=monthly_sales_context()
    args=ExplainPreviousResultArgs(tab_ids=['sub_mobil'],explanation='Penjualan 24 unit dengan nilai Rp 120 Juta.')
    context['tabs'][1]['sample_complete']=False
    assert explanation_error(context,args)
    context['tabs'][1]['sample_complete']=True
    context['tabs'][1]['sql']=context['tabs'][1]['sql'].replace('COUNT(*) AS units','AVG(qty) AS units').replace('SUM(hjakhir)','AVG(hjakhir)')
    assert explanation_error(context,args)


def test_explanation_cannot_turn_canonical_currency_into_an_unscaled_amount():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_mobil'],explanation='Nilai penjualan Rp 120.')
    assert explanation_error(monthly_sales_context(),args)


def test_empty_sibling_does_not_allow_claiming_both_tabs_empty():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis','sub_mobil'],explanation='Kedua tab tidak ada baris hasil yang cocok, bukan nilai transaksi nol.')
    assert explanation_error(explanation_context(),args)


def test_zero_hint_does_not_redirect_an_explicit_sales_question_to_empty_service():
    from app.services.previous_result_context import has_known_zero_reference
    from app.services.vanna_fanout_domain import _prompt_vanna_dengan_riwayat
    context=explanation_context()
    context['question']='servis 15K vs penjualan 2024 per bulan'
    assert not has_known_zero_reference('kenapa penjualan nol?',context)
    prompt=_prompt_vanna_dengan_riwayat('kenapa omzet penjualan besar?',[
        {'role':'assistant','result_context':context}])
    assert 'Rujukan untuk penjelasan hasil kosong/nol hitungan sudah tersedia:' not in prompt


def test_legacy_mixed_scope_does_not_override_the_empty_tab_domain():
    from app.services.previous_result_context import has_known_zero_reference
    context=explanation_context()
    context['tabs'][0]['scope']='bandingkan servis 15K vs penjualan 2024 per bulan'
    assert not has_known_zero_reference('kenapa penjualan nol?',context)


def test_mixed_tab_description_is_not_a_claim_that_both_are_empty():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis','sub_mobil'],
        explanation='Kedua tab memakai tahun 2024; hanya hasil servis kosong. Penjualan memiliki baris.')
    assert explanation_error(explanation_context(),args) is None


def test_monthly_evidence_accepts_timestamp_and_cte_date_aliases():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    args=ExplainPreviousResultArgs(tab_ids=['sub_mobil'],explanation='Penjualan 24 unit dengan nilai Rp 120 Juta.')
    context=monthly_sales_context()
    for sql in [context['tabs'][1]['sql'].replace('EXTRACT(MONTH FROM tanggal)',"DATE_TRUNC('month',tanggal)"),
                "WITH facts AS(SELECT EXTRACT(MONTH FROM tanggal) AS m,hjakhir FROM untt_penjualan) SELECT m AS month,COUNT(*) AS units,SUM(hjakhir) AS amount FROM facts GROUP BY m LIMIT 500"]:
        context['tabs'][1]['sql']=sql
        assert explanation_error(context,args) is None


def test_one_zero_count_does_not_make_the_entire_invoice_result_empty():
    from app.services.previous_result_context import previous_result_context
    sql='SELECT COUNT(*) AS total,COUNT(CASE WHEN grandtotal=0 THEN 1 END) AS zero,COUNT(CASE WHEN grandtotal IS NULL THEN 1 END) AS missing FROM srvt_faktur'
    tab=previous_result_context({'source':'vanna','sql':sql,'columns':['total','zero','missing'],
        'rows':[[14802,1174,0]],'row_count':1})['tabs'][0]
    assert tab['zero_count_columns']==['missing']
    assert tab['fact_status']=='values_present_or_unknown'


def test_filtered_zero_count_keeps_the_other_positive_counts():
    from app.services.previous_result_context import previous_result_context
    sql='SELECT COUNT(*) AS total,COUNT(*) FILTER(WHERE grandtotal IS NULL) AS missing FROM srvt_faktur'
    tab=previous_result_context({'source':'vanna','sql':sql,'columns':['total','missing'],
        'rows':[[14802,0]],'row_count':1})['tabs'][0]
    assert tab['zero_count_columns']==['missing']
    assert tab['fact_status']=='values_present_or_unknown'


def test_nullable_or_conditional_count_zero_is_not_population_absence():
    from app.services.previous_result_context import previous_result_context
    for sql in ['SELECT COUNT(nama) AS total FROM glbm_customer',
                'SELECT COUNT(CASE WHEN grandtotal IS NULL THEN 1 END) AS total FROM srvt_faktur']:
        tab=previous_result_context({'source':'vanna','sql':sql,'columns':['total'],'rows':[[0]],'row_count':1})['tabs'][0]
        assert tab['zero_count_columns']==['total']
        assert tab['fact_status']=='values_present_or_unknown'


def test_direct_transaction_identity_count_zero_remains_population_evidence():
    from app.services.previous_result_context import previous_result_context
    sql='SELECT COUNT(DISTINCT w.nomor) AS total FROM srvt_wo w WHERE NOT w.batal'
    tab=previous_result_context({'source':'vanna','sql':sql,'columns':['total'],'rows':[[0]],'row_count':1})['tabs'][0]
    assert tab['fact_status']=='no_counted_records'


def test_zero_visits_with_positive_invoice_amount_is_not_an_empty_tab():
    from app.services.previous_result_context import previous_result_context
    sql='SELECT (SELECT COUNT(*) FROM srvt_wo WHERE FALSE) AS visits,(SELECT SUM(grandtotal) FROM srvt_faktur) AS amount'
    tab=previous_result_context({'source':'vanna','sql':sql,'columns':['visits','amount'],
        'rows':[[0,1000000]],'row_count':1})['tabs'][0]
    assert tab['zero_count_columns']==['visits']
    assert tab['fact_status']=='values_present_or_unknown'


def test_explanation_year_boundaries_are_dates_not_new_statistics():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    context=explanation_context()
    context['tabs'][0]['sql']="SELECT COUNT(*) AS total FROM srvt_wo WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'"
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation='Cakupan dari 1 Januari 2024 sampai 31 Desember 2024 tidak mengembalikan baris.')
    assert explanation_error(context,args) is None


def test_calendar_boundary_does_not_authorize_an_unscaled_money_claim():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    context=explanation_context()
    context['tabs'][0]['sql']="SELECT COUNT(*) AS total FROM srvt_wo WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'"
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation='Pendapatan Rp31 pada 31 Desember 2024.')
    assert explanation_error(context,args)


def test_unproven_date_is_not_authorized_by_an_unused_cte():
    from app.services.previous_result_context import explanation_error,ExplainPreviousResultArgs
    context=explanation_context()
    context['tabs'][0]['sql']="WITH unused AS(SELECT * FROM srvt_wo WHERE tanggal='2024-03-31') SELECT COUNT(*) FROM srvt_wo WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'"
    args=ExplainPreviousResultArgs(tab_ids=['sub_servis'],explanation='Cakupan berakhir 31 Maret 2024.')
    assert explanation_error(context,args)
