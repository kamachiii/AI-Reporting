import asyncio
from app.services.kb_scope import global_policy_rows,global_scope_error,item_applies,scoped_item
from app.services.knowledge_base import validate_kb,muat_kb_gabungan

class Pool:
    async def fetch(self,*args):return global_policy_rows()

def test_global_contains_only_portable_policies():
    rows=global_policy_rows()
    assert len(rows)==10
    assert all(global_scope_error(r) is None for r in rows)
    assert not any(r['sql_example'] for r in rows)

def test_schema_and_sql_cannot_be_global():
    for row in [{'kind':'text','content':'Table sales columns: id, amount'},
                {'kind':'text','content':'revenue maps to SUM(untt_penjualan.hjakhir)'},
                {'kind':'text','content':'jenispenjualan 0 selalu tunai'},
                {'kind':'text','content':'SELECT SUM(amount) FROM sales'},
                {'kind':'example','content':'example','sql_example':'SELECT COUNT(*) FROM sales'}]:
        assert global_scope_error(row)

def test_documentation_links_are_not_physical_column_mappings():
    assert global_scope_error({'content':'Panduan umum https://example.com/guide dan docs/guide.md'}) is None

def test_explicit_branch_scope_cannot_be_relabelled_global_by_plain_text():
    assert global_scope_error({'content':'Aturan lokal cabang','metadata':{'kb_scope':'tenant','branch_code':'TST_03'}})
    assert global_scope_error({'content':'Aturan lokal cabang','branch_code':'TST_02'})

def test_table_references_are_checked_against_tenant():
    row={'content':'Omzet dari srvt_faktur.grandtotal'}
    assert item_applies(row,{'srvt_faktur':{'grandtotal'}})
    assert not item_applies(row,{'srvt_faktur':{'total_jasa'}})
    assert not item_applies(row,{'sales':{'amount'}})

def test_scoped_items_preserve_source_but_not_approval():
    row={'id':42,'kind':'text','content':'Pendapatan maps to SUM(sales.amount)','metadata':{}}
    item=scoped_item(row,'TST_03')
    assert item['metadata']['branch_code']=='TST_03'
    assert item['metadata']['source_global_id']==42
    assert item['metadata']['kb_review']['business_authority_approved'] is False
    assert row['metadata']=={}

def test_scoped_documents_are_valid_optional_tenant_kb():
    row=scoped_item({'id':42,'kind':'text','content':'Pendapatan maps to SUM(sales.amount)'},'TST_03')
    clean,errors=validate_kb({'knowledge_items':[row]})
    assert not errors
    assert clean['knowledge_items']==[row]
    assert not validate_kb({})[1]

def test_scoped_documents_reject_duplicate_ids_and_unscoped_items():
    row=scoped_item({'id':42,'kind':'text','content':'x'},'TST_03')
    assert validate_kb({'knowledge_items':[row,row]})[1]
    assert validate_kb({'knowledge_items':[{'id':'a','kind':'text','content':'x','metadata':{}}]})[1]

def test_other_branch_document_cannot_enter_merge():
    row=scoped_item({'id':42,'kind':'text','content':'Chery mapping maps to chosen tenant source'},'TST_03')
    kb={'knowledge_items':[row]}
    other=asyncio.run(muat_kb_gabungan(Pool(),kb,set(),branch_code='TST_02'))
    own=asyncio.run(muat_kb_gabungan(Pool(),kb,set(),branch_code='TST_03'))
    assert not any('Chery mapping' in g['arti'] for g in other['glossary'])
    assert any(g['sumber']=='tenant_knowledge_base:TST_03:42' for g in own['glossary'] if 'Chery mapping' in g['arti'])

def test_schema_and_curated_sql_move_without_memory_replay():
    rows=[scoped_item({'id':42,'kind':'text','content':'Table sales columns: id, amount'},'TST_03'),
          scoped_item({'id':43,'kind':'example','content':'query','question':'total sales','sql_example':'SELECT SUM(amount) FROM sales'},'TST_03')]
    kb=asyncio.run(muat_kb_gabungan(Pool(),{'knowledge_items':rows},{'sales'},branch_code='TST_03'))
    assert kb['catatan_kolom']['sales'].startswith('Table sales')
    assert kb['contoh_tanya']==[{'tanya':'total sales','sql_example':'SELECT SUM(amount) FROM sales'}]
    assert len(kb['knowledge_items'])==2

def test_owned_fewshot_supports_ctes_without_inventing_physical_tables():
    from app.services.fewshot_provider import _sql_relevan_dengan_skema
    sql='WITH totals AS (SELECT COUNT(*) AS n FROM sales) SELECT n FROM totals'
    assert _sql_relevan_dengan_skema(sql,{'sales'})
    assert not _sql_relevan_dengan_skema(sql,{'other'})
