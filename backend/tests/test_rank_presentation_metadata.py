import pytest


@pytest.mark.parametrize('function',['RANK','DENSE_RANK'])
def test_postgresql_anonymous_rank_function_is_nonadditive_annotation(function):
    from app.services.result_semantics import result_column_metadata
    sql=f'SELECT model,{function}() OVER (PARTITION BY EXTRACT(YEAR FROM tanggal) ORDER BY hjakhir DESC) AS position FROM untt_penjualan'
    meta=result_column_metadata(sql,['model','position'])
    assert meta['position']=={'kind':'annotation','label':'Peringkat','aggregation':'rank','additive':False}
    counted=f'WITH ranked AS({sql}) SELECT COUNT(position) AS jumlah FROM ranked'
    assert result_column_metadata(counted,['jumlah'])['jumlah']['kind']=='quantity'
from app.services.result_semantics import result_column_metadata


@pytest.mark.parametrize('alias',['ord','rn','urutan_bebas'])
def test_window_order_is_annotation_not_business_metric(alias):
    sql=f'SELECT ROW_NUMBER() OVER(ORDER BY p.tanggal) AS {alias},p.hjakhir AS nilai FROM untt_penjualan p'
    metadata=result_column_metadata(sql,[alias,'nilai'])
    assert metadata[alias]['kind']=='annotation'
    assert metadata['nilai']['kind']=='money'


def test_union_order_stays_annotation_while_quantity_stays_quantity():
    sql="""WITH agg AS (SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun,model,COUNT(*) AS unit FROM untt_penjualan GROUP BY 1,2),
      ranked AS (SELECT tahun,model,unit,ROW_NUMBER() OVER(PARTITION BY tahun ORDER BY unit DESC,model) AS ord FROM agg),
      result AS (SELECT tahun,model,unit,ord FROM ranked WHERE ord<=10 UNION ALL
                 SELECT tahun,'OTHER' AS model,SUM(unit) AS unit,11 AS ord FROM ranked WHERE ord>10 GROUP BY tahun)
      SELECT tahun,model,unit,ord FROM result"""
    metadata=result_column_metadata(sql,['tahun','model','unit','ord'])
    assert metadata['ord']['kind']=='annotation'
    assert metadata['unit']['kind']=='quantity'


@pytest.mark.parametrize('wrapper',['','MIN','MAX'])
def test_case_around_rank_does_not_inherit_window_order_period_or_money(wrapper):
    value='CASE WHEN rn<=10 THEN rn ELSE 11 END'
    if wrapper:value=wrapper+'('+value+')'
    sql="WITH ranked AS(SELECT ROW_NUMBER() OVER(PARTITION BY EXTRACT(YEAR FROM tanggal) ORDER BY hjakhir DESC) AS rn FROM untt_penjualan) SELECT "+value+" AS ord FROM ranked"
    assert result_column_metadata(sql,['ord'])['ord']['kind']=='annotation'


def test_window_sum_remains_a_business_measure_and_count_rank_is_quantity():
    sql="SELECT SUM(hjakhir) OVER(PARTITION BY EXTRACT(YEAR FROM tanggal)) AS nilai FROM untt_penjualan"
    assert result_column_metadata(sql,['nilai'])['nilai']['kind']=='money'
    sql="WITH ranked AS(SELECT ROW_NUMBER() OVER(ORDER BY tanggal) AS rn FROM untt_penjualan) SELECT COUNT(rn) AS jumlah FROM ranked"
    assert result_column_metadata(sql,['jumlah'])['jumlah']['kind']=='quantity'
