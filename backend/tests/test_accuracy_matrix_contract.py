import sqlglot
from sqlglot import exp

from scripts.accuracy_matrix_cases import CASES


def case(number):return next(c for c in CASES if c['id']==f'{number:02d}')


def test_clickhouse_conversion_oracle_uses_strict_native_type():
    sql=case(28)['native_refs']['clickhouse']['result']
    assert 'Nullable' not in sql and 'AS Int32' in sql
    tree=sqlglot.parse_one(sql,read='clickhouse')
    assert isinstance(next(tree.find_all(exp.Cast)).this,exp.Column)


def test_matrix_has_at_least_thirty_unique_scenarios_and_eight_real_chains():
    assert len(CASES)==len({c['id'] for c in CASES}) and len(CASES)>=30
    assert sum(bool(c.get('turns')) for c in CASES)>=8
    assert len(case(23)['turns'])>=2
    assert len(case(27)['turns'])>=2
    assert len(case(28)['turns'])>=2


def test_domain_correction_verifies_unchanged_sales_too():
    step=case(24)['turns'][0]
    assert set(step['refs'])=={'sub_mobil','sub_pembelian'}
    assert step['refs']['sub_mobil']==case(24)['refs']['sub_mobil']
    assert "2024-01-01" in step['refs']['sub_pembelian']


def test_per_year_ranking_oracle_really_limits_each_year():
    ranking=case(25)
    assert ranking.get('clarification') and not ranking['refs']
    sql=ranking['turns'][0]['refs']['result']
    tree=sqlglot.parse_one(sql,read='postgres')
    assert any(isinstance(w.this,exp.RowNumber) and w.args.get('partition_by') for w in tree.find_all(exp.Window))
    assert any(isinstance(c,exp.LTE) and c.expression==exp.Literal.number(2) for c in tree.walk())


def test_long_history_is_more_than_raw_twelve_message_window():
    social=[s for s in case(29)['turns'] if s.get('social')]
    assert len(social)>=13
    assert case(29).get('browser_required')
    assert case(29)['turns'][-1].get('refs')


def test_new_calendar_families_are_in_final_matrix_with_source_oracles():
    for number in (31,32,33,34):assert case(number)['refs']
    assert ' OR ' in case(31)['refs']['result']
    assert case(34)['template_scope']['end_exclusive']=='2024-03-01'
    assert set(case(34)['turns'][0]['refs'])=={'sub_mobil','sub_pembelian'}
