import asyncio
from copy import deepcopy
import json
from pathlib import Path

import pytest

from app.services.database_source import source_scope
from app.services.knowledge_base import muat_kb_gabungan
from app.services.vanna_context import runtime_kb_items, retrieve_runtime_items
from app.services.vanna_request_state import RequestInterpretation, interpretation_source_error


@pytest.mark.parametrize('engine,db,scope,table', [
    ('postgresql','fixture','public','public."Sales"'),
    ('mysql','fixture','fixture','fixture.`Sales`'),
    ('mariadb','fixture','fixture','fixture.`Sales`'),
    ('sqlserver','fixture','dbo','[fixture].[dbo].[Sales]'),
    ('clickhouse','fixture','fixture','fixture.`Sales`'),
])
def test_count_rows_has_a_physical_table_source_without_inventing_a_column(engine, db, scope, table):
    schema={'source':{'db_engine':engine,'database':db,'schemas':[scope]},
            'tables':{'Sales':{'columns':[{'name':'Id'},{'name':'Amount'}]}}}
    args=RequestInterpretation(domain_updates={'servis':{'fact_source':table,
        'metric_sources':{'jumlah':{'source':table,'aggregation':'count','definition':'COUNT(*)'}}}})
    assert interpretation_source_error(args,schema) is None
    assert interpretation_source_error(args,schema,['Sales'])
    for aggregation in ['sum','avg','count_distinct']:
        wrong=args.model_copy(deep=True)
        wrong.domain_updates['servis'].metric_sources['jumlah'].aggregation=aggregation
        assert interpretation_source_error(wrong,schema)
    for missing in ['outside.Sales','NoSuchTable','Sales;DELETE FROM Sales']:
        wrong=args.model_copy(deep=True)
        wrong.domain_updates['servis'].metric_sources['jumlah'].source=missing
        assert interpretation_source_error(wrong,schema)


def test_real_otobitz_count_star_transcript_is_valid_metadata():
    schema={'source':{'db_engine':'sqlserver','database':'OtoBITz','schemas':['dbo']},
            'tables':{'SrvT_WO':{'columns':[{'name':'Nomor'},{'name':'Tanggal'},{'name':'Batal'}]}}}
    args=RequestInterpretation(domain_updates={'servis':{'fact_source':'dbo.SrvT_WO',
        'date_source':'dbo.SrvT_WO.Tanggal', 'metric_sources':{'jumlah_wo':{
            'source':'dbo.SrvT_WO','aggregation':'count','definition':'COUNT(*) baris WO dengan Batal=0',
            'date_source':'dbo.SrvT_WO.Tanggal'}}}})
    assert interpretation_source_error(args,schema) is None
    wrong=args.model_copy(deep=True)
    wrong.domain_updates['servis'].metric_sources['jumlah_wo'].date_source='dbo.SrvT_WO.Hidden'
    assert interpretation_source_error(wrong,schema)


def test_explicit_source_filters_unrelated_documents_before_schema_closure():
    class Pool:
        async def fetch(self,*args):return []
    kb={'glossary':[
        {'istilah':'WO','arti':'Jumlah WO pada SrvT_WO.Nomor, bukan faktur atau jasa.'},
        {'istilah':'Pembelian','arti':'Nilai pembelian pada Purchase.Amount. Jangan memakai WO atau jasa.'},
        {'istilah':'Model','arti':'Model kendaraan pada Models.Name, bukan jumlah WO servis.'},
    ]}
    schema={'tables':{'SrvT_WO':{'columns':[{'name':'Nomor'}]},
                      'Purchase':{'columns':[{'name':'Amount'}]},'Models':{'columns':[{'name':'Name'}]}}}
    with source_scope({'db_engine':'sqlserver'}):
        runtime=runtime_kb_items(schema,kb)
        selected=retrieve_runtime_items(runtime,'Hitung jumlah WO servis dari dbo.SrvT_WO; bukan faktur atau jasa')
    assert {i['judul'] for i in selected if i['jenis']=='skema'}=={'SrvT_WO'}
    assert not any(i['judul'] in {'Pembelian','Model'} for i in selected)
    assert any(i['judul']=='WO' for i in selected)
    assert any(i['id']=='runtime:rules' for i in selected)


def test_two_explicit_sources_keep_comparison_documents_and_full_schema():
    schema={'tables':{'Sales':{'columns':[{'name':'Amount'},{'name':'Date'}]},
                      'Purchases':{'columns':[{'name':'Amount'},{'name':'Date'}]}}}
    kb={'glossary':[{'istilah':'Perbandingan','arti':'Bandingkan Sales.Amount dan Purchases.Amount tanpa JOIN lintas domain.'}]}
    with source_scope({'db_engine':'sqlserver'}):
        selected=retrieve_runtime_items(runtime_kb_items(schema,kb),'Bandingkan Sales dan Purchases per bulan')
    assert any(i['judul']=='Perbandingan' for i in selected)
    assert len([i for i in selected if i['jenis']=='skema'])==2
    assert all('Date:' in i['isi'] for i in selected if i['jenis']=='skema')
