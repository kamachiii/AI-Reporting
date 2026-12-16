"""Evidence for a replaced Agent summary must survive in the private audit."""
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
from app.services.summary_evidence import build_summary_evidence, result_context_for_agent
from app.services.result_semantics import result_column_metadata
import json
from pathlib import Path
import pytest

SQL = ('SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, m.nama AS model, '
       'COUNT(p.nomor) AS unit, SUM(p.hjakhir) AS omzet FROM untt_penjualan p '
       'JOIN untm_model m ON p.model=m.kode GROUP BY 1,2')
COLS = ['tahun', 'model', 'unit', 'omzet']
ROWS = [[2024, 'BRIO', 354, 70_623_000_000],
        [2024, 'HR-V 1.5 E CVT', 153, 30_523_500_000],
        [2025, 'BRIO', 134, 26_733_000_000]]


def test_rejected_summary_records_draft_and_exact_unmatched_numbers():
    draft = "HR-V 1.5 E CVT terjual 999 unit pada 2024."
    evidence = {}
    visible = _ringkasan_vanna_sdk_aman(
        "model terjual 2024", draft, [["HR-V 1.5 E CVT", 153]], 1,
        diagnostics=evidence)
    assert evidence['agent_summary'] == draft
    assert evidence['rejected_numbers'] == [999.0]
    assert evidence['removed_labels'] == ['HR-V 1.5 E CVT']
    assert evidence['decision'] == 'rejected'
    assert evidence['reason'] == 'unsupported_numbers'
    assert "999" not in visible and "ada di tabel" in visible
    assert "belum bisa dipastikan" not in visible


def test_accepted_summary_records_decision_without_changing_text():
    draft = "HR-V 1.5 E CVT terjual 153 unit pada 2024."
    evidence = {}
    assert _ringkasan_vanna_sdk_aman(
        "model terjual 2024", draft, [["HR-V 1.5 E CVT", 153]], 1,
        diagnostics=evidence) == draft
    assert evidence['decision'] == 'accepted'
    assert evidence['rejected_numbers'] == []


def test_empty_result_and_preview_have_distinct_replacement_reasons():
    empty, preview = {}, {}
    _ringkasan_vanna_sdk_aman('data servis', 'Pendapatan nol.', [], 0,
                            diagnostics=empty)
    _ringkasan_vanna_sdk_aman('data servis', 'Total semua data 500.', [[1]] * 500,
                            500, diagnostics=preview)
    assert empty['reason'] == 'empty_result'
    assert preview['reason'] == 'preview_limit'
    assert empty['agent_summary'] == 'Pendapatan nol.'
    assert preview['decision'] == 'replaced'


def test_live_audit_numbers_have_reproducible_sources():
    fixture = json.loads((Path(__file__).parent / 'fixtures/summary-audit-11212.json').read_text(encoding='utf8'))
    diagnostics = {}
    draft = fixture['draft']
    assert _ringkasan_vanna_sdk_aman(
        fixture['query_context'], draft, fixture['rows'], fixture['row_count'],
        columns=fixture['columns'], sql=fixture['sql'], diagnostics=diagnostics) == draft
    assert diagnostics['rejected_numbers'] == []
    assert diagnostics['rejected_money_phrases'] == []
    assert diagnostics['dimension_cardinalities']['model'] == 22
    assert {x['period']['tahun']: x['totals']['jumlah_unit']
            for x in diagnostics['group_totals']} == {2024: 952, 2025: 350}
    assert any(x['text'] == 'Rp 70,6 M' and x['source_value'] == 70_623_000_000
               for x in diagnostics['matched_money_phrases'])


def test_live_pivot_audit_accepts_actual_periods_but_rejects_invented_group_count():
    f = json.loads((Path(__file__).parent / 'fixtures/summary-audit-11237.json').read_text(encoding='utf8'))
    bad_evidence = {}
    bad = _ringkasan_vanna_sdk_aman(f['query_context'], f['draft'], f['rows'], f['row_count'],
                                 columns=f['columns'], sql=f['sql'], diagnostics=bad_evidence)
    assert bad != f['draft']
    assert bad_evidence['rejected_numbers'] == [16.0]
    assert bad_evidence['period_years'] == [2024, 2025]
    assert bad_evidence['period_membership']['model']['common_to_all_periods'] == 15
    corrected_count = f['draft'].replace('(16 model)', '(15 model)')
    assert _ringkasan_vanna_sdk_aman(f['query_context'], corrected_count, f['rows'], f['row_count'],
                                   columns=f['columns'], sql=f['sql']) == corrected_count


@pytest.mark.parametrize('sql,expected', [
    ("SELECT COUNT(*) AS n FROM sales WHERE tanggal >= DATE '2024-01-01' AND tanggal < DATE '2026-01-01'", [2024,2025]),
    ("SELECT COUNT(*) AS n FROM sales WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01'", [2024]),
    ("SELECT COUNT(*) AS n FROM sales WHERE EXTRACT(YEAR FROM tanggal) IN (2023,2024)", [2023,2024]),
    ("SELECT COUNT(*) AS unit_2024 FROM sales", []),
    ("SELECT COUNT(*) AS n FROM sales WHERE tanggal >= '2024-01-01' OR tanggal < '2026-01-01'", []),
    ("WITH unused AS (SELECT * FROM sales WHERE EXTRACT(YEAR FROM tanggal)=2023) SELECT COUNT(*) AS n FROM sales", []),
])
def test_period_evidence_requires_reachable_calendar_predicates(sql, expected):
    column = 'unit_2024' if 'AS unit_2024' in sql else 'n'
    assert build_summary_evidence(sql, [column], [[7]], 1)['period_years'] == expected


@pytest.mark.parametrize('phrase,accepted', [
    ('Rp 70,6 M', True), ('Rp 70,62 miliar', True), ('Rp 70,623 miliar', True),
    ('Rp 70.623 juta', True), ('Rp 70,7 M', False), ('Rp 70,6 juta', False),
    ('Rp 354 miliar', False), ('Rp 26,73 miliar', True),
])
def test_currency_scale_and_rounding_match_money_not_count(phrase, accepted):
    draft = 'Nilai penjualan ' + phrase + '.'
    evidence = {}
    visible = _ringkasan_vanna_sdk_aman('penjualan per model', draft, ROWS, 3,
                                     columns=COLS, sql=SQL, diagnostics=evidence)
    assert (visible == draft) is accepted
    assert (evidence['decision'] == 'accepted') is accepted


def test_derived_totals_never_sum_averages_distinct_or_incomplete_groups():
    for aggregate in ('AVG(p.hjakhir)', 'COUNT(DISTINCT p.nomor)'):
        sql = 'SELECT m.nama AS model, ' + aggregate + ' AS nilai FROM untt_penjualan p JOIN untm_model m ON p.model=m.kode GROUP BY 1'
        evidence = build_summary_evidence(sql, ['model', 'nilai'], [['BRIO', 10], ['HR-V', 20]], 2)
        assert evidence['group_totals'] == []
        assert 30 not in evidence['allowed_numbers']
    evidence = build_summary_evidence(SQL, COLS, ROWS, 500)
    assert evidence['group_totals'] == []
    assert evidence['dimension_cardinalities'] == {}


def test_reordering_complete_groups_preserves_numeric_evidence():
    forward = build_summary_evidence(SQL, COLS, ROWS, 3)
    backward = build_summary_evidence(SQL, COLS, list(reversed(ROWS)), 3)
    assert set(forward['allowed_numbers']) == set(backward['allowed_numbers'])
    assert forward['dimension_cardinalities'] == backward['dimension_cardinalities']


def test_tool_context_over_1000_characters_keeps_whole_rows_and_labels():
    records = [dict(zip(COLS, [2024, 'MODEL 1.5 CVT ' + str(i), i, i * 1000000])) for i in range(37)]
    payload = result_context_for_agent(SQL, COLS, records, 37)
    assert len(payload) > 1000
    result = json.loads(payload)
    assert result['context_complete'] is True
    assert result['display_truncated'] is False
    assert result['rows'] == records
    assert result['rows'][-1]['model'] == 'MODEL 1.5 CVT 36'


def test_model_context_sample_is_distinct_from_display_limit():
    records = [dict(zip(COLS, row)) for row in ROWS]
    result = json.loads(result_context_for_agent(SQL, COLS, records, 3, max_chars=100))
    assert result['context_complete'] is False
    assert result['display_truncated'] is False
    assert result['rows'] == records[:result['rows_in_context']]
    assert result['group_totals']  # Full backend result still supplies proven totals.


def test_live_calendar_statistics_are_annotations_not_business_measures():
    f=json.loads((Path(__file__).parent/'fixtures/summary-audit-11286.json').read_text(encoding='utf8'))
    metadata=result_column_metadata(f['sql'],f['columns'])
    assert metadata['jumlah_tahun']['kind']=='annotation'
    assert metadata['tahun_awal']['kind']=='annotation'
    assert metadata['jumlah_unit']['kind']=='quantity'
    assert metadata['total_penjualan']['kind']=='money'
    evidence={}
    assert _ringkasan_vanna_sdk_aman(f['query_context'],f['draft'],f['rows'],f['row_count'],
        columns=f['columns'],column_metadata=metadata,sql=f['sql'],diagnostics=evidence)==f['draft']
    assert evidence['decision']=='accepted'


def test_distinct_customer_count_is_still_non_additive_business_measure():
    sql='SELECT model,COUNT(DISTINCT customer_id) AS jumlah_tahun FROM sales GROUP BY model'
    info=result_column_metadata(sql,['model','jumlah_tahun'])['jumlah_tahun']
    assert info['kind']=='quantity' and info['additive'] is False


def test_monthly_facts_use_complete_disjoint_groups_even_when_agent_rows_are_sampled():
    sql=SQL.replace('m.nama AS model', 'EXTRACT(MONTH FROM p.tanggal)::int AS bulan, m.nama AS model').replace('GROUP BY 1,2','GROUP BY 1,2,3')
    cols=['tahun','bulan','model','unit','omzet']
    records=[dict(zip(cols,row)) for row in [[2024,1,'A',10,100],[2024,1,'B',4,40],[2024,2,'A',3,30]]]
    context=json.loads(result_context_for_agent(sql,cols,records,3,max_chars=100))
    assert context['context_complete'] is False
    totals={tuple(r['period'].values()):r['totals'] for r in context['monthly_totals']}
    assert totals[(2024,1)]=={'unit':14,'omzet':140}
    assert totals[(2024,2)]=={'unit':3,'omzet':30}
    incomplete=build_summary_evidence(sql,cols,[list(r.values()) for r in records],3,complete=False)
    assert incomplete['monthly_totals']==[]


@pytest.mark.parametrize('audit_id',[11292,11295,11316,11419,11474])
def test_live_dates_and_model_totals_are_supported_in_summary(audit_id):
    f=json.loads((Path(__file__).parent/f'fixtures/summary-audit-{audit_id}.json').read_text(encoding='utf8'))
    evidence={}
    assert _ringkasan_vanna_sdk_aman(f['query_context'],f['draft'],f['rows'],f['row_count'],
        columns=f['columns'],sql=f['sql'],column_metadata=result_column_metadata(f['sql'],f['columns']),diagnostics=evidence)==f['draft']
    assert evidence['rejected_numbers']==[]
    if audit_id==11292:assert evidence['matched_dates'][0]['source_date']=='2025-12-31'


def test_presence_membership_carries_exact_full_result_labels():
    f=json.loads((Path(__file__).parent/'fixtures/summary-audit-11316.json').read_text(encoding='utf8'))
    proof=build_summary_evidence(f['sql'],f['columns'],f['rows'],f['row_count'])['period_membership']['model']
    assert proof['common_to_all_periods']==15
    assert proof['exclusive_to_period']=={'2024':5,'2025':2}
    assert 'BRIO RS MT' in proof['exclusive_members']['2024']
    assert 'WR-V 1.5 RS CVT TWO TONE' in proof['common_members']
    changed=f['sql'].replace('THEN 1 ELSE 0','THEN 99 ELSE 0')
    assert build_summary_evidence(changed,f['columns'],f['rows'],f['row_count'])['period_membership']=={}


def test_boolean_presence_does_not_invert_absence_into_membership():
    f=json.loads((Path(__file__).parent/'fixtures/summary-audit-11474.json').read_text(encoding='utf8'))
    proof=build_summary_evidence(f['sql'],f['columns'],f['rows'],f['row_count'])['period_membership']['model']
    assert proof['common_to_all_periods']==15
    assert proof['exclusive_to_period']=={'2024':5,'2025':2}
    inverted=f['sql'].replace('END) = 1','END) = 0')
    assert build_summary_evidence(inverted,f['columns'],f['rows'],f['row_count'])['period_membership']=={}


def test_model_order_facts_use_full_monthly_result_not_sample_or_money_ranking():
    f=json.loads((Path(__file__).parent/'fixtures/summary-audit-11295.json').read_text(encoding='utf8'))
    records=[dict(zip(f['columns'],row)) for row in f['rows']]
    context=json.loads(result_context_for_agent(f['sql'],f['columns'],records,f['row_count'],max_chars=100))
    assert context['context_complete'] is False
    facts=context['dimension_order_facts']['model']
    count_2025=next(r for r in facts if r['period']=={'tahun':2025} and r['metric']=='jumlah_unit')
    assert count_2025['largest_values'][0]=={'value':134.0,'groups':['BRIO SATYA E CVT']}
    assert count_2025['largest_values'][1]=={'value':87.0,'groups':['HR-V 1.5 E CVT']}


def test_order_facts_preserve_ties_and_separate_metrics_without_totalizing_avg():
    sql='SELECT tahun,model,COUNT(id) AS unit,SUM(hjakhir) AS nominal FROM sales GROUP BY tahun,model'
    cols=['tahun','model','unit','nominal']
    # Use EXTRACT to establish the temporal dimension from SQL lineage.
    sql=sql.replace('SELECT tahun','SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun')
    rows=[[2024,'A',10,20],[2024,'B',10,30],[2024,'C',5,40]]
    proof=build_summary_evidence(sql,cols,rows,3)['dimension_order_facts']['model']
    unit=next(r for r in proof if r['metric']=='unit')
    assert unit['largest_values'][0]=={'value':10.0,'groups':['A','B']}
    assert unit['smallest_values'][0]=={'value':5.0,'groups':['C']}
    other=next(r for r in proof if r['metric']=='nominal')
    assert other['largest_values'][0]=={'value':40.0,'groups':['C']}
    assert build_summary_evidence(sql,cols,rows,3,complete=False)['dimension_order_facts']=={}
    nonadditive=build_summary_evidence(sql.replace('COUNT(id)','AVG(id)'),cols,rows,3)['dimension_order_facts']['model']
    assert {r['metric'] for r in nonadditive}=={'nominal'}


@pytest.mark.parametrize('dimension,rows,question',[
    ('model',[['A',100],['B',200]],'rata-rata nilai penjualan per model'),
    ('EXTRACT(YEAR FROM tanggal)::int AS tahun',[[2024,100],[2025,200]],'bandingkan rata-rata nilai penjualan 2024 vs 2025')])
def test_supported_average_summary_is_preserved_without_inventing_additive_total(dimension,rows,question):
    sql=f'SELECT {dimension},AVG(hjakhir) AS rata_rata_nilai FROM untt_penjualan GROUP BY 1'
    cols=['model' if dimension=='model' else 'tahun','rata_rata_nilai']
    draft='Rata-rata nilai kelompok pertama Rp 100 dan kelompok kedua Rp 200.'
    evidence={}
    assert _ringkasan_vanna_sdk_aman(question,draft,rows,2,columns=cols,
        column_metadata=result_column_metadata(sql,cols),sql=sql,diagnostics=evidence)==draft
    rejected={}
    _ringkasan_vanna_sdk_aman(question,'Total gabungan Rp 300.',rows,2,columns=cols,
        column_metadata=result_column_metadata(sql,cols),sql=sql,diagnostics=rejected)
    assert rejected['decision']=='rejected' and rejected['rejected_numbers']==[300.0]
    assert build_summary_evidence(sql,cols,rows,2)['group_totals']==[]


def test_period_grouping_is_not_itself_a_ranking_request():
    from app.services.vanna_context import request_context
    q='rata-rata nilai penjualan per model masing-masing tahun 2024 dan 2025'
    sql='SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun,model,AVG(hjakhir) AS mean FROM untt_penjualan GROUP BY 1,2'
    rows=[[2024,'A',100],[2025,'B',200]];cols=['tahun','model','mean']
    draft='Rata-rata A Rp 100 pada 2024 dan B Rp 200 pada 2025.'
    assert _ringkasan_vanna_sdk_aman(q,draft,rows,2,columns=cols,sql=sql,
        column_metadata=result_column_metadata(sql,cols),request_spec=request_context(q,q))==draft


def test_separate_ranking_keeps_supported_narrative_and_explains_selected_scope():
    draft='BRIO terjual 354 unit pada 2024 dan 134 pada 2025; HR-V 1.5 E CVT terjual 153 pada 2024.'
    diagnostics={}
    visible=_ringkasan_vanna_sdk_aman('dua model teratas masing-masing tahun 2024 dan 2025',
        draft,ROWS,3,columns=COLS,sql=SQL,column_metadata=result_column_metadata(SQL,COLS),
        request_spec={'ranking':{'count':2,'cohort':'per_period','include_other':False}},
        diagnostics=diagnostics)
    assert visible.startswith(draft)
    assert 'kelompok terpilih' in visible and 'populasi' in visible
    assert diagnostics['decision']=='accepted'
    assert diagnostics['scope_note']=='different_ranked_groups_per_period'


def test_separate_ranking_still_checks_unsupported_numbers_before_showing_narrative():
    diagnostics={}
    visible=_ringkasan_vanna_sdk_aman('dua model teratas masing-masing tahun 2024 dan 2025',
        'BRIO terjual 999 unit.',ROWS,3,columns=COLS,sql=SQL,
        column_metadata=result_column_metadata(SQL,COLS),
        request_spec={'ranking':{'count':2,'cohort':'per_period','include_other':False}},
        diagnostics=diagnostics)
    assert diagnostics['decision']=='rejected' and diagnostics['rejected_numbers']==[999.0]
    assert '999' not in visible


def test_separate_ranking_without_narrative_retains_explicit_scope_fallback():
    diagnostics={}
    visible=_ringkasan_vanna_sdk_aman('dua model teratas masing-masing tahun 2024 dan 2025',
        '',ROWS,3,columns=COLS,sql=SQL,column_metadata=result_column_metadata(SQL,COLS),
        request_spec={'ranking':{'count':2,'cohort':'per_period','include_other':False}},
        diagnostics=diagnostics)
    assert visible.startswith('Ranking dipilih terpisah per periode.')
    assert diagnostics['decision']=='replaced' and diagnostics['reason']=='incomparable_ranking_groups'


def test_ranked_membership_is_not_evidence_of_absence_from_source_transactions():
    f=json.loads((Path(__file__).parent/'fixtures/summary-audit-11597.json').read_text(encoding='utf8'))
    records=[dict(zip(f['columns'],row)) for row in f['rows']]
    context=json.loads(result_context_for_agent(f['sql'],f['columns'],records,f['row_count']))
    proof=context['period_membership']['model']
    assert proof['common_to_all_periods']==9
    assert proof['exclusive_members']=={'2024':['BR-V E CVT'],'2025':['All New Civic RS CVT']}
    assert proof['population_absence_proven'] is False
    assert 'tidak ada catatan yang cocok pada periode pembanding' not in context['membership_meaning']
    assert 'di luar ranking' in context['membership_meaning']


def test_prior_ranked_result_refreshes_legacy_observation_meaning_without_changing_data():
    from app.services.previous_result_context import previous_result_context
    f=json.loads((Path(__file__).parent/'fixtures/summary-audit-11597.json').read_text(encoding='utf8'))
    legacy={'question':f['query_context'],'query_id':f['query_id'],'tabs':[
        {'id':'result_0','title':'Ranking','scope':f['query_context'],'sql':f['sql'],
         'columns':f['columns'],'rows':f['rows'],'row_count':f['row_count'],
         'observation_basis':{'meaning':'tidak ada catatan yang cocok pada periode pembanding'}}]}
    refreshed=previous_result_context({'source':'vanna','result_context':legacy})
    proof=refreshed['tabs'][0]
    assert refreshed['query_id']==f['query_id'] and proof['rows']==f['rows']
    assert proof['observation_basis']['population_absence_proven'] is False
    assert 'di luar ranking' in proof['observation_basis']['meaning']


def test_rank_position_is_sourced_from_sql_order_not_row_position_or_a_new_count():
    from app.services.previous_result_context import previous_result_context,explanation_error,ExplainPreviousResultArgs
    f=json.loads((Path(__file__).parent/'fixtures/ranked-explanation-11619.json').read_text(encoding='utf8'))
    context=previous_result_context({'source':'vanna','question':f['question'],
        'sql':f['sql'],'columns':f['columns'],'rows':list(reversed(f['rows'])),
        'row_count':f['row_count'],'query_id':f['query_id']})
    good=ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=f['explanation'])
    assert explanation_error(context,good,answer_checks_enabled=False) is None
    for wrong in [f['explanation'].replace('peringkat ke-7','peringkat ke-8'),
                  'BR-V E CVT memiliki 7 transaksi pada 2024.']:
        assert explanation_error(context,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=wrong),
            answer_checks_enabled=False) is not None


def test_rank_position_requires_a_complete_contiguous_prefix_of_sql_ranking():
    f=json.loads((Path(__file__).parent/'fixtures/ranked-explanation-11619.json').read_text(encoding='utf8'))
    proof=build_summary_evidence(f['sql'],f['columns'],f['rows'],f['row_count'])
    ranks=proof['rank_positions']
    assert any(r['group']=={'model':'BR-V E CVT'} and r['period']=={'tahun':2024} and r['rank']==7 for r in ranks)
    assert build_summary_evidence(f['sql'],f['columns'],f['rows'],f['row_count'],complete=False)['rank_positions']==[]
    gap=f['sql'].replace('rn <= 10','rn >= 7')
    assert gap!=f['sql'] and build_summary_evidence(gap,f['columns'],f['rows'],f['row_count'])['rank_positions']==[]
    filtered=f['sql'].replace('rn <= 10',"rn <= 10 AND model <> 'BRIO SATYA E CVT'")
    assert build_summary_evidence(filtered,f['columns'],f['rows'],f['row_count'])['rank_positions']==[]


def test_rank_position_does_not_guess_ties_cut_off_rows_or_replaced_ordered_measure():
    f=json.loads((Path(__file__).parent/'fixtures/ranked-explanation-11619.json').read_text(encoding='utf8'))
    rows=[list(r) for r in f['rows']]
    rows[1][2]=rows[0][2]
    facts=build_summary_evidence(f['sql'],f['columns'],rows,len(rows))['rank_positions']
    assert not any(r['period']=={'tahun':2024} and r['group']['model'] in {'BRIO SATYA E CVT','HR-V 1.5 E CVT'} for r in facts)
    assert any(r['period']=={'tahun':2024} and r['group']['model']=='BRIO SATYA E MT CKD' and r['rank']==3 for r in facts)
    capped=f['sql'].replace('LIMIT 500','LIMIT 5')
    assert build_summary_evidence(capped,f['columns'],f['rows'][:5],5)['rank_positions']==[]
    replaced=f['sql'].replace('SELECT thn, model, unit, ROW_NUMBER()', 'SELECT thn, model, unit * 0 AS unit, ROW_NUMBER()')
    assert replaced!=f['sql'] and build_summary_evidence(replaced,f['columns'],f['rows'],20)['rank_positions']==[]


def test_rank_ordinal_binding_also_applies_to_main_summary_without_authorizing_counts():
    f=json.loads((Path(__file__).parent/'fixtures/ranked-explanation-11619.json').read_text(encoding='utf8'))
    for rank,accepted in [(7,True),(8,False)]:
        evidence={}
        draft=f'BR-V E CVT berada pada peringkat ke-{rank} pada 2024 dengan 29 unit.'
        shown=_ringkasan_vanna_sdk_aman(f['question'],draft,f['rows'],20,
            columns=f['columns'],sql=f['sql'],diagnostics=evidence)
        assert (shown==draft) is accepted
        assert evidence['decision']==('accepted' if accepted else 'rejected')
        if accepted:assert evidence['matched_rank_phrases'][0]['rank']==7
        else:assert evidence['rejected_rank_phrases'][0]['expected_rank']==7


def test_markdown_row_numbers_are_formatting_but_table_values_remain_checked():
    f=json.loads((Path(__file__).parent/'fixtures/ranked-table-summary-11625.json').read_text(encoding='utf8'))
    evidence={}
    visible=_ringkasan_vanna_sdk_aman(f['question'],f['draft'],f['rows'],20,
        columns=f['columns'],sql=f['sql'],diagnostics=evidence)
    assert visible==f['draft'] and evidence['decision']=='accepted'
    bad=f['draft'].replace('| 7 | BR-V E CVT | 29 |','| 7 | BR-V E CVT | 999 |')
    evidence={}
    assert _ringkasan_vanna_sdk_aman(f['question'],bad,f['rows'],20,
        columns=f['columns'],sql=f['sql'],diagnostics=evidence)!=bad
    assert evidence['rejected_numbers']==[999.0]


def test_table_first_column_is_not_a_row_marker_without_an_explicit_numbering_header():
    from app.services.summary_evidence import remove_table_row_numbers
    value_table='| Unit | Model |\n|---|---|\n| 1 | A |\n| 2 | B |'
    assert remove_table_row_numbers(value_table)==(value_table,[])
    formatted='| # | Unit |\n|---|---|\n| 1 | 999 |\n| 2 | 7 |'
    checked,markers=remove_table_row_numbers(formatted)
    assert '999' in checked and '| 7 |' in checked and len(markers)==2
    _,markers=remove_table_row_numbers(formatted+'\n\n'+formatted)
    assert [m['number'] for m in markers]==[1,2,1,2]
    invalid=formatted.replace('| 2 | 7 |','| 9 | 7 |')
    assert remove_table_row_numbers(invalid)==(invalid,[])


def test_rank_distribution_distinguishes_rows_positions_and_ties_from_complete_result():
    f=json.loads((Path(__file__).parent/'fixtures/rank-tie-summary-11684.json').read_text(encoding='utf8'))
    records=[dict(zip(f['columns'],row)) for row in f['rows']]
    context=json.loads(result_context_for_agent(f['sql'],f['columns'],records,f['row_count'],max_chars=100))
    assert not context['context_complete']
    facts=context['ranking_period_facts']
    june=next(p for p in facts if p['period']=={'bulan':'2024-06-01'})
    assert june['returned_rows']==3 and june['distinct_rank_count']==2
    assert june['rows_per_rank']=={'1':1,'2':2}
    assert june['ties']=={'2':2}
    assert sum(p['returned_rows'] for p in facts)==36
    assert all(p['coverage']=='returned_rows' for p in facts)
    incomplete=build_summary_evidence(f['sql'],f['columns'],f['rows'],f['row_count'],complete=False)
    assert incomplete['ranking_period_facts']==[]


def test_rank_integer_list_is_not_mistaken_for_an_indonesian_decimal():
    f=json.loads((Path(__file__).parent/'fixtures/rank-list-summary-11701.json').read_text(encoding='utf8'))
    evidence={}
    assert _ringkasan_vanna_sdk_aman(f['question'],f['draft'],f['rows'],36,
        columns=f['columns'],sql=f['sql'],diagnostics=evidence)==f['draft']
    assert evidence['decision']=='accepted'
    assert evidence['matched_rank_lists'][0]['values']==[1,2,2]
    bad=f['draft'].replace('peringkat 1,2,2','peringkat 1,4,4')
    assert bad!=f['draft'] and _ringkasan_vanna_sdk_aman(f['question'],bad,f['rows'],36,
        columns=f['columns'],sql=f['sql'])!=bad


def test_rank_list_formatting_does_not_mask_currency_or_decimal_measurements():
    from app.services.summary_evidence import remove_supported_rank_lists
    facts=[{'period':{},'rank_column':'r','rows_per_rank':{'1':1,'2':2}}]
    untouched='Nilai transaksi Rp 1,2 juta; rasio 1,2; peringkat 1,9,9.'
    assert remove_supported_rank_lists(untouched,facts)==(untouched,[])
    text,proof=remove_supported_rank_lists('Peringkat 1,2,2; nilai transaksi Rp 1,2 juta.',facts)
    assert 'Rp 1,2 juta' in text and len(proof)==1


def test_observed_rank_row_counts_remain_numeric_evidence_without_totalizing_units():
    sql='SELECT DATE_TRUNC(\'month\',tanggal)::date AS bulan,model,unit,RANK() OVER(PARTITION BY DATE_TRUNC(\'month\',tanggal) ORDER BY unit DESC) AS peringkat FROM sales'
    columns=['bulan','model','unit','peringkat']
    rows=[['2024-06-01','A',10,1],['2024-06-01','B',9,2],
          ['2024-06-01','C',9,2],['2024-06-01','D',9,2],
          ['2024-07-01','E',10,1],['2024-07-01','F',9,2],['2024-07-01','G',8,3]]
    evidence=build_summary_evidence(sql,columns,rows,7)
    assert 4 in evidence['allowed_numbers']
    assert evidence['group_totals']==[]  # Scalar source unit isn't a SUM.


def test_next_competition_rank_is_hypothetical_not_an_extra_source_row():
    f=json.loads((Path(__file__).parent/'fixtures/rank-next-summary-11721.json').read_text(encoding='utf8'))
    evidence=build_summary_evidence(f['sql'],f['columns'],f['rows'],36)
    june=next(p for p in evidence['ranking_period_facts'] if p['period']=={'bulan':'2024-06-01'})
    assert june['next_possible_rank']==4 and june['next_position_is_hypothetical'] is True
    assert june['returned_rows']==3 and june['rows_per_rank']=={'1':1,'2':2}
    assert _ringkasan_vanna_sdk_aman(f['question'],f['draft'],f['rows'],36,
        columns=f['columns'],sql=f['sql'])==f['draft']
    gap=f['sql'].replace('peringkat <= 3','peringkat BETWEEN 2 AND 3')
    assert gap!=f['sql']
    gap_evidence=build_summary_evidence(gap,f['columns'],f['rows'],36)
    assert all('next_possible_rank' not in p for p in gap_evidence['ranking_period_facts'])


def test_entity_rank_period_links_use_the_full_result_not_presence_in_top_three():
    f=json.loads((Path(__file__).parent/'fixtures/rank-month-link-11745.json').read_text(encoding='utf8'))
    records=[dict(zip(f['columns'],row)) for row in f['rows']]
    context=json.loads(result_context_for_agent(f['sql'],f['columns'],records,36,max_chars=100))
    assert context['context_complete'] is False
    hrv=next(g for g in context['ranking_entity_facts']['nama_model'] if g['value']=='HR-V 1.5 E CVT')
    assert hrv['ranks']['2']['periods']==[{'bulan':f'2024-{month:02d}-01'} for month in [2,3,6,8,9,10,11,12]]
    assert hrv['ranks']['3']['periods']==[{'bulan':f'2024-{month:02d}-01'} for month in [4,5,7]]
    assert hrv['ranks']['2']['period_count']==8 and hrv['period_count']==11
    assert build_summary_evidence(f['sql'],f['columns'],f['rows'],36,complete=False)['ranking_entity_facts']=={}


def test_entity_rank_links_preserve_other_dimensions_and_row_column_permutations():
    from app.services.summary_evidence import _ranking_entity_facts
    columns=['bulan','model','region','rank']
    metadata={'bulan':{'kind':'dimension','period_unit':'month'},'model':{'kind':'dimension'},
        'region':{'kind':'dimension'},'rank':{'kind':'annotation','aggregation':'rank'}}
    rows=[['2024-06-01','A','East',2],['2024-06-01','A','West',3]]
    facts=_ranking_entity_facts(columns,rows,metadata,True)
    assert {g['scope']['region']:set(g['ranks']) for g in facts['model']}=={'East':{'2'},'West':{'3'}}
    shuffled=[3,2,0,1]
    assert _ranking_entity_facts([columns[i] for i in shuffled],
        [[r[i] for i in shuffled] for r in reversed(rows)],metadata,True)==facts


def test_entity_rank_facts_do_not_invent_calendar_frequency_without_a_projected_period():
    from app.services.summary_evidence import _ranking_entity_facts
    metadata={'model':{'kind':'dimension'},'rank':{'kind':'annotation','aggregation':'rank'}}
    facts=_ranking_entity_facts(['model','rank'],[['A',2]],metadata,True)['model'][0]
    assert facts['periods_projected'] is False and 'period_count' not in facts
    assert facts['ranks']['2']['returned_rows']==1 and 'period_count' not in facts['ranks']['2']


def test_observed_integer_pattern_is_not_misread_as_decimal_without_a_rank_keyword():
    f=json.loads((Path(__file__).parent/'fixtures/rank-pattern-summary-11762.json').read_text(encoding='utf8'))
    proof={}
    assert _ringkasan_vanna_sdk_aman(f['question'],f['draft'],f['rows'],36,
        columns=f['columns'],sql=f['sql'],diagnostics=proof)==f['draft']
    assert any(m['values']==[1,2,2] for m in proof['matched_rank_lists'])
    from app.services.summary_evidence import remove_supported_rank_lists
    facts=[{'period':{},'rank_column':'r','rows_per_rank':{'1':1,'2':2}}]
    for text in ['Rp 1,2,2 juta.','Rp (1,2,2) juta.','Nominal 1,2,2.','Rasio 1,2.','Kode X1,2,2.']:
        assert remove_supported_rank_lists(text,facts)==(text,[])


@pytest.mark.parametrize('include_other,same_groups',[(True,False),(False,True)])
def test_ranking_scope_note_does_not_override_other_or_comparable_groups(include_other,same_groups):
    rows=ROWS+([[2025,'HR-V 1.5 E CVT',87,17_356_500_000]] if same_groups else [])
    draft='BRIO terjual 354 unit pada 2024 dan 134 pada 2025.'
    diagnostics={}
    visible=_ringkasan_vanna_sdk_aman('dua model teratas masing-masing tahun 2024 dan 2025',
        draft,rows,len(rows),columns=COLS,sql=SQL,
        column_metadata=result_column_metadata(SQL,COLS),
        request_spec={'ranking':{'count':2,'cohort':'per_period','include_other':include_other}},
        diagnostics=diagnostics)
    assert visible==draft and 'scope_note' not in diagnostics


def test_average_display_preference_survives_period_only_followup_and_clears_on_change():
    from app.services.vanna_context import request_context
    from app.services.vanna_request_state import inherit_request
    q='rata-rata nilai penjualan 2024 dan 2025 per model'
    initial=request_context(q,q)
    assert initial['presentation_aggregation']=='avg'
    followup=inherit_request(request_context('yang 2024 saja','yang 2024 saja'),initial,'yang 2024 saja')
    assert followup['presentation_aggregation']=='avg'
    changed=inherit_request(request_context('ganti menjadi total','ganti menjadi total'),initial,'ganti menjadi total')
    assert changed['presentation_aggregation']=='sum'
    mixed=inherit_request(request_context('total dan rata-rata','total dan rata-rata'),initial,'total dan rata-rata')
    assert mixed['presentation_aggregation'] is None


def test_calendar_day_is_not_permission_to_invent_transaction_count():
    f=json.loads((Path(__file__).parent/'fixtures/summary-audit-11292.json').read_text(encoding='utf8'))
    evidence={}
    _ringkasan_vanna_sdk_aman(f['query_context'],'Ada 31 transaksi.',f['rows'],f['row_count'],
        columns=f['columns'],sql=f['sql'],diagnostics=evidence)
    assert evidence['rejected_numbers']==[31.0]


def test_whole_year_date_labels_accept_equivalent_year_in_predicates():
    from app.services.summary_evidence import remove_supported_dates
    sql='SELECT COUNT(*) FROM sales WHERE EXTRACT(YEAR FROM tanggal) IN (2024,2025)'
    _,proof=remove_supported_dates('sampai 31 Des 2025',sql,[],[])
    assert proof[0]['source_date']=='2025-12-31'
    _,proof=remove_supported_dates('sampai 31 Des 2025',sql+' AND EXTRACT(MONTH FROM tanggal)<4',[],[])
    assert proof==[]


def test_actual_iso_exclusive_bound_is_a_date_not_a_claim_of_next_year_data():
    f=json.loads((Path(__file__).parent/'fixtures/summary-iso-boundary-11851.json').read_text(encoding='utf8'))
    diagnostics={}
    assert _ringkasan_vanna_sdk_aman(f['question'],f['draft'],f['rows'],f['row_count'],
        columns=f['columns'],sql=f['sql'],diagnostics=diagnostics)==f['draft']
    assert diagnostics['decision']=='accepted'
    assert diagnostics['period_years']==[2024]
    assert any(p['source_date']=='2025-01-01' for p in diagnostics['matched_dates'])
    unsupported=f['draft']+' Tahun 2025 terjual 953 unit.'
    assert _ringkasan_vanna_sdk_aman(f['question'],unsupported,f['rows'],f['row_count'],
        columns=f['columns'],sql=f['sql'])!=unsupported


def test_numeric_date_notations_do_not_whitelist_unobserved_dates_or_embedded_identifiers():
    from app.services.summary_evidence import remove_supported_dates
    sql="SELECT SUM(amount) FROM sales WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'"
    for text in ['tanggal < 2025-01-01','tanggal < 01/01/2025','tanggal < 01-01-2025']:
        checked,proof=remove_supported_dates(text,sql,[],[])
        assert proof[0]['source_date']=='2025-01-01' and '2025' not in checked
    for text in ['tanggal 2026-01-01','tanggal 2024-02-31','Kode A2025-01-01','Kode 2025-01-01X','2025 unit']:
        assert remove_supported_dates(text,sql,[],[])==(text,[])
    unused="WITH ignored AS(SELECT id FROM sales WHERE tanggal='2026-01-01') "+sql
    assert remove_supported_dates('tanggal 2026-01-01',unused,[],[])==('tanggal 2026-01-01',[])

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
