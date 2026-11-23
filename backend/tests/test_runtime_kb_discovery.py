"""Physical name casing must not hide schema or expand unrelated column hits."""
import asyncio
import sys
from pathlib import Path

from app.services.vanna_context import runtime_kb_items, retrieve_runtime_items
from app.services.database_source import source_scope


def corpus():
    return runtime_kb_items({'tables': {
        'SrvT_WO': {'columns': [{'name': 'Nomor'}, {'name': 'Tanggal'}, {'name': 'Batal'}, {'name': 'Jasa'}]},
        **{f'Noise_{n}': {'columns': [{'name': 'Jasa'}, {'name': 'Faktur'}, {'name': 'Status'}, {'name': 'PrivateColumn'}]} for n in range(70)}
    }}, {})


def test_explicit_mixed_case_source_keeps_full_schema_without_column_explosion():
    items = retrieve_runtime_items(corpus(),
        'Hitung WO dbo.SrvT_WO dengan Batal=0. Kolom jumlah_wo, bukan faktur atau nominal jasa.', search_columns=True)
    schemas = [i for i in items if i['jenis'] == 'skema']
    assert [i['judul'] for i in schemas] == ['SrvT_WO']
    assert all(c in schemas[0]['isi'] for c in ['Nomor:', 'Tanggal:', 'Batal:', 'Jasa:'])


def test_domain_discovery_finds_native_case_names_without_renaming_them():
    items = retrieve_runtime_items(corpus(), 'jumlah WO servis 2024')
    assert any(i['id'] == 'schema:SrvT_WO' for i in items)
    assert not any(i['id'].startswith('schema:Noise_') for i in items)


def test_tool_pages_broad_column_discovery_without_truncating_schemas(monkeypatch):
    # Mekanisme halaman diuji tanpa batas panggilan per permintaan
    # (batas itu diuji terpisah di test_batas_panggilan_kb_*).
    monkeypatch.setenv('VANNA_KB_TOOL_MAX_CALLS', '100')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'poc_vanna'))
    from kb_injector_tool import KBInjectorArgs, KBInjectorTool
    async def run():
        tool = KBInjectorTool(runtime_items=corpus())
        seen = set()
        offset = 0
        while True:
            result = await tool.execute(None, KBInjectorArgs(pertanyaan='cari kolom PrivateColumn', schema_offset=offset, schema_limit=8))
            meta = result.metadata
            assert meta['schema_count'] <= 8
            assert meta['schema_total'] == 70
            assert not seen.intersection(meta['schema_ids'])
            seen.update(meta['schema_ids'])
            assert 'PrivateColumn:' in result.result_for_llm
            if meta['next_schema_offset'] is None: break
            assert 'schema_offset' in result.result_for_llm
            offset = meta['next_schema_offset']
        assert len(seen) == 70
    asyncio.run(run())


def test_sqlserver_ci_keeps_tenant_notes_and_relations_in_physical_case():
    schema={'tables': {
        'Sales': {'columns': [{'name':'Amount'}, {'name':'CustomerId'}]},
        'Customers': {'columns': [{'name':'Id'}]},
    }}
    kb={'glossary':[{'istilah':'nilai','arti':'Nilai maps to SUM(sales.amount)'}],
        'catatan_kolom':{'sales.amount':'Nilai yang ditetapkan pemilik sumber'},
        'relasi_tabel':[{'tabel':'sales','kolom':'customerid','merujuk_tabel':'customers','merujuk_kolom':'id'}]}
    with source_scope({'db_engine':'sqlserver','table_case_sensitive':False,'column_case_sensitive':False}):
        items=runtime_kb_items(schema,kb)
    assert any(i['id']=='glossary:0' and i['tabel']==['Sales'] for i in items)
    assert any(i['id']=='note:sales.amount' and i['tabel']==['Sales'] for i in items)
    assert any(i['jenis']=='relasi' and i['isi']=='Sales.CustomerId = Customers.Id' for i in items)


def test_case_sensitive_source_does_not_apply_note_to_another_physical_name():
    schema={'tables': {'Sales': {'columns':[{'name':'Amount'}]}}}
    kb={'catatan_kolom':{'sales.amount':'WRONG_SOURCE_NOTE'},
        'glossary':[{'istilah':'nilai','arti':'Nilai maps to SUM(sales.amount)'}]}
    with source_scope({'db_engine':'sqlserver','table_case_sensitive':True,'column_case_sensitive':True}):
        items=runtime_kb_items(schema,kb)
    assert 'WRONG_SOURCE_NOTE' not in str(items)
    assert not any(i['id']=='glossary:0' for i in items)


def test_case_insensitive_forbidden_source_does_not_leak_metadata():
    schema={'tables': {'Secret': {'columns':[{'name':'PrivateAmount'}]}}}
    kb={'catatan_kolom':{'secret.privateamount':'SECRET_NOTE'},
        'glossary':[{'istilah':'private','arti':'Private maps to SUM(secret.privateamount)'}]}
    with source_scope({'db_engine':'sqlserver','table_case_sensitive':False,'column_case_sensitive':False}):
        items=runtime_kb_items(schema,kb,forbidden=['secret'])
    assert 'SECRET_NOTE' not in str(items)
    assert not any(i['jenis']=='skema' for i in items)


def test_qualified_tenant_note_retains_selected_schema_and_native_columns():
    schema={'tables': {'reporting.Sales': {'name':'Sales','schema':'reporting','catalog':'fixture',
        'columns':[{'name':'Amount'}]}}}
    kb={'catatan_kolom':{'reporting.sales.amount':'Nilai dari reporting.sales.amount'},
        'glossary':[{'istilah':'nilai','arti':'Nilai maps to SUM(fixture.reporting.sales.amount)'}]}
    with source_scope({'db_engine':'sqlserver'}):items=runtime_kb_items(schema,kb)
    assert any(i['id']=='note:reporting.sales.amount' and i['tabel']==['reporting.Sales'] for i in items)
    assert any(i['id']=='glossary:0' and i['tabel']==['reporting.Sales'] for i in items)


def test_postgres_case_distinct_objects_do_not_share_tenant_notes():
    schema={'tables': {'Sales': {'columns':[{'name':'Amount'}]},'sales':{'columns':[{'name':'amount'}]}}}
    kb={'catatan_kolom':{'sales.amount':'Nilai sumber sales.amount'}}
    with source_scope({'db_engine':'postgresql'}):items=runtime_kb_items(schema,kb)
    assert next(i for i in items if i['id']=='note:sales.amount')['tabel']==['sales']


def test_native_case_model_identity_hint_names_the_master_label():
    schema={'tables': {
        'UntM_Model': {'columns':[{'name':'kode'},{'name':'nama'}]},
        'UntM_Tipe': {'columns':[{'name':'kode'},{'name':'nama'},{'name':'kode_model'}]},
        'UntT_DataKendaraan': {'columns':[{'name':'norangka'},{'name':'kode_tipe'}]},
        'UntT_Penjualan': {'columns':[{'name':'norangka'},{'name':'batal'},{'name':'Retur'}]},
    }}
    with source_scope({'db_engine':'sqlserver'}):items=runtime_kb_items(schema,{})
    hint=next(i for i in items if i['id']=='definition:vehicle_model')
    assert 'UntM_Model.nama' in hint['isi'] and 'kode_model' in hint['isi']
    assert 'LEFT JOIN' in hint['isi']
    assert hint['tabel']==['UntM_Model','UntM_Tipe']
    assert 'Transaksi valid UntT_Penjualan default mengecualikan batal, Retur.' in next(i['isi'] for i in items if i['id']=='runtime:rules')
    with source_scope({'db_engine':'sqlserver'}):restricted=runtime_kb_items(schema,{},forbidden=['untt_penjualan','untt_datakendaraan'])
    hint=next(i for i in restricted if i['id']=='definition:vehicle_model')
    assert 'UntT_Penjualan' not in hint['isi'] and 'UntT_DataKendaraan' not in hint['isi']


def test_batas_panggilan_kb_menghentikan_halaman_dan_meminta_keputusan(monkeypatch):
    """Audit 15112/15113: model membuka halaman skema terus sampai batas langkah."""
    monkeypatch.delenv('VANNA_KB_TOOL_MAX_CALLS', raising=False)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'poc_vanna'))
    from kb_injector_tool import KBInjectorArgs, KBInjectorTool, INSTRUKSI_BATAS_KB
    async def run():
        catatan = []
        tool = KBInjectorTool(runtime_items=corpus(), catatan=catatan)
        args = KBInjectorArgs(pertanyaan='cari kolom PrivateColumn', schema_limit=8)
        pertama = await tool.execute(None, args)
        assert pertama.success and 'schema_offset' in pertama.result_for_llm
        kedua = await tool.execute(None, args.model_copy(update={'schema_offset': 8}))
        # Panggilan terakhir yang diizinkan: tetap memberi isi, tanpa ajakan
        # membuka halaman berikutnya, dan dengan instruksi memutuskan.
        assert kedua.success and 'PrivateColumn:' in kedua.result_for_llm
        assert 'panggil tool dengan pertanyaan yang sama' not in kedua.result_for_llm
        assert INSTRUKSI_BATAS_KB in kedua.result_for_llm
        ketiga = await tool.execute(None, args.model_copy(update={'schema_offset': 16}))
        assert ketiga.success is False and ketiga.metadata['error_code'] == 'kb_tool_limit'
        assert 'outside_permissions' in ketiga.result_for_llm
        assert catatan[-1]['sumber'] == 'tool_limit'
    asyncio.run(run())
