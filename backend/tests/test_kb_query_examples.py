import sqlglot
from sqlglot import exp
from app.services.kb_query_examples import EXAMPLE_CORRECTIONS, VECTOR_ONLY_CORRECTIONS


def tree(key):
    return sqlglot.parse_one(EXAMPLE_CORRECTIONS[key]['sql'], read='postgres')


def test_customer_ranking_is_unit_count_and_customer_identity():
    t = tree(9635)
    assert t.args['order'].expressions[0].this.name == 'total_unit_dibeli'
    assert {c.name for c in t.args['group'].expressions} == {'nomor', 'nama'}


def test_model_query_uses_model_master_and_preserves_sales():
    t = tree(9641)
    assert 'untm_model' in {n.name for n in t.find_all(exp.Table)}
    joins = list(t.find_all(exp.Join))
    assert all(j.args.get('side') == 'LEFT' for j in joins)
    assert 'COUNT(DISTINCT kode_tipe)' in EXAMPLE_CORRECTIONS[9641]['sql']


def test_snapshot_queries_select_latest_per_location_without_summing_history():
    for key in [9637, 9638]:
        t = tree(key)
        assert list(t.find_all(exp.Max))
        assert 'periode' in EXAMPLE_CORRECTIONS[key]['sql']
        assert 'kodecompany' in EXAMPLE_CORRECTIONS[key]['sql']
        assert not list(t.find_all(exp.Sum))


def test_product_example_uses_invoice_parts_identity_not_tasklist():
    sql = EXAMPLE_CORRECTIONS[9634]['sql']
    assert 'kode_referensi' in sql and 'fd.jenis=1' in sql
    assert 'nama_tasklist' not in sql
    assert 'DPP' in EXAMPLE_CORRECTIONS[9634]['question']


def test_average_example_returns_averages_and_null_denominators():
    assert len(list(tree(9663).find_all(exp.Avg))) == 2
    assert 'COUNT(total_jasa)' in EXAMPLE_CORRECTIONS[9663]['sql']


def test_ambiguous_examples_are_clarification_not_substitute_sql():
    for key in [5, 9661, 9665, 9666, 9667]:
        assert 'clarification' in EXAMPLE_CORRECTIONS[key]
        assert 'sql' not in EXAMPLE_CORRECTIONS[key]


def test_transaction_examples_avoid_select_star_and_missing_requested_year():
    assert not list(tree(2).find_all(exp.Star))
    assert not list(tree(6).find_all(exp.Star))
    assert "2026-01-01" in VECTOR_ONLY_CORRECTIONS[2451]['sql']
    assert "2024-01-01" in VECTOR_ONLY_CORRECTIONS[2451]['sql']


def test_cross_domain_comparison_has_independent_scopes_and_package_boundary():
    t = tree(16897)
    assert isinstance(t, exp.Union)
    assert not list(t.find_all(exp.Join))
    assert list(t.find_all(exp.Exists))
    assert '([^0-9]|$)' in EXAMPLE_CORRECTIONS[16897]['sql']


def test_all_executable_examples_are_single_readonly_queries():
    for r in [*EXAMPLE_CORRECTIONS.values(), *VECTOR_ONLY_CORRECTIONS.values()]:
        if 'sql' not in r: continue
        parsed = sqlglot.parse(r['sql'], read='postgres')
        assert len(parsed) == 1
        assert isinstance(parsed[0], (exp.Select, exp.Union))
        assert not any(isinstance(n, (exp.Insert, exp.Update, exp.Delete, exp.Command)) for n in parsed[0].walk())


def test_archived_global_knowledge_does_not_enter_context_and_review_keeps_source():
    import asyncio
    from app.services.knowledge_base import muat_kb_gabungan
    class Pool:
        async def fetch(self,*args):
            return [{'id':3,'kind':'text','content':'Old CSV filename',
                     'metadata':{'kb_review':{'category':'archived'}}},
                    {'id':5,'kind':'text','content':'ranking maps to clarify units or amount',
                     'metadata':{'kb_review':{'category':'clarification','physical_validation_scope':'TST_01_local'}}}]
    kb=asyncio.run(muat_kb_gabungan(Pool(),{},set()))
    assert len(kb['glossary']) == 1
    assert kb['glossary'][0]['sumber'] == 'global_knowledge_base:5'
    assert kb['glossary'][0]['_kb_review']['category'] == 'clarification'


def test_review_metadata_reaches_runtime_context_without_expanding_schema():
    from app.services.vanna_context import runtime_kb_items
    kb={'glossary':[{'istilah':'choice','arti':'Ask which metric',
                     'sumber':'global_knowledge_base:5','_kb_review':{'category':'clarification'}}]}
    items=runtime_kb_items({'tables':{}},kb)
    entry=next(i for i in items if i['judul']=='choice')
    assert entry['sumber']=='global_knowledge_base:5'
    assert entry['kb_review']['category']=='clarification'
    assert not any(i['jenis']=='skema' for i in items)


def test_generated_snapshot_does_not_retrieve_clone_statistics_as_current_facts():
    from app.services.agen.kb_context import ambil_kb_relevan,KB_FAKTA
    assert KB_FAKTA
    assert all(i.get('kb_review',{}).get('category')=='archived' for i in KB_FAKTA)
    assert not any(i['id'].startswith('FK-') for i in ambil_kb_relevan('berapa omzet servis 2025'))


def test_golden_examples_keep_identity_scope_and_do_not_substitute_jobs_or_ready_stock():
    from poc_vanna._gen_kb_context import buat_contoh_golden
    items={i['id']:i for i in buat_contoh_golden()}
    assert 'nama_tasklist' not in items['GS-04']['isi']
    assert 'srvt_fakturdetail' in items['GS-04']['tabel']
    assert 'total_unit_dibeli DESC' in items['GS-05']['isi']
    assert 'periode' in items['GS-06']['isi']
    assert 'ready FROM' not in items['GS-06']['isi']


def test_seeder_templates_do_not_reintroduce_estimates_fake_columns_or_historical_stock():
    from seed_kb_3s import GOLDEN_TEMPLATES
    all_sql=' '.join(i['sql'] for i in GOLDEN_TEMPLATES)
    assert 'totalestimasibiaya' not in all_sql
    assert 'nama_tasklist AS nama_sparepart' not in all_sql
    assert 'SUM(part)' not in all_sql
    assert 'MAX(periode)' in all_sql
    assert 'SUM(total_jasa)' in all_sql
