"""Optional children cannot silently redefine a requested parent population."""
import sqlite3

from app.services.vanna_context import runtime_kb_items


def test_synthetic_missing_detail_exposes_inner_join_loss_and_preserves_null_header():
    conn=sqlite3.connect(':memory:')
    try:
        # Literal CTE fixtures do not create or modify any tenant table.
        prefix=("WITH hdr(nomor,jasa) AS (VALUES ('F1',100),('F2',0),('F3',10),('F4',NULL)), "
                "detail(nomor,subtotal) AS (VALUES ('F1',40),('F1',60)), "
                "agg AS (SELECT nomor,SUM(subtotal) AS jasa FROM detail GROUP BY nomor) ")
        query="SELECT h.nomor,h.jasa,COALESCE(d.jasa,0),h.jasa-COALESCE(d.jasa,0) FROM hdr h {join} agg d ON d.nomor=h.nomor WHERE h.jasa IS DISTINCT FROM COALESCE(d.jasa,0) ORDER BY h.nomor"
        assert conn.execute(prefix+query.format(join='LEFT JOIN')).fetchall()==[('F3',10,0,10),('F4',None,0,None)]
        assert conn.execute(prefix+query.format(join='INNER JOIN')).fetchall()==[]
    finally:conn.close()


def test_runtime_rules_preserve_parent_population_and_require_defined_missing_value_policy():
    rules=next(item for item in runtime_kb_items({'tables':{}},{}) if item['id']=='runtime:rules')
    assert rules['selalu'] is True
    assert 'seluruh baris induk' in rules['isi']
    assert 'NULL' in rules['isi'] and 'rincian tidak ada' in rules['isi']
    assert 'pilihan tersebut secara spesifik' in rules['isi']
    assert 'secara eksplisit mensyaratkan' in rules['isi']
