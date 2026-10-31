from app.services.result_semantics import result_column_metadata


def test_conditional_months_have_proven_period_and_same_metric_identity():
    sql = '''SELECT model, tahun,
        SUM(CASE WHEN EXTRACT(MONTH FROM tanggal)=1 THEN unit ELSE 0 END) AS januari,
        SUM(CASE WHEN EXTRACT(MONTH FROM tanggal)=2 THEN unit ELSE 0 END) AS februari,
        SUM(unit) AS total_tahunan FROM sales GROUP BY model,tahun'''
    meta = result_column_metadata(sql, ['model', 'tahun', 'januari', 'februari', 'total_tahunan'])
    assert meta['januari']['period_pivot']['month'] == 1
    assert meta['februari']['period_pivot']['month'] == 2
    assert meta['januari']['period_pivot']['metric_key'] == meta['februari']['period_pivot']['metric_key']
    assert 'period_pivot' not in meta.get('total_tahunan', {})


def test_alias_or_ambiguous_condition_is_not_proof_of_month():
    for expression in ('SUM(unit)', 'SUM(CASE WHEN EXTRACT(MONTH FROM tanggal)=1 OR unit=0 THEN unit ELSE 0 END)'):
        assert 'period_pivot' not in result_column_metadata('SELECT '+expression+' AS januari FROM sales', ['januari']).get('januari', {})
